"""Progress: study streak, daily productivity, weekly chart, monthly leaderboard and avatar collection."""
import html
from datetime import date

import streamlit as st

import curriculum
from services import profile_service, study_service
from ui.avatars import avatar_name, cartoon_avatar, initial_avatar
from ui.i18n import get_lang, t
from utils.helpers import current_user

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر",
             "نوفمبر", "ديسمبر"]
WEEKDAYS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAYS_AR = ["إثنين", "ثلاثاء", "أربعاء", "خميس", "جمعة", "سبت", "أحد"]

_FLAME = ('<svg class="pl-flame" viewBox="0 0 24 30"><path d="M12 1C13 8 21 11 21 20A9 9 0 0 1 3 20C3 15 6 13 7 9 9 11 10 12 11 12 11 8 10 5 12 1Z" '
          'fill="#ff7a1a" stroke="#3b2a20" stroke-width="1.2" stroke-linejoin="round"/>'
          '<path d="M12 15C13 18 16 19 16 22A4 4 0 0 1 8 22C8 19 11 18 12 15Z" fill="#ffd23f"/></svg>')


def month_label(month: str) -> str:
    names = MONTHS_AR if get_lang() == "ar" else MONTHS_EN
    return f"{names[int(month[5:7]) - 1]} {month[:4]}"


def _hero(info: dict) -> None:
    cold = "" if info["current"] else " cold"
    if info["current"]:
        sub = t("Keep it going! Study today to extend your streak.") if not info["studied_today"] \
            else t("Today is counted. See you tomorrow!")
    else:
        sub = t("Earn {n} XP today to start a streak.", n=study_service.STREAK_MIN_XP)
    st.markdown(
        f"""<div class="pl-streak{cold} pl-pop">{_FLAME}
        <div><div class="pl-big">{info['current']}<small>{html.escape(t("day streak"))}</small></div>
        <div class="pl-sub">{html.escape(sub)}</div>
        <div class="pl-sub">{html.escape(t("Best streak"))}: <b>{info['best']}</b> · {html.escape(t("This week"))}: <b>{info['week_avg']}%</b></div></div>
        <div class="pl-gauge"><div class="ring" style="--p:{info['today_pct']}"><b>{info['today_pct']}%</b></div>
        <span>{html.escape(t("Productivity today"))}<br><bdi dir="ltr">{info['today_xp']} / {info['goal']} XP</bdi></span></div></div>""",
        unsafe_allow_html=True)


def _week(info: dict) -> None:
    days = WEEKDAYS_AR if get_lang() == "ar" else WEEKDAYS_EN
    cols = []
    for i, d in enumerate(info["week"]):
        today = " today" if i == 6 else ""
        height = max(6, d["pct"] * 0.9)
        empty = " empty" if d["xp"] == 0 else ""
        cols.append(f'<div class="col"><small>{d["xp"] or ""}</small>'
                    f'<div class="bar{empty}{today}" style="height:{height}px;animation-delay:{i * 0.07:.2f}s"></div>'
                    f'<small>{days[d["weekday"]]}</small></div>')
    st.markdown(f'<div class="pl-week">{"".join(cols)}</div>', unsafe_allow_html=True)


def _winner_avatar(month: str, size: int, crown: bool) -> str:
    return cartoon_avatar(int(month[5:7]), size=size, crown=crown)


def _label(program: dict) -> str:
    lang = 1 if get_lang() == "ar" else 0
    parts = []
    if program.get("level") in curriculum.LEVELS:
        parts.append(curriculum.LEVELS[program["level"]][lang])
    if program.get("track") in curriculum.TRACKS:
        parts.append(curriculum.TRACKS[program["track"]][lang])
    if program.get("batch"):
        parts.append(f'{t("Batch")} {program["batch"]}')
    return " · ".join(parts)


