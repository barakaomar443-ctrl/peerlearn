"""
GPA service, following the Faculty of Computers and Information (Damanhour University)
credit-hour bylaw, articles 21-25 (bylaw version 18 Jul 2023).

* Art. 21 grading: percentage -> letter -> points (4.0 scale, 13 grades with D-).
  A course is passed from 50%; the minimum cumulative GPA is 2.0.
  Semester GPA = sum(points x hours) / hours registered in the semester.
  CGPA = sum(points x hours) / hours, over the courses the student has PASSED.
  (Failed courses enter the CGPA only once they are passed in a retake.)
* Art. 21 overall grade: Excellent >= 3.5, Very Good >= 3.0, Good >= 2.5, Pass >= 2.0,
  Weak >= 1.0, Very Weak < 1.0.
* Art. 22 academic warning: a CGPA below 2.0 at the end of any semester except the first
  semester of admission puts the student under academic observation and warns them.
* Art. 23 retakes: the course counts once (its hours once); the best grade of all attempts is
  used, and a retake grade is capped at B (3.0).
* Art. 24 level by passed hours: <36 first, 36-<72 second, 72-<108 third, 108+ fourth.
* Art. 25 dismissal: academic warnings in 4 consecutive regular semesters or 6 non-consecutive
  ones. (Semesters with suspended enrolment are not tracked by this app, so remove them by
  not entering them.)
"""

from database import get_connection

PASS_GPA = 2.0
MAX_CONSECUTIVE_WARNINGS = 4
MAX_TOTAL_WARNINGS = 6
RETAKE_CAP = 3.0                      # a retake never earns more than B

GRADE_POINTS = {
    "A+": 4.0, "A": 3.7, "A-": 3.4,
    "B+": 3.2, "B": 3.0, "B-": 2.8,
    "C+": 2.6, "C": 2.4, "C-": 2.2,
    "D+": 2.0, "D": 1.5, "D-": 1.0,
    "F": 0.0,
}
# Incomplete / withdrawn: no points, and the hours are not counted.
NO_POINTS = ("I", "W")

# (minimum percentage, grade), highest first.
PERCENT_BANDS = [(96, "A+"), (92, "A"), (88, "A-"), (84, "B+"), (80, "B"), (76, "B-"),
                 (72, "C+"), (68, "C"), (64, "C-"), (60, "D+"), (55, "D"), (50, "D-")]
PERCENT_RANGES = {"A+": "96+", "A": "92-<96", "A-": "88-<92", "B+": "84-<88", "B": "80-<84", "B-": "76-<80",
                  "C+": "72-<76", "C": "68-<72", "C-": "64-<68", "D+": "60-<64", "D": "55-<60",
                  "D-": "50-<55", "F": "<50"}

# (minimum CGPA, English, Arabic)
OVERALL_GRADES = [(3.5, "Excellent", "ممتاز"), (3.0, "Very Good", "جيد جداً"), (2.5, "Good", "جيد"),
                  (2.0, "Pass", "مقبول"), (1.0, "Weak", "ضعيف"), (0.0, "Very Weak", "ضعيف جداً")]
# (minimum passed hours, number, English, Arabic)
LEVELS = [(108, 4, "Senior", "المستوى الرابع"), (72, 3, "Junior", "المستوى الثالث"),
          (36, 2, "Sophomore", "المستوى الثاني"), (0, 1, "Freshman", "المستوى الأول")]


def grade_from_percent(percent):
    """Letter grade for a course mark out of 100 (None if outside 0-100)."""
    try:
        percent = float(percent)
    except (TypeError, ValueError):
        return None
    if not 0 <= percent <= 100:
        return None
    for minimum, grade in PERCENT_BANDS:
        if percent >= minimum:
            return grade
    return "F"


def overall_grade(cgpa):
    """(English, Arabic) overall grade for a CGPA, or (None, None)."""
    if cgpa is None:
        return None, None
    for minimum, en, ar in OVERALL_GRADES:
        if cgpa >= minimum:
            return en, ar
    return OVERALL_GRADES[-1][1], OVERALL_GRADES[-1][2]


def level_from_hours(passed_hours):
    """(number, English, Arabic) for the hours a student has passed."""
    for minimum, number, en, ar in LEVELS:
        if passed_hours >= minimum:
            return number, en, ar
    return 1, "Freshman", "المستوى الأول"


def _points(course, retake=None):
    pts = GRADE_POINTS[course["grade"]]
    if retake if retake is not None else course.get("retake"):
        pts = min(pts, RETAKE_CAP)
    return pts


def semester_totals(courses):
    """(quality_points, credits) of the courses registered in one semester (I and W excluded)."""
    counted = [c for c in courses if c["grade"] in GRADE_POINTS]
    points = sum(c["credits"] * _points(c) for c in counted)
    credits = sum(c["credits"] for c in counted)
    return points, credits


def gpa_of(points, credits):
    return round(points / credits, 2) if credits else None


def validate_courses(courses):
    clean = []
    for c in courses or []:
        name = (c.get("name") or "").strip()
        try:
            credits = float(c.get("credits") or 0)
        except (TypeError, ValueError):
            return None, "Credit hours must be a number."
        grade = c.get("grade")
        if not name:
            continue  # unused row: only rows with a course name are counted
        if not 0 < credits <= 12:
            return None, "Credit hours must be between 0 and 12."
        if grade not in GRADE_POINTS and grade not in NO_POINTS:
            return None, "Choose a valid grade."
        clean.append({"name": name[:100], "credits": credits, "grade": grade, "retake": bool(c.get("retake"))})
    if not clean:
        return None, "Add at least one course with credit hours."
    return clean, None


