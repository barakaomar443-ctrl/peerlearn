"""End-to-end role journey tests across services, plus search edge cases."""
import pytest

from services import auth_service, explanation_service, rating_service, subject_service


def make_user(db, username, role):
    user, error = auth_service.register_user(
        db, username, f"{username}@test.edu", "passw0rd", username.title(), role
    )
    assert error is None, error
    return user


def session_of(user):
    return {"id": user.id, "role": user.role, "username": user.username}


@pytest.fixture
def world(tmp_db):
    """Admin, explainer, advisor, student, one subject, one explainer post."""
    admin = make_user(tmp_db, "journey_admin", "explainer")  # placeholder; replaced below
    # Register a real admin directly (public registration blocks admins).
    from database import get_connection, hash_password

    conn = get_connection(tmp_db)
    try:
        cur = conn.execute(
            "INSERT INTO users (username, email, password_hash, full_name, role) "
            "VALUES (?, ?, ?, ?, ?)",
            ("journey_root", "jr@test.edu", hash_password("passw0rd"), "Root", "admin"),
        )
        conn.commit()
        admin_id = cur.lastrowid
    finally:
        conn.close()

    admin = auth_service.get_user_by_id(tmp_db, admin_id)
    explainer = make_user(tmp_db, "journey_explainer", "explainer")
    advisor = make_user(tmp_db, "journey_advisor", "advisor")
    student = make_user(tmp_db, "journey_student", "student")
    subject, _ = subject_service.create_subject(
        tmp_db, "Journey Subject", "d", "JourneyCat", admin.role
    )
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject.id, explainer.id, "Journey Post", "desc", "body", "explainer"
    )
    return {
        "db": tmp_db, "admin": admin, "explainer": explainer,
        "advisor": advisor, "student": student,
        "subject": subject, "exp": exp,
    }


# ---- Admin journeys ------------------------------------------------------
def test_admin_full_subject_lifecycle(world):
    db, role = world["db"], "admin"
    s, err = subject_service.create_subject(db, "Life", "d", "C", role)
    assert err is None
    s, err = subject_service.update_subject(db, s.id, "Life2", "d2", "C2", role)
    assert err is None and s.name == "Life2"
    ok, err = subject_service.delete_subject(db, s.id, role)
    assert ok and err is None
    assert subject_service.get_subject(db, s.id) is None


def test_admin_can_edit_and_delete_any_explanation(world):
    db, exp, admin = world["db"], world["exp"], world["admin"]
    updated, err = explanation_service.update_explanation(
        db, exp.id, "Admin Touched", "d", "c", session_of(admin)
    )
    assert err is None and updated.title == "Admin Touched"
    ok, err = explanation_service.delete_explanation(db, exp.id, session_of(admin))
    assert ok


# ---- Explainer journeys --------------------------------------------------
def test_explainer_cannot_touch_others(world):
    db, exp, admin_exp, advisor = (
        world["db"], world["exp"], None, world["advisor"]
    )
    # Advisor publishes their own post, then tries to touch the explainer's.
    sub = world["subject"]
    adv_exp, _ = explanation_service.create_explanation(
        db, sub.id, advisor.id, "Advisor Own", "d", "c", "advisor"
    )
    updated, err = explanation_service.update_explanation(
        db, exp.id, "Hijack", "d", "c", session_of(advisor)
    )
    assert updated is None and "own" in err.lower()
    ok, err = explanation_service.delete_explanation(db, exp.id, session_of(advisor))
    assert not ok


# ---- Student journeys ----------------------------------------------------
def test_student_full_rating_journey(world):
    db, exp, student = world["db"], world["exp"], world["student"]
    rid, err = rating_service.rate_explanation(db, exp.id, student.id, 5, "student")
    assert err is None
    rid, err = rating_service.rate_explanation(db, exp.id, student.id, 3, "student")
    assert err is None
    assert rating_service.get_user_rating(db, exp.id, student.id) == 3
    from database import get_connection

    conn = get_connection(db)
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM ratings WHERE explanation_id = ? AND student_id = ?",
            (exp.id, student.id),
        ).fetchone()[0]
    finally:
        conn.close()
    assert n == 1


def test_student_cannot_publish_or_manage(world):
    db, student = world["db"], world["student"]
    exp, err = explanation_service.create_explanation(
        db, world["subject"].id, student.id, "T", "d", "c", "student"
    )
    assert exp is None and err
    sub, err = subject_service.create_subject(db, "Nope", "d", "G", "student")
    assert sub is None and err


# ---- View counting -------------------------------------------------------
def test_views_rerun_and_session(world):
    db, exp = world["db"], world["exp"]
    seen = set()
    for _ in range(4):  # simulated reruns
        first = exp.id not in seen
        seen.add(exp.id)
        explanation_service.increment_views_once(db, exp.id, not first)
    assert explanation_service.get_explanation(db, exp.id).views == 1
    explanation_service.increment_views_once(db, exp.id, False)  # new session
    assert explanation_service.get_explanation(db, exp.id).views == 2


# ---- Search and escaping -------------------------------------------------
def test_search_finds_content_keywords(world):
    results = explanation_service.list_explanations(world["db"], search="body")
    assert len(results) == 1


def test_search_ignores_wildcards(world):
    """User-typed % and _ must match literally, not act as wildcards."""
    db = world["db"]
    subject_service.create_subject(db, "Wild", "d", "W", "admin")
    explanation_service.create_explanation(
        db, world["subject"].id, world["explainer"].id, "100% Title",
        "d", "plain", "explainer",
    )
    hits = explanation_service.list_explanations(db, search="100%")
    assert len(hits) == 1 and hits[0].title == "100% Title"
    # A bare % must not match everything.
    hits = explanation_service.list_explanations(db, search="%%%")
    assert len(hits) == 0


def test_search_is_case_insensitive(world):
    results = explanation_service.list_explanations(world["db"], search="JOURNEY POST")
    assert len(results) == 1


# ---- Registration guard --------------------------------------------------
def test_public_registration_never_creates_admin(world):
    user, err = auth_service.register_user(
        world["db"], "sneaky_admin", "sa@test.edu", "passw0rd", "Sneaky", "admin"
    )
    assert user is None and err
    assert auth_service.get_user_by_username(world["db"], "sneaky_admin") is None


def test_registration_then_login_roundtrip(world):
    make_user(world["db"], "roundtrip", "student")
    logged, err = auth_service.login_user(world["db"], "roundtrip", "passw0rd")
    assert err is None and logged.username == "roundtrip"