def _leaderboard(user: dict, prefs: dict) -> None:
    today = date.today()
    months = study_service.available_months(None)
    col1, col2 = st.columns([1, 2])
    month = col1.selectbox(t("Month"), months, format_func=month_label, key="lb_month")
    scopes = {"all": t("All students"), "track": t("My department"), "level": t("My level"), "batch": t("My batch")}
    scope = col2.radio(t("Compare with"), list(scopes), format_func=scopes.get, horizontal=True, key="lb_scope")
    value = prefs.get(scope, "") if scope != "all" else ""
    if scope != "all" and not value:
        st.info(t("Set your level, department and batch in My Profile to see this board."))
        return
    rows = study_service.month_ranking(None, month, scope, value, viewer_id=user["id"])
    if not rows:
        st.info(t("No study activity for this board yet. Be the first!"))
        return
    finished = month < study_service.month_key(today)
    top_xp_ok = rows[0]["xp"] >= study_service.CHAMPION_MIN_XP

    def who(r):
        return r["name"] or t("Anonymous student")

    def face(r, size):
        if r["rank"] == 1 and scope == "all" and top_xp_ok:
            return _winner_avatar(month, size, crown=not finished)
        return initial_avatar(who(r), size)

    podium = {1: "first", 2: "second", 3: "third"}
    order = [r for k in (2, 1, 3) for r in rows if r["rank"] == k]
    slots = "".join(
        f'<div class="slot {podium[r["rank"]]}"><div class="cartoon">{face(r, 64 if r["rank"] == 1 else 52)}</div>'
        f'<div class="name">{html.escape(who(r))}{" ✨" if r["is_me"] else ""}</div><div class="xp"><bdi dir="ltr">{r["xp"]} XP</bdi></div>'
        f'<div class="step">{r["rank"]}</div></div>' for r in order)
    st.markdown(f'<div class="pl-podium">{slots}</div>', unsafe_allow_html=True)

    best = rows[0]["xp"]
    for r in rows[3:]:
        meta = _label(r)
        st.markdown(
            f'<div class="pl-lb{" me" if r["is_me"] else ""}"><span class="rk">{r["rank"]}</span>{initial_avatar(who(r), 38)}'
            f'<div class="who"><b>{html.escape(who(r))}</b><small>{html.escape(meta)}</small>'
            f'<div class="track"><i style="width:{round(100 * r["xp"] / best)}%"></i></div></div>'
            f'<span class="score"><bdi dir="ltr">{r["xp"]} XP</bdi> · {r["days"]} {html.escape(t("days"))}</span></div>', unsafe_allow_html=True)
    mine = next((r for r in rows if r["is_me"]), None)
    if mine:
        st.success(t("You are #{rank} with {xp} XP this month.", rank=mine["rank"], xp=mine["xp"]))
    else:
        st.caption(t("You have no XP on this board yet. Read, quiz yourself or ask the tutor to earn some."))
    if scope == "all":
        st.caption(t("The overall #1 of each month wins that month's avatar."))


def _trophies(user: dict) -> None:
    awards = study_service.user_awards(None, user["id"])
    today = date.today()
    lang = get_lang()
    cells = []
    y, m = today.year, today.month
    for _ in range(12):
        key = f"{y}-{m:02d}"
        won = key in awards["won_months"]
        leading = key == awards["current_month"] and awards["leading"]
        art = cartoon_avatar(m, size=64, crown=leading, bob=won or leading)
        names = MONTHS_AR if lang == "ar" else MONTHS_EN
        state = t("Won!") if won else (t("Leading now") if leading else t("Locked"))
        cells.append(f'<div class="pl-trophy{"" if (won or leading) else " locked"}">{art}<div class="mo">{names[m - 1]}</div>'
                     f'<small>{html.escape(avatar_name(m, lang))}</small><small><b>{html.escape(state)}</b></small></div>')
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    st.markdown(f'<div class="pl-trophies">{"".join(cells)}</div>', unsafe_allow_html=True)
    st.caption(t("Finish a month as the overall #1 (at least {xp} XP) to unlock its avatar for good."
                 , xp=study_service.CHAMPION_MIN_XP))


def _how_it_works() -> None:
    rows = [("Read an explanation", "view"), ("Mark an explanation complete", "complete"), ("Rate an explanation", "rate"),
            ("Write a comment", "comment"), ("Ask the AI tutor", "chat"), ("Create flashcards", "cards"),
            ("Finish a quiz (+1 per correct answer)", "quiz")]
    lines = [f"| {t(label)} | +{study_service.POINTS[k]} XP | {study_service.DAILY_CAPS[k]} {t('per day')} |" for label, k in rows]
    st.markdown(f"| {t('Action')} | XP | {t('Daily limit')} |\n|---|---|---|\n" + "\n".join(lines))
    st.caption(t("Daily goal: {goal} XP = 100% productivity. A day counts for your streak from {n} XP.",
                 goal=study_service.DAILY_GOAL, n=study_service.STREAK_MIN_XP))


def render():
    user = current_user()
    prefs = profile_service.get_preferences(None, user["id"])
    st.markdown(f'<div class="pl-hero"><h1>{html.escape(t("My progress"))}</h1>'
                f'<p>{html.escape(t("Study every day, build your streak and climb the monthly leaderboard."))}</p></div>',
                unsafe_allow_html=True)
    info = study_service.streak_info(None, user["id"])
    _hero(info)
    _week(info)
    tabs = st.tabs([t("Monthly leaderboard"), t("My avatars"), t("How XP works")])
    with tabs[0]:
        _leaderboard(user, prefs)
    with tabs[1]:
        _trophies(user)
    with tabs[2]:
        _how_it_works()