def add_term(db_path, user_id, name, courses):
    """Save a semester. Returns (summary_dict, error)."""
    name = (name or "").strip()
    if not name:
        return None, "Semester name is required."
    if len(name) > 60:
        return None, "Semester name must be 60 characters or fewer."
    clean, error = validate_courses(courses)
    if error:
        return None, error
    conn = get_connection(db_path)
    try:
        cur = conn.execute("INSERT INTO gpa_terms (user_id, name) VALUES (?, ?)", (user_id, name))
        term_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO gpa_courses (term_id, name, credits, grade, retake) VALUES (?, ?, ?, ?, ?)",
            [(term_id, c["name"], c["credits"], c["grade"], int(c["retake"])) for c in clean],
        )
        conn.commit()
    finally:
        conn.close()
    summary = get_summary(db_path, user_id)
    last = summary["terms"][-1]
    if last["warning_number"]:
        from services import notification_service
        notification_service.notify(
            db_path, user_id,
            f"Academic warning {last['warning_number']}: your cumulative GPA is {summary['cumulative_gpa']:.2f}, "
            f"below {PASS_GPA:.1f}. Consecutive warnings: {summary['consecutive_warnings']} of "
            f"{MAX_CONSECUTIVE_WARNINGS}, total: {summary['warning_count']} of {MAX_TOTAL_WARNINGS}.",
            category="general",
        )
    return summary, None


def delete_term(db_path, user_id, term_id):
    conn = get_connection(db_path)
    try:
        cur = conn.execute("DELETE FROM gpa_terms WHERE id = ? AND user_id = ?", (term_id, user_id))
        conn.commit()
        return None if cur.rowcount else "Semester not found."
    finally:
        conn.close()


def required_next_gpa(points, credits, next_credits, target=PASS_GPA):
    """GPA needed next semester so the cumulative GPA reaches `target` (assuming every course is passed)."""
    if next_credits <= 0:
        return None
    needed = (target * (credits + next_credits) - points) / next_credits
    needed = max(0.0, round(needed, 2))
    result = {"needed": needed, "reachable": needed <= 4.0, "terms_at_max": None}
    if not result["reachable"]:
        k = 1
        while k < 20:  # at most 20 semesters of 4.0 to recover
            if (points + 4.0 * next_credits * k) / (credits + next_credits * k) >= target:
                break
            k += 1
        result["terms_at_max"] = k
    return result


def _cumulative(attempts):
    """CGPA basis over passed courses. Each course counts once with the best grade of its attempts."""
    points = credits = 0.0
    for tries in attempts.values():
        best = max(tries, key=lambda a: a["points"])
        if best["points"] > 0:                       # passed (anything above F)
            points += best["credits"] * best["points"]
            credits += best["credits"]
    return points, credits


def get_summary(db_path, user_id):
    """All semesters with running GPA, warning status (art. 22/25), overall grade and level."""
    conn = get_connection(db_path)
    try:
        terms = conn.execute(
            "SELECT id, name, created_at FROM gpa_terms WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
        out, attempts, seen = [], {}, set()
        total_warnings = run = 0
        cum_points = cum_credits = 0.0
        for index, t in enumerate(terms):
            courses = [dict(r) for r in conn.execute(
                "SELECT name, credits, grade, retake FROM gpa_courses WHERE term_id = ? ORDER BY id", (t["id"],))]
            for c in courses:
                key = c["name"].strip().lower()
                c["retake"] = bool(c["retake"]) or key in seen      # a repeated course name is a retake
                c["points"] = GRADE_POINTS.get(c["grade"])
                if c["points"] is not None:
                    c["points"] = _points(c)
                    attempts.setdefault(key, []).append({"credits": c["credits"], "points": c["points"]})
            seen.update(c["name"].strip().lower() for c in courses)
            points, credits = semester_totals(courses)
            cum_points, cum_credits = _cumulative(attempts)
            cum = gpa_of(cum_points, cum_credits)
            below = cum is not None and cum < PASS_GPA
            warned = below and index > 0                             # first semester of admission is exempt
            run = run + 1 if warned else 0
            total_warnings += 1 if warned else 0
            out.append({
                "id": t["id"], "name": t["name"], "courses": courses, "credits": credits,
                "term_gpa": gpa_of(points, credits), "cumulative_gpa": cum,
                "below_pass": below, "warning_number": total_warnings if warned else 0,
                "consecutive_number": run if warned else 0,
            })
        cumulative = gpa_of(cum_points, cum_credits)
        if run >= MAX_CONSECUTIVE_WARNINGS or total_warnings >= MAX_TOTAL_WARNINGS:
            status = "dismissal"
        elif run == MAX_CONSECUTIVE_WARNINGS - 1 or total_warnings == MAX_TOTAL_WARNINGS - 1:
            status = "final"
        elif run or (out and out[-1]["below_pass"]):
            status = "warning"
        else:
            status = "ok"
        grade_en, grade_ar = overall_grade(cumulative)
        level = level_from_hours(cum_credits)
        return {
            "terms": out, "points": cum_points, "credits": cum_credits,
            "cumulative_gpa": cumulative,
            "below_pass": cumulative is not None and cumulative < PASS_GPA,
            "warning_count": total_warnings, "consecutive_warnings": run, "status": status,
            "overall_grade": grade_en, "overall_grade_ar": grade_ar,
            "level": level[0], "level_name": level[1], "level_name_ar": level[2],
        }
    finally:
        conn.close()
