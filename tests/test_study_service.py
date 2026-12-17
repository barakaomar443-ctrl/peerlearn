"""Streaks, productivity, caps, monthly ranking and champions (temporary database)."""
from datetime import date, timedelta

import pytest

from database import get_connection, hash_password, init_db
from services import profile_service, study_service as ss


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "study.db"
    init_db(path)
    conn = get_connection(path)
    for i, (name, role) in enumerate([("Ann", "student"), ("Bob", "student"), ("Cid", "student"), ("Root", "admin")], 1):
        conn.execute("INSERT INTO users (id, username, email, password_hash, full_name, role) VALUES (?,?,?,?,?,?)",
                     (i, name.lower(), f"{name.lower()}@x.io", hash_password("Passw0rd!"), name, role))
    conn.commit()
    conn.close()
    return path


TODAY = date(2026, 12, 16)


def test_productivity_is_capped_percentage_of_goal():
    assert ss.productivity(0) == 0 and ss.productivity(15) == 50 and ss.productivity(500) == 100


def test_unknown_kind_and_daily_caps(db):
    assert ss.record_event(db, 1, "nonsense", today=TODAY) == 0
    granted = [ss.record_event(db, 1, "view", ref=str(i), today=TODAY) for i in range(8)]
    assert sum(1 for g in granted if g) == ss.DAILY_CAPS["view"]
    assert ss.record_event(db, 1, "quiz", bonus=99, today=TODAY) == ss.POINTS["quiz"] + 10   # bonus is limited


def test_streak_counts_consecutive_days_and_allows_grace_for_today(db):
    for back in (1, 2, 3, 5):                      # yesterday and the 2 days before, then a gap
        ss.record_event(db, 1, "complete", today=TODAY - timedelta(days=back))
    info = ss.streak_info(db, 1, today=TODAY)
    assert info["current"] == 3 and info["best"] == 3 and info["studied_today"] is False
    ss.record_event(db, 1, "complete", today=TODAY)
    info = ss.streak_info(db, 1, today=TODAY)
    assert info["current"] == 4 and info["today_pct"] == ss.productivity(10)
    assert len(info["week"]) == 7 and info["week"][-1]["day"] == TODAY.isoformat()


def test_streak_breaks_after_a_missed_day(db):
    ss.record_event(db, 1, "complete", today=TODAY - timedelta(days=3))
    assert ss.streak_info(db, 1, today=TODAY)["current"] == 0


def test_small_activity_does_not_keep_a_streak_alive(db):
    ss.record_event(db, 1, "view", today=TODAY)    # 2 XP < STREAK_MIN_XP
    assert ss.streak_info(db, 1, today=TODAY)["current"] == 0


def test_monthly_ranking_scopes_and_privacy(db):
    profile_service.set_study_program(db, 1, "L2", "cs", "2024")
    profile_service.set_study_program(db, 2, "L2", "it", "2024")
    profile_service.set_study_program(db, 3, "L3", "cs", "2023")
    for uid, n in ((1, 3), (2, 1), (3, 2), (4, 5)):
        for _ in range(n):
            ss.record_event(db, uid, "complete", today=TODAY)
    overall = ss.month_ranking(db, "2026-12")
    assert [r["user_id"] for r in overall] == [1, 3, 2]            # admin excluded, XP order
    assert [r["user_id"] for r in ss.month_ranking(db, "2026-12", "track", "cs")] == [1, 3]
    assert [r["user_id"] for r in ss.month_ranking(db, "2026-12", "level", "L2")] == [1, 2]
    assert [r["user_id"] for r in ss.month_ranking(db, "2026-12", "batch", "2023")] == [3]
    assert ss.month_ranking(db, "2026-12", "bogus", "x")[0]["user_id"] == 1   # invalid scope falls back to all
    conn = get_connection(db)
    conn.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (2)")
    conn.execute("UPDATE user_profiles SET profile_public=0 WHERE user_id=2")
    conn.commit(); conn.close()
    names = {r["user_id"]: r["name"] for r in ss.month_ranking(db, "2026-12")}
    assert names[2] is None and names[1] == "Ann"
    assert {r["user_id"]: r["name"] for r in ss.month_ranking(db, "2026-12", viewer_id=2)}[2] == "Bob"


def test_champions_only_for_finished_months_and_enough_xp(db):
    for _ in range(3):
        ss.record_event(db, 2, "complete", today=date(2026, 11, 10))          # 30 XP in November
    ss.record_event(db, 1, "complete", today=date(2026, 10, 3))               # only 10 XP in October
    for _ in range(5):
        ss.record_event(db, 1, "complete", today=TODAY)                       # current month: no champion yet
    assert ss.champions(db, today=TODAY) == [{"month": "2026-11", "user_id": 2, "xp": 30}]
    awards = ss.user_awards(db, 2, today=TODAY)
    assert awards["won_months"] == ["2026-11"] and awards["leading"] is False
    assert ss.user_awards(db, 1, today=TODAY)["leading"] is True


def test_batch_validation(db):
    assert profile_service.set_study_program(db, 1, "L1", "cs", "20<24") == "Batch must be at most 20 letters or digits, e.g. 2024."
    assert profile_service.set_study_program(db, 1, "L1", "cs", "2024") is None
    assert profile_service.get_preferences(db, 1)["batch"] == "2024"


def test_real_activity_feeds_xp(db):
    from services import engagement_service
    engagement_service.log_activity(db, 1, "complete", "exp:1")
    engagement_service.log_activity(db, 1, "bookmark", "exp:1")         # logged, but earns no XP
    assert ss.streak_info(db, 1)["today_xp"] == ss.POINTS["complete"]
