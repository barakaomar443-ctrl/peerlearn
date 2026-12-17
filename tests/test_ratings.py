"""Tests for the rating system."""
from services import auth_service, explanation_service, subject_service


def make_explanation(db, author_username="author_x"):
    """Create a real explainer user and one explanation owned by them."""
    author, _ = auth_service.register_user(
        db, author_username, f"{author_username}@test.edu", "passw0rd",
        author_username.title(), "explainer",
    )
    subject, _ = subject_service.create_subject(db, f"Subj-{author_username}", "d", "G", "admin")
    exp, _ = explanation_service.create_explanation(
        db, subject.id, author.id, "Rateable", "d", "content", "explainer"
    )
    return exp.id


def make_student(db, username):
    user, _ = auth_service.register_user(
        db, username, f"{username}@test.edu", "passw0rd", username.title(), "student"
    )
    return user.id


def test_student_can_rate(seeded_db):
    exp_id = make_explanation(seeded_db)
    student_id = make_student(seeded_db, "rater_a")
    rating_id, error = rating_service_rate(seeded_db, exp_id, student_id, 5)
    assert error is None
    assert rating_id is not None


def rating_service_rate(db, exp_id, student_id, score):
    from services import rating_service

    return rating_service.rate_explanation(db, exp_id, student_id, score, "student")


def test_rating_score_persisted(seeded_db):
    exp_id = make_explanation(seeded_db)
    student_id = make_student(seeded_db, "rater_b")
    from services import rating_service

    rating_service.rate_explanation(seeded_db, exp_id, student_id, 4, "student")
    assert rating_service.get_user_rating(seeded_db, exp_id, student_id) == 4


def test_cannot_rate_twice_creates_duplicate(seeded_db):
    exp_id = make_explanation(seeded_db)
    student_id = make_student(seeded_db, "rater_c")
    from services import rating_service

    rating_service.rate_explanation(seeded_db, exp_id, student_id, 5, "student")
    # A second call must update, not insert a new row.
    rating_service.rate_explanation(seeded_db, exp_id, student_id, 2, "student")
    from database import get_connection

    conn = get_connection(seeded_db)
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM ratings WHERE explanation_id = ? AND student_id = ?",
            (exp_id, student_id),
        ).fetchone()[0]
    finally:
        conn.close()
    assert n == 1


def test_rating_update(seeded_db):
    exp_id = make_explanation(seeded_db)
    student_id = make_student(seeded_db, "rater_d")
    from services import rating_service

    rating_service.rate_explanation(seeded_db, exp_id, student_id, 1, "student")
    rating_service.rate_explanation(seeded_db, exp_id, student_id, 5, "student")
    assert rating_service.get_user_rating(seeded_db, exp_id, student_id) == 5


def test_author_cannot_rate_own(seeded_db):
    author, _ = auth_service.register_user(
        seeded_db, "self_author", "self_author@test.edu", "passw0rd", "Self", "explainer"
    )
    subject, _ = subject_service.create_subject(seeded_db, "Own Subj", "d", "G", "admin")
    exp, _ = explanation_service.create_explanation(
        seeded_db, subject.id, author.id, "Mine", "d", "content", "explainer"
    )
    from services import rating_service

    rating_id, error = rating_service.rate_explanation(
        seeded_db, exp.id, author.id, 5, "explainer"
    )
    assert rating_id is None
    assert "own" in error.lower()
    assert rating_service.get_user_rating(seeded_db, exp.id, author.id) is None


def test_rating_out_of_range_rejected(seeded_db):
    exp_id = make_explanation(seeded_db)
    student_id = make_student(seeded_db, "rater_e")
    from services import rating_service

    for bad_score in (0, 6, -1):
        rating_id, error = rating_service.rate_explanation(
            seeded_db, exp_id, student_id, bad_score, "student"
        )
        assert rating_id is None
        assert "1 and 5" in error


def test_rating_average_and_count(seeded_db):
    exp_id = make_explanation(seeded_db)
    from services import rating_service

    for i, score in enumerate([5, 3, 4]):
        student_id = make_student(seeded_db, f"rater_avg_{i}")
        rating_service.rate_explanation(seeded_db, exp_id, student_id, score, "student")
    avg, count = rating_service.get_rating_summary(seeded_db, exp_id)
    assert count == 3
    assert abs(avg - 4.0) < 0.01


def test_summary_empty_when_unrated(seeded_db):
    exp_id = make_explanation(seeded_db)
    from services import rating_service

    avg, count = rating_service.get_rating_summary(seeded_db, exp_id)
    assert avg is None
    assert count == 0


def test_different_students_can_rate_same_explanation(seeded_db):
    exp_id = make_explanation(seeded_db)
    from services import rating_service

    for i in range(4):
        student_id = make_student(seeded_db, f"rater_multi_{i}")
        _, error = rating_service.rate_explanation(
            seeded_db, exp_id, student_id, 4, "student"
        )
        assert error is None
    avg, count = rating_service.get_rating_summary(seeded_db, exp_id)
    assert count == 4


def test_rating_reflected_in_explanation_listing(seeded_db):
    exp_id = make_explanation(seeded_db)
    from services import rating_service

    s1 = make_student(seeded_db, "rater_list_a")
    s2 = make_student(seeded_db, "rater_list_b")
    rating_service.rate_explanation(seeded_db, exp_id, s1, 5, "student")
    rating_service.rate_explanation(seeded_db, exp_id, s2, 3, "student")
    exp = explanation_service.get_explanation(seeded_db, exp_id)
    assert exp.rating_count == 2
    assert abs(exp.avg_rating - 4.0) < 0.01
