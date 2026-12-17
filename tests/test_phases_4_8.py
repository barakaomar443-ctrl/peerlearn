"""Tests for Phases 4-8: AI fallback, recommendations, analytics, profiles,
notifications, and admin operations."""
import pytest

from services import (admin_service, ai_service, analytics_service,
                       discussion_service, engagement_service,
                       explanation_service, notification_service,
                       profile_service, rating_service, recommendation_service,
                       subject_service)


@pytest.fixture
def base(tmp_db):
    """One subject, one explanation by a real author, one student."""
    from services import auth_service

    author, _ = auth_service.register_user(
        tmp_db, "base_author", "ba@t.edu", "passw0rd", "Base Author", "explainer"
    )
    student, _ = auth_service.register_user(
        tmp_db, "base_student", "bs@t.edu", "passw0rd", "Base Student", "student"
    )
    subject, _ = subject_service.create_subject(tmp_db, "Base Subj", "d", "G", "admin")
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject.id, author.id, "Base Post", "d",
        "Recursion is a method where the solution depends on solutions to "
        "smaller instances of the same problem. Base cases prevent infinite "
        "calls. Binary trees use recursion for traversal.",
        "explainer",
    )
    return {"db": tmp_db, "subject": subject, "exp": exp,
            "author": author.id, "student": student.id}


# ---- Phase 4: AI assistant --------------------------------------------------
def test_ai_offline_mode_when_unconfigured(base, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "none")
    monkeypatch.delenv("AI_API_KEY", raising=False)
    content = base["exp"].content
    for fn in (ai_service.summarize, ai_service.simplify,
               ai_service.practice_questions, ai_service.mcq, ai_service.hint):
        text, provider = fn(content)
        assert provider == "offline"
        assert text and len(text) > 20


def test_ai_offline_summary_mentions_content(base, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "none")
    monkeypatch.delenv("AI_API_KEY", raising=False)
    text, provider = ai_service.summarize(base["exp"].content)
    assert provider == "offline"
    assert "Recursion" in text or "recursion" in text.lower()


def test_ai_never_crashes_on_empty(base, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "none")
    monkeypatch.delenv("AI_API_KEY", raising=False)
    text, provider = ai_service.summarize("")
    assert provider == "offline" and text


