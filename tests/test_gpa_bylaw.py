"""GPA rules from the faculty bylaw (Damanhour FCI, credit-hour system), articles 21-25."""
import pytest

from database import get_connection, hash_password, init_db
from services import gpa_service as g


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "gpa.db"
    init_db(path)
    conn = get_connection(path)
    conn.execute("INSERT INTO users (id, username, email, password_hash, full_name, role) VALUES (1,'s','s@x.io',?, 'S','student')",
                 (hash_password("Passw0rd!"),))
    conn.commit()
    conn.close()
    return path


def term(db, name, *courses):
    summary, error = g.add_term(db, 1, name, [dict(name=n, credits=h, grade=gr, **({"retake": True} if rt else {}))
                                               for n, h, gr, rt in [(c + (False,))[:4] for c in courses]])
    assert error is None, error
    return summary


@pytest.mark.parametrize("percent,grade,points", [
    (100, "A+", 4.0), (96, "A+", 4.0), (95.99, "A", 3.7), (92, "A", 3.7), (91.9, "A-", 3.4), (88, "A-", 3.4),
    (87.9, "B+", 3.2), (84, "B+", 3.2), (83.9, "B", 3.0), (80, "B", 3.0), (79.9, "B-", 2.8), (76, "B-", 2.8),
    (75.9, "C+", 2.6), (72, "C+", 2.6), (71.9, "C", 2.4), (68, "C", 2.4), (67.9, "C-", 2.2), (64, "C-", 2.2),
    (63.9, "D+", 2.0), (60, "D+", 2.0), (59.9, "D", 1.5), (55, "D", 1.5), (54.9, "D-", 1.0), (50, "D-", 1.0),
    (49.9, "F", 0.0), (0, "F", 0.0)])
def test_article_21_percentage_to_grade_and_points(percent, grade, points):
    assert g.grade_from_percent(percent) == grade and g.GRADE_POINTS[grade] == points


def test_percent_outside_range_is_rejected():
    assert g.grade_from_percent(101) is None and g.grade_from_percent(-1) is None and g.grade_from_percent("x") is None


def test_semester_gpa_uses_every_registered_course_including_failed(db):
    s = term(db, "T1", ("Math", 3, "A"), ("Phys", 3, "F"))
    assert s["terms"][0]["term_gpa"] == 1.85          # (3*3.7 + 0) / 6


def test_cgpa_counts_only_passed_courses_until_a_failed_one_is_retaken(db):
    s = term(db, "T1", ("Math", 3, "A"), ("Phys", 3, "F"))
    assert s["cumulative_gpa"] == 3.7 and s["credits"] == 3
    s = term(db, "T2", ("Phys", 3, "A+"))               # retake: capped at B, hours counted once
    assert s["cumulative_gpa"] == 3.35 and s["credits"] == 6


def test_retake_never_exceeds_b_and_best_attempt_is_kept(db):
    term(db, "T1", ("Alg", 3, "D"), ("Intro", 3, "A"))
    s = term(db, "T2", ("Alg", 3, "A+"))               # auto-detected retake -> 3.0
    assert s["terms"][1]["courses"][0]["points"] == 3.0 and s["terms"][1]["courses"][0]["retake"] is True
    assert s["cumulative_gpa"] == 3.35
    s = term(db, "T3", ("Alg", 3, "C"))                # a worse retake does not lower the best grade
    assert s["cumulative_gpa"] == 3.35 and s["credits"] == 6


def test_explicit_retake_flag_for_a_course_first_taken_before_the_app(db):
    s = term(db, "T1", ("Old course", 3, "A+", True))
    assert s["cumulative_gpa"] == 3.0


def test_incomplete_and_withdrawn_are_not_counted(db):
    s = term(db, "T1", ("A", 3, "B"), ("B", 3, "I"), ("C", 3, "W"))
    assert s["terms"][0]["credits"] == 3 and s["cumulative_gpa"] == 3.0 and s["credits"] == 3


def test_first_semester_is_exempt_from_the_warning(db):
    s = term(db, "T1", ("A", 3, "D"))
    assert s["below_pass"] and s["warning_count"] == 0 and s["status"] == "warning"


def test_four_consecutive_warnings_mean_dismissal_and_three_is_the_final_warning(db):
    term(db, "T1", ("C1", 3, "D"))
    for i in range(2, 4):
        s = term(db, f"T{i}", (f"C{i}", 3, "D"))
    assert s["consecutive_warnings"] == 2 and s["status"] == "warning"
    s = term(db, "T4", ("C4", 3, "D"))
    assert s["consecutive_warnings"] == 3 and s["status"] == "final"
    s = term(db, "T5", ("C5", 3, "D"))
    assert s["consecutive_warnings"] == 4 and s["status"] == "dismissal"


def test_six_non_consecutive_warnings_mean_dismissal(db):
    term(db, "T0", ("Base", 12, "C-"))                  # admission semester (exempt), CGPA 2.2
    n, s, longest = 0, None, 0
    while n < 60:                                      # alternate: dip below 2.0, then recover above it
        n += 1
        bad = True
        while bad:
            s = term(db, f"S{n}", (f"Bad{n}", 12, "D-"))
            n += 1
            bad = not s["below_pass"]
        longest = max(longest, s["consecutive_warnings"])
        if s["status"] == "dismissal":
            break
        recovering = True
        while recovering:
            s = term(db, f"S{n}", (f"Good{n}", 12, "A+"))
            n += 1
            recovering = s["below_pass"]
            longest = max(longest, s["consecutive_warnings"])
    assert s["warning_count"] == g.MAX_TOTAL_WARNINGS and s["status"] == "dismissal"
    assert longest < g.MAX_CONSECUTIVE_WARNINGS        # dismissed by the "6 separate" rule, not the "4 in a row" rule


@pytest.mark.parametrize("cgpa,expected", [(3.5, "Excellent"), (3.49, "Very Good"), (3.0, "Very Good"), (2.99, "Good"),
                                           (2.5, "Good"), (2.49, "Pass"), (2.0, "Pass"), (1.99, "Weak"), (1.0, "Weak"),
                                           (0.99, "Very Weak")])
def test_overall_grade_thresholds(cgpa, expected):
    assert g.overall_grade(cgpa)[0] == expected


@pytest.mark.parametrize("hours,level", [(0, 1), (35, 1), (36, 2), (71, 2), (72, 3), (107, 3), (108, 4), (142, 4)])
def test_article_24_level_from_passed_hours(hours, level):
    assert g.level_from_hours(hours)[0] == level
