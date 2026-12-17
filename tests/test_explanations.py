"""Tests for explanation creation, editing, permissions, and view counting."""
from services import auth_service, explanation_service, subject_service


def make_user(db, username, role):
    user, _ = auth_service.register_user(
        db, username, f"{username}@test.edu", "passw0rd", username.title(), role
    )
    return user.id


def make_subject(db, name="Test Subject"):
    subject, _ = subject_service.create_subject(db, name, "desc", "General", "admin")
    return subject.id


def test_explainer_can_create(tmp_db):
    subject_id = make_subject(tmp_db)
    author_id = make_user(tmp_db, "explainer_one", "explainer")
    exp, error = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "Recursion", "A short intro", "Content here",
        "explainer",
    )
    assert error is None
    assert exp.title == "Recursion"
    assert exp.views == 0


def test_student_cannot_create(tmp_db):
    subject_id = make_subject(tmp_db)
    exp, error = explanation_service.create_explanation(
        tmp_db, subject_id, 999, "Nope", "d", "content", "student"
    )
    assert exp is None
    assert "only explainers" in error.lower()


def test_author_can_edit_own(tmp_db):
    subject_id = make_subject(tmp_db)
    author_id = make_user(tmp_db, "explainer_own", "explainer")
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "Original", "d", "original content", "explainer"
    )
    actor = {"id": author_id, "role": "explainer"}
    updated, error = explanation_service.update_explanation(
        tmp_db, exp.id, "Revised", "d", "revised content", actor
    )
    assert error is None
    assert updated.title == "Revised"
    assert updated.content == "revised content"


def test_author_cannot_edit_others(tmp_db):
    subject_id = make_subject(tmp_db)
    author_id = make_user(tmp_db, "explainer_a", "explainer")
    other_id = make_user(tmp_db, "explainer_b", "explainer")
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "Someone Else's", "d", "content", "explainer"
    )
    actor = {"id": other_id, "role": "explainer"}  # a different explainer
    updated, error = explanation_service.update_explanation(
        tmp_db, exp.id, "Hacked Title", "d", "content", actor
    )
    assert updated is None
    assert "only edit your own" in error.lower()


def test_admin_can_edit_any(tmp_db):
    subject_id = make_subject(tmp_db)
    author_id = make_user(tmp_db, "explainer_c", "explainer")
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "By Explainer", "d", "content", "explainer"
    )
    # Public registration blocks admin accounts, so insert one directly
    # the way the platform owner would.
    from database import get_connection, hash_password

    conn = get_connection(tmp_db)
    try:
        cursor = conn.execute(
            "INSERT INTO users (username, email, password_hash, full_name, role) VALUES (?, ?, ?, ?, ?)",
            ("root_admin", "root@test.edu", hash_password("passw0rd"), "Root", "admin"),
        )
        conn.commit()
        admin_id = cursor.lastrowid
    finally:
        conn.close()
    actor = {"id": admin_id, "role": "admin"}
    updated, error = explanation_service.update_explanation(
        tmp_db, exp.id, "By Admin", "d", "content", actor
    )
    assert error is None
    assert updated.title == "By Admin"


def test_author_can_delete_own(tmp_db):
    subject_id = make_subject(tmp_db)
    author_id = make_user(tmp_db, "explainer_d", "explainer")
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "To Delete", "d", "content", "explainer"
    )
    actor = {"id": author_id, "role": "explainer"}
    ok, error = explanation_service.delete_explanation(tmp_db, exp.id, actor)
    assert ok is True
    assert explanation_service.get_explanation(tmp_db, exp.id) is None


def test_author_cannot_delete_others(tmp_db):
    subject_id = make_subject(tmp_db)
    author_id = make_user(tmp_db, "explainer_e", "explainer")
    other_id = make_user(tmp_db, "explainer_f", "explainer")
    exp, _ = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "Stays", "d", "content", "explainer"
    )
    actor = {"id": other_id, "role": "explainer"}
    ok, error = explanation_service.delete_explanation(tmp_db, exp.id, actor)
    assert ok is False
    assert explanation_service.get_explanation(tmp_db, exp.id) is not None


def test_create_requires_title_and_content(tmp_db):
    subject_id = make_subject(tmp_db)
    author_id = make_user(tmp_db, "explainer_g", "explainer")
    exp, error = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "", "d", "content", "explainer"
    )
    assert error == "Title is required."
    exp, error = explanation_service.create_explanation(
        tmp_db, subject_id, author_id, "Title", "d", "", "explainer"
    )
    assert error == "Explanation content is required."


def test_search_by_title_keyword(seeded_db):
    results = explanation_service.list_explanations(seeded_db, search="Big-O")
    assert len(results) == 1
    assert "Big-O" in results[0].title


def test_search_by_content_keyword(seeded_db):
    results = explanation_service.list_explanations(seeded_db, search="binary search")
    assert len(results) >= 1


def test_search_case_insensitive(seeded_db):
    results = explanation_service.list_explanations(seeded_db, search="BINARY SEARCH")
    assert len(results) >= 1


def test_filter_by_subject(seeded_db):
    subjects = subject_service.list_subjects(seeded_db)
    algo = next(s for s in subjects if s.name == "Algorithms")
    results = explanation_service.list_explanations(seeded_db, subject_id=algo.id)
    assert len(results) == 1
    assert results[0].subject_name == "Algorithms"


def test_filter_by_category(seeded_db):
    results = explanation_service.list_explanations(seeded_db, category="Core CS")
    assert len(results) == 4
    assert all(e.subject_name in ("Data Structures", "Algorithms", "Databases") for e in results)


def test_empty_search_returns_all(seeded_db):
    results = explanation_service.list_explanations(seeded_db)
    assert len(results) == 4


def test_view_count_increments_once_per_session(seeded_db):
    """Simulate the session guard: reruns must not double-count views."""
    exp = explanation_service.list_explanations(seeded_db)[0]
    session_views = set()

    for _ in range(3):  # three reruns of the same page view
        first_time = exp.id not in session_views
        session_views.add(exp.id)
        explanation_service.increment_views_once(seeded_db, exp.id, not first_time)

    refreshed = explanation_service.get_explanation(seeded_db, exp.id)
    assert refreshed.views == 1


def test_view_count_two_distinct_sessions(seeded_db):
    """Two different sessions viewing the same explanation count twice."""
    exp = explanation_service.list_explanations(seeded_db)[0]
    explanation_service.increment_views_once(seeded_db, exp.id, False)
    explanation_service.increment_views_once(seeded_db, exp.id, False)
    refreshed = explanation_service.get_explanation(seeded_db, exp.id)
    assert refreshed.views == 2