def test_ai_provider_status_safe(base, monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    status = ai_service.get_provider_status()
    assert status["configured"] is False and status["provider"] == "none"


# ---- Phase 4: recommendations --------------------------------------------------
def test_recommendations_exclude_own_and_completed(base):
    db, exp, author, student = (base["db"], base["exp"],
                                base["author"], base["student"])
    subject2, _ = subject_service.create_subject(db, "Rec Subj", "d", "G", "admin")
    explanation_service.create_explanation(db, subject2.id, author, "Other Post", "d", "c", "explainer")
    recs = recommendation_service.recommendations_for_user(db, author)
    assert all(r["author_id"] != author for r in recs) or recs == []


def test_recommendations_prioritize_subject_affinity(base):
    db, author, student, subject = (base["db"], base["author"],
                                    base["student"], base["subject"])
    explanation_service.create_explanation(db, subject.id, author, "Same Subj A", "d", "c", "explainer")
    explanation_service.create_explanation(db, subject.id, author, "Same Subj B", "d", "c", "explainer")
    exp_ids = [e.id for e in explanation_service.list_explanations(db)
               if e.author_id == author]
    from services import interaction_service

    interaction_service.toggle_completion(db, student, exp_ids[-1])
    recs = recommendation_service.recommendations_for_user(db, student)
    assert recs, "expected recommendations"
    assert recs[0]["subject_id"] == subject.id


def test_trending_fallback(base):
    trending = recommendation_service.trending(base["db"])
    assert isinstance(trending, list)


# ---- Phase 5: analytics -----------------------------------------------------
def test_user_stats_counts(base):
    db, exp, author, student = (base["db"], base["exp"],
                                base["author"], base["student"])
    rating_service.rate_explanation(db, exp.id, student, 4, "student")
    discussion_service.add_comment(db, exp.id, student, "nice")
    stats = analytics_service.user_stats(db, student)
    assert stats["ratings_given"] == 1
    assert stats["comments_written"] == 1
    assert stats["completed"] == 0


def test_platform_stats_shape(base):
    stats = analytics_service.platform_stats(base["db"])
    assert stats["users"] >= 1
    assert stats["explanations"] >= 1
    assert stats["avg_rating"] is None or isinstance(stats["avg_rating"], float)


def test_top_subjects_and_authors(base):
    db, exp, student = base["db"], base["exp"], base["student"]
    rating_service.rate_explanation(db, exp.id, student, 5, "student")
    subjects = analytics_service.top_subjects(db)
    assert subjects and subjects[0]["explanation_count"] >= 1
    authors = analytics_service.top_authors(db)
    assert authors and authors[0]["avg_rating"] == 5.0


def test_analytics_does_not_invent_data(base):
    """Empty platform must report zeros, not fabricated numbers."""
    import tempfile, pathlib
    import database

    with tempfile.TemporaryDirectory() as tmp:
        db_path = pathlib.Path(tmp) / "empty.db"
        database.init_db(db_path)
        stats = analytics_service.platform_stats(db_path)
        assert stats["users"] == 0 and stats["explanations"] == 0
        assert stats["avg_rating"] is None


# ---- Phase 6: profiles --------------------------------------------------------
def test_get_profile(base):
    profile = profile_service.get_profile(base["db"], 1)
    assert profile["username"] is not None
    assert profile["explanations"] is not None


def test_update_profile_owner_only(base):
    db, author = base["db"], base["author"]
    err = profile_service.update_profile(db, author, "New Name",
                                         {"id": author + 1000, "role": "student"})
    assert err and "own" in err.lower()
    err = profile_service.update_profile(db, author, "New Name",
                                         {"id": author, "role": "student"})
    assert err is None
    assert profile_service.get_profile(db, author)["full_name"] == "New Name"


def test_change_password_flow(base):
    db, author = base["db"], base["author"]
    from services import auth_service

    err = profile_service.change_password(db, author, "wrong", "newpass99")
    assert err and "incorrect" in err.lower()
    err = profile_service.change_password(db, author, "passw0rd", "short")
    assert err and "8 characters" in err
    err = profile_service.change_password(db, author, "passw0rd", "newpass99")
    assert err is None
    user, err = auth_service.login_user(db, "base_author", "newpass99")
    assert err is None


# ---- Phase 7: notifications ---------------------------------------------------
def test_notification_on_rating(base):
    db, exp, author, student = (base["db"], base["exp"],
                                base["author"], base["student"])
    before = notification_service.unread_count(db, author)
    rating_service.rate_explanation(db, exp.id, student, 5, "student")
    assert notification_service.unread_count(db, author) == before + 1


def test_no_self_notification(base):
    db, exp, author = base["db"], base["exp"], base["author"]
    before = notification_service.unread_count(db, author)
    rating_service.rate_explanation(db, exp.id, author, 5, "explainer")
    assert notification_service.unread_count(db, author) == before


def test_notification_on_comment(base):
    db, exp, author, student = (base["db"], base["exp"],
                                base["author"], base["student"])
    before = notification_service.unread_count(db, author)
    discussion_service.add_comment(db, exp.id, student, "a comment")
    assert notification_service.unread_count(db, author) == before + 1


def test_mark_all_read(base):
    db, exp, author, student = (base["db"], base["exp"],
                                base["author"], base["student"])
    rating_service.rate_explanation(db, exp.id, student, 5, "student")
    notification_service.mark_all_read(db, author)
    assert notification_service.unread_count(db, author) == 0
    assert len(notification_service.list_notifications(db, author)) >= 1


# ---- Phase 8: admin operations -------------------------------------------------
def test_change_role_admin_only(base):
    db, student = base["db"], base["student"]
    from services import auth_service

    admin_user, _ = auth_service.register_user(
        db, "phase8_admin", "p8@t.edu", "passw0rd", "P8 Admin", "student"
    )
    # Promote via direct update (public registration blocks admins).
    from database import get_connection

    conn = get_connection(db)
    try:
        conn.execute("UPDATE users SET role = 'admin' WHERE id = ?", (admin_user.id,))
        conn.commit()
    finally:
        conn.close()

    admin_actor = {"id": admin_user.id, "role": "admin"}
    err = admin_service.change_user_role(db, {"id": student, "role": "student"},
                                         student, "explainer")
    assert err and "administrators" in err.lower()
    err = admin_service.change_user_role(db, admin_actor, student, "explainer")
    assert err is None


def test_admin_cannot_change_own_role(base):
    db, author = base["db"], base["author"]
    err = admin_service.change_user_role(db, {"id": author, "role": "admin"},
                                         author, "student")
    assert err and "own" in err.lower()


def test_delete_user_cascades(base):
    db, exp, author, student = (base["db"], base["exp"],
                                base["author"], base["student"])
    discussion_service.add_comment(db, exp.id, student, "will vanish")
    ok, err = admin_service.delete_user(db, {"id": author, "role": "admin"}, student)
    assert ok and err is None
    from database import get_connection

    conn = get_connection(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM users WHERE id = ?",
                            (student,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM comments WHERE author_id = ?",
                            (student,)).fetchone()[0] == 0
    finally:
        conn.close()


def test_admin_cannot_delete_self(base):
    db, author = base["db"], base["author"]
    ok, err = admin_service.delete_user(db, {"id": author, "role": "admin"}, author)
    assert not ok and err


def test_export_users_csv(base):
    csv_data = admin_service.export_users_csv(base["db"])
    assert csv_data and "username" in csv_data and "base_author" in csv_data


def test_export_platform_json(base):
    import json

    data = json.loads(admin_service.export_platform_json(base["db"]))
    assert set(data) >= {"users", "subjects", "explanations", "ratings"}


def test_suspended_column_exists(base):
    from database import get_connection

    conn = get_connection(base["db"])
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    finally:
        conn.close()
    assert "account_status" in cols
