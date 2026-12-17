"""Tests for the faculty curriculum, GPA calculator, and group chat/Meet additions."""
import curriculum
from database import get_connection
from services import auth_service, gpa_service, group_service, notification_service, profile_service


def _user(tmp_db, name):
    user, err = auth_service.register_user(tmp_db, name, f"{name}@x.com", "password1", name.title(), "student")
    assert err is None
    return auth_service.user_to_session(user)


# ---- curriculum ----------------------------------------------------------
def test_curriculum_sync_is_idempotent_and_complete(tmp_db):
    curriculum.sync_curriculum(tmp_db)
    curriculum.sync_curriculum(tmp_db)
    conn = get_connection(tmp_db)
    names = {r[0] for r in conn.execute("SELECT name FROM subjects")}
    links = conn.execute("SELECT COUNT(*) FROM subject_programs").fetchone()[0]
    conn.close()
    assert {"Math 0", "Machine Learning", "Information Retrieval", "Mathematics-1"} <= names
    assert len(names) == len(curriculum.unique_subjects()) == 49
    assert links == sum(len(n) for _, _, n in curriculum.CURRICULUM)


def test_shared_subject_belongs_to_several_programs(tmp_db):
    curriculum.sync_curriculum(tmp_db)
    conn = get_connection(tmp_db)
    sid = conn.execute("SELECT id FROM subjects WHERE name='Software Engineering'").fetchone()[0]
    tracks = {r[0] for r in conn.execute("SELECT track FROM subject_programs WHERE subject_id=? AND level='L3'", (sid,))}
    conn.close()
    assert tracks == {"cs", "is", "it"}


def test_legacy_demo_subjects_merge_without_losing_explanations(seeded_db):
    curriculum.sync_curriculum(seeded_db)
    conn = get_connection(seeded_db)
    rows = conn.execute("SELECT e.title, s.name FROM explanations e JOIN subjects s ON s.id=e.subject_id").fetchall()
    old = conn.execute("SELECT COUNT(*) FROM subjects WHERE name IN ('Data Structures','Algorithms','Web Development')").fetchone()[0]
    conn.close()
    assert len(rows) == 4 and old == 0
    assert {r["name"] for r in rows} == {"Data Structures and Algorithms", "Algorithm Design and Analysis", "Databases"}


# ---- GPA -----------------------------------------------------------------
def test_gpa_math_and_scale_of_four(tmp_db):
    u = _user(tmp_db, "gpauser")
    summary, err = gpa_service.add_term(tmp_db, u["id"], "Fall", [
        {"name": "Math 1", "credits": 3, "grade": "A"},
        {"name": "Physics", "credits": 3, "grade": "B"},
    ])
    assert err is None
    assert summary["cumulative_gpa"] == 3.35          # (3.7 + 3.0) / 2 on the faculty scale
    assert not summary["below_pass"]


def test_warning_counts_semesters_below_two_except_the_first_and_notifies(tmp_db):
    u = _user(tmp_db, "weak")
    for i in range(4):
        summary, _ = gpa_service.add_term(tmp_db, u["id"], f"T{i}", [{"name": f"X{i}", "credits": 3, "grade": "D"}])
    assert summary["warning_count"] == 3                       # semester 1 (admission) is exempt
    assert [t["warning_number"] for t in summary["terms"]] == [0, 1, 2, 3]
    msgs = [n["message"] for n in notification_service.list_notifications(tmp_db, u["id"])]
    assert sum("Academic warning" in m for m in msgs) == 3


def test_required_next_gpa_and_unreachable_case():
    ok = gpa_service.required_next_gpa(points=60, credits=40, next_credits=18)
    assert ok["reachable"] and ok["needed"] == 3.11
    hard = gpa_service.required_next_gpa(points=20, credits=40, next_credits=18)
    assert not hard["reachable"] and hard["terms_at_max"] == 2


def test_gpa_validation_and_privacy(tmp_db):
    a, b = _user(tmp_db, "a_user"), _user(tmp_db, "b_user")
    assert gpa_service.add_term(tmp_db, a["id"], "", [{"name": "X", "credits": 3, "grade": "A"}])[1]
    assert gpa_service.add_term(tmp_db, a["id"], "T", [])[1]
    assert gpa_service.add_term(tmp_db, a["id"], "T", [{"name": "X", "credits": 3, "grade": "Z"}])[1]
    s, _ = gpa_service.add_term(tmp_db, a["id"], "T", [{"name": "X", "credits": 3, "grade": "A"}])
    tid = s["terms"][0]["id"]
    assert gpa_service.delete_term(tmp_db, b["id"], tid)  # other users cannot delete it
    assert gpa_service.delete_term(tmp_db, a["id"], tid) is None
    assert gpa_service.get_summary(tmp_db, b["id"])["terms"] == []


# ---- groups --------------------------------------------------------------
def test_members_can_add_others_and_meet_link_goes_to_chat(tmp_db):
    owner, friend, stranger = _user(tmp_db, "owner1"), _user(tmp_db, "friend1"), _user(tmp_db, "stranger1")
    group, _ = group_service.create_group(tmp_db, "Study", "", None, owner["id"])
    assert group_service.add_member_by_username(tmp_db, group["id"], owner, "@friend1") is None
    assert group_service.is_member(tmp_db, group["id"], friend["id"])
    assert group_service.add_member_by_username(tmp_db, group["id"], owner, "friend1")  # duplicate
    assert group_service.add_member_by_username(tmp_db, group["id"], owner, "nobody")
    assert group_service.add_member_by_username(tmp_db, group["id"], stranger, "owner1")  # non-member blocked
    assert any("added you" in n["message"] for n in notification_service.list_notifications(tmp_db, friend["id"]))

    assert group_service.post_meeting_link(tmp_db, group["id"], friend, "https://evil.example/x")
    assert group_service.post_meeting_link(tmp_db, group["id"], friend, "https://meet.google.com/abc-defg-hij") is None
    msgs = group_service.list_messages_chronological(tmp_db, group["id"])
    assert "meet.google.com/abc-defg-hij" in msgs[-1]["body"]


def test_ui_prefs_and_program_persist(tmp_db):
    u = _user(tmp_db, "prefs1")
    assert profile_service.set_ui_prefs(tmp_db, u["id"], dark_mode=True, language="ar") is None
    p = profile_service.get_preferences(tmp_db, u["id"])
    assert p["dark_mode"] == 1 and p["language"] == "ar"
    assert profile_service.set_ui_prefs(tmp_db, u["id"], language="fr")
    assert profile_service.set_study_program(tmp_db, u["id"], "L3", "cs") is None
    assert profile_service.set_study_program(tmp_db, u["id"], "L9", "cs")
