"""Study streaks, daily productivity and the monthly leaderboard.

Every meaningful learning action earns XP (see POINTS). Per-kind daily caps stop
point farming. From the XP events we derive:

* daily productivity: today's XP as a percentage of DAILY_GOAL
* streak: consecutive days with at least STREAK_MIN_XP
* monthly ranking (overall / department / level / batch)
* monthly champion: the overall #1 of a finished month earns that month's avatar

"Days" use the server's local date.
"""
from datetime import date, timedelta

from database import get_connection

DAILY_GOAL = 30
STREAK_MIN_XP = 5
CHAMPION_MIN_XP = 20

POINTS = {"view": 2, "chat": 2, "cards": 5, "quiz": 5, "complete": 10, "rate": 3, "comment": 3}
DAILY_CAPS = {"view": 5, "chat": 6, "cards": 4, "quiz": 4, "complete": 10, "rate": 5, "comment": 5}
SCOPES = ("all", "track", "level", "batch")


def _today(today=None) -> date:
    return today or date.today()


def productivity(xp: int) -> int:
    """XP as a 0-100 percentage of the daily goal."""
    return max(0, min(100, round(xp * 100 / DAILY_GOAL)))


def record_event(db_path, user_id, kind, bonus=0, ref="", today=None) -> int:
    """Award XP for a learning action. Returns the points granted (0 when capped or unknown)."""
    if kind not in POINTS:
        return 0
    day = _today(today).isoformat()
    conn = get_connection(db_path)
    try:
        done = conn.execute("SELECT COUNT(*) FROM study_events WHERE user_id=? AND day=? AND kind=?",
                            (user_id, day, kind)).fetchone()[0]
        if done >= DAILY_CAPS[kind]:
            return 0
        points = POINTS[kind] + max(0, min(int(bonus), 10))
        conn.execute("INSERT INTO study_events (user_id, kind, points, day, ref) VALUES (?, ?, ?, ?, ?)",
                     (user_id, kind, points, day, str(ref)[:80]))
        conn.commit()
        return points
    except Exception:           # XP must never break the learning action that triggered it
        return 0
    finally:
        conn.close()


def daily_xp(db_path, user_id, days=60, today=None) -> dict:
    """{'YYYY-MM-DD': xp} for the last `days` days (only days with activity)."""
    since = (_today(today) - timedelta(days=days - 1)).isoformat()
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT day, SUM(points) FROM study_events WHERE user_id=? AND day>=? GROUP BY day",
                            (user_id, since)).fetchall()
        return {r[0]: int(r[1]) for r in rows}
    finally:
        conn.close()


def streak_info(db_path, user_id, today=None) -> dict:
    """Current/best streak, today's productivity and the last 7 days."""
    now = _today(today)
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT day, SUM(points) FROM study_events WHERE user_id=? GROUP BY day",
                            (user_id,)).fetchall()
    finally:
        conn.close()
    xp = {r[0]: int(r[1]) for r in rows}
    ok = {d for d, v in xp.items() if v >= STREAK_MIN_XP}

    cursor = now if now.isoformat() in ok else now - timedelta(days=1)   # today may still be in progress
    current = 0
    while cursor.isoformat() in ok:
        current += 1
        cursor -= timedelta(days=1)

    best, run, prev = 0, 0, None
    for d in sorted(date.fromisoformat(x) for x in ok):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best, prev = max(best, run), d

    today_xp = xp.get(now.isoformat(), 0)
    week = []
    for i in range(6, -1, -1):
        d = now - timedelta(days=i)
        v = xp.get(d.isoformat(), 0)
        week.append({"day": d.isoformat(), "weekday": d.weekday(), "xp": v, "pct": productivity(v)})
    return {
        "current": current, "best": max(best, current), "goal": DAILY_GOAL,
        "today_xp": today_xp, "today_pct": productivity(today_xp),
        "studied_today": today_xp >= STREAK_MIN_XP, "week": week,
        "week_avg": round(sum(w["pct"] for w in week) / 7),
    }


def month_key(d: date) -> str:
    return d.strftime("%Y-%m")


def available_months(db_path, today=None, limit=12) -> list:
    """Months with activity, newest first; always includes the current month."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT DISTINCT substr(day, 1, 7) FROM study_events ORDER BY 1 DESC LIMIT ?",
                            (limit,)).fetchall()
    finally:
        conn.close()
    months = [r[0] for r in rows]
    current = month_key(_today(today))
    if current not in months:
        months.insert(0, current)
    return months[:limit]


def month_ranking(db_path, month, scope="all", value="", viewer_id=None, limit=20) -> list:
    """Ranked students for a month ('YYYY-MM'). Private profiles appear as anonymous to others."""
    if scope not in SCOPES:
        scope, value = "all", ""
    column = {"track": "p.track", "level": "p.level", "batch": "p.batch"}.get(scope)
    where, params = ["substr(e.day, 1, 7) = ?", "u.role != 'admin'", "u.account_status = 'active'"], [month]
    if column:
        where.append(f"{column} = ?")
        params.append(value)
    sql = f"""
        SELECT u.id, u.full_name, COALESCE(p.profile_public, 1), COALESCE(p.track, ''),
               COALESCE(p.level, ''), COALESCE(p.batch, ''), SUM(e.points) AS xp,
               COUNT(DISTINCT e.day) AS days
        FROM study_events e
        JOIN users u ON u.id = e.user_id
        LEFT JOIN user_profiles p ON p.user_id = u.id
        WHERE {' AND '.join(where)}
        GROUP BY u.id, p.profile_public, p.track, p.level, p.batch
        HAVING SUM(e.points) > 0
        ORDER BY xp DESC, days DESC, u.id ASC
        LIMIT ?"""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(sql, params + [limit]).fetchall()
    finally:
        conn.close()
    ranking = []
    for rank, r in enumerate(rows, 1):
        visible = bool(r[2]) or r[0] == viewer_id
        ranking.append({"rank": rank, "user_id": r[0], "name": r[1] if visible else None,
                        "track": r[3], "level": r[4], "batch": r[5], "xp": int(r[6]), "days": int(r[7]),
                        "is_me": r[0] == viewer_id})
    return ranking


def champions(db_path, today=None, months=24) -> list:
    """Overall #1 of every *finished* month (needs at least CHAMPION_MIN_XP), newest first."""
    current = month_key(_today(today))
    result = []
    for month in available_months(db_path, today, limit=months):
        if month >= current:
            continue
        top = month_ranking(db_path, month, limit=1)
        if top and top[0]["xp"] >= CHAMPION_MIN_XP:
            result.append({"month": month, "user_id": top[0]["user_id"], "xp": top[0]["xp"]})
    return result


def user_awards(db_path, user_id, today=None) -> dict:
    """Won months (a collection of avatars) plus whether the user leads the current month."""
    won = [c["month"] for c in champions(db_path, today) if c["user_id"] == user_id]
    top = month_ranking(db_path, month_key(_today(today)), limit=1)
    leading = bool(top and top[0]["user_id"] == user_id and top[0]["xp"] >= CHAMPION_MIN_XP)
    return {"won_months": won, "leading": leading, "current_month": month_key(_today(today))}
