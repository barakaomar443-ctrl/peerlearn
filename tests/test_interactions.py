"""Tests for Phase 2: interactions (bookmarks, completions, reactions, reports, tags)."""
import pytest

from services import engagement_service, explanation_service, interaction_service, subject_service


@pytest.fixture
def world(tmp_db):
    from services import auth_service

    author, _ = auth_service.register_user(
        tmp_db, "p2_author", "p2@t.edu", "passw0rd", "P2 Author", "explainer"
    )
    user, _ = auth_service.register_user(
        tmp_db, "p2_user", "p2u@t.edu", "passw0rd", "P2 User", "student"
    )
    subject, _ = subject_service.create_subject(tmp_db, "P2 Subject", "d", "G", "admin")
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject.id, author.id, "P2 Post", "d", "content with details", "explainer"
    )
    return {"db": tmp_db, "exp": exp.id, "author": author.id, "user": user.id,
            "admin_actor": {"role": "admin"}}


def test_bookmark_toggle_on_off(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    active, err = interaction_service.toggle_bookmark(db, user, exp)
    assert err is None and active is True
    assert interaction_service.is_bookmarked(db, user, exp)
    active, _ = interaction_service.toggle_bookmark(db, user, exp)
    assert active is False
    assert not interaction_service.is_bookmarked(db, user, exp)


def test_bookmark_list(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    interaction_service.toggle_bookmark(db, user, exp)
    saved = interaction_service.list_bookmarks(db, user)
    assert len(saved) == 1 and saved[0]["id"] == exp


def test_completion_tracking(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    active, _ = interaction_service.toggle_completion(db, user, exp)
    assert active is True
    assert exp in interaction_service.list_completed_ids(db, user)
    assert interaction_service.count_completions(db, user) == 1
    interaction_service.toggle_completion(db, user, exp)
    assert interaction_service.count_completions(db, user) == 0


def test_related_explanations(world):
    db, exp, author = world["db"], world["exp"], world["author"]
    # Same subject as the fixture's explanation, so it shows as related.
    subject_row = subject_service.list_subjects(db)[0]
    other, _ = explanation_service.create_explanation(
        db, subject_row.id, author, "Sibling Post", "d", "c", "explainer"
    )
    related = interaction_service.list_related(db, exp)
    assert len(related) == 1 and related[0]["id"] == other.id


def test_reactions_toggle(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    active, err = engagement_service.toggle_reaction(db, exp, user, "like")
    assert err is None and active is True
    assert engagement_service.get_reactions(db, exp)["like"] == 1
    active, _ = engagement_service.toggle_reaction(db, exp, user, "like")
    assert active is False
    assert engagement_service.get_reactions(db, exp)["like"] == 0


def test_reactions_invalid_type_rejected(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    active, err = engagement_service.toggle_reaction(db, exp, user, "heart")
    assert active is False and err


def test_report_explanation(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    report_id, err = engagement_service.report_explanation(db, exp, user, "spam", "details")
    assert err is None
    reports = engagement_service.list_reports(db, status="open")
    assert len(reports) == 1 and reports[0]["reason"] == "spam"


def test_report_invalid_reason(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    report_id, err = engagement_service.report_explanation(db, exp, user, "because")
    assert report_id is None and err


def test_resolve_report_admin_only(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    report_id, _ = engagement_service.report_explanation(db, exp, user, "other")
    err = engagement_service.resolve_report(db, report_id, "resolved", {"role": "student"})
    assert err
    err = engagement_service.resolve_report(db, report_id, "resolved", {"role": "admin"})
    assert err is None
    assert engagement_service.list_reports(db, status="open") == []


def test_tags(world):
    db, exp = world["db"], world["exp"]
    engagement_service.set_tags(db, exp, ["Python", "  sorting ", "python"])
    assert engagement_service.get_tags(db, exp) == ["python", "sorting"]


def test_recently_viewed(world):
    db, exp, user = world["db"], world["exp"], world["user"]
    engagement_service.record_view(db, user, exp)
    engagement_service.record_view(db, user, exp)  # upsert, no duplicate
    recent = engagement_service.list_recently_viewed(db, user)
    assert len(recent) == 1 and recent[0]["id"] == exp


def test_achievements_flow(world):
    db, exp, author = world["db"], world["exp"], world["author"]
    newly = engagement_service.check_and_award(db, author)
    assert "first_explanation" in newly
    again = engagement_service.check_and_award(db, author)
    assert "first_explanation" not in again  # never re-awarded
    badges = engagement_service.list_user_achievements(db, author)
    assert any(b["code"] == "first_explanation" and b["earned"] for b in badges)


def test_activity_log(world):
    db, user = world["db"], world["user"]
    engagement_service.log_activity(db, user, "view", "something")
    activity = engagement_service.get_activity(db, user)
    assert len(activity) == 1 and activity[0]["action"] == "view"
