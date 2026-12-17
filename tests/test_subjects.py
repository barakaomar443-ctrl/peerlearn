"""Tests for subject management and admin permissions."""
from services import subject_service


def test_admin_can_create_subject(tmp_db):
    subject, error = subject_service.create_subject(
        tmp_db, "Networking", "How the internet works", "Systems", "admin"
    )
    assert error is None
    assert subject.name == "Networking"


def test_non_admin_cannot_create_subject(tmp_db):
    for role in ("student", "explainer", "advisor"):
        subject, error = subject_service.create_subject(
            tmp_db, f"Subject-{role}", "desc", "General", role
        )
        assert subject is None
        assert "only administrators" in error.lower()


def test_admin_can_edit_subject(tmp_db):
    subject_service.create_subject(tmp_db, "Old Name", "d", "General", "admin")
    subject, error = subject_service.update_subject(
        tmp_db, 1, "New Name", "new description", "Core CS", "admin"
    )
    assert error is None
    assert subject.name == "New Name"
    assert subject.description == "new description"


def test_non_admin_cannot_edit_subject(tmp_db):
    subject_service.create_subject(tmp_db, "Immutable", "d", "General", "admin")
    subject, error = subject_service.update_subject(
        tmp_db, 1, "Hacked", "d", "General", "student"
    )
    assert subject is None
    assert "only administrators" in error.lower()


def test_admin_can_delete_subject(tmp_db):
    subject_service.create_subject(tmp_db, "Doomed", "d", "General", "admin")
    ok, error = subject_service.delete_subject(tmp_db, 1, "admin")
    assert ok is True
    assert subject_service.get_subject(tmp_db, 1) is None


def test_non_admin_cannot_delete_subject(tmp_db):
    subject_service.create_subject(tmp_db, "Survivor", "d", "General", "admin")
    ok, error = subject_service.delete_subject(tmp_db, 1, "explainer")
    assert ok is False
    assert subject_service.get_subject(tmp_db, 1) is not None


def test_duplicate_subject_name_rejected(tmp_db):
    subject_service.create_subject(tmp_db, "Algorithms", "d", "Core CS", "admin")
    subject, error = subject_service.create_subject(
        tmp_db, "algorithms", "d", "Core CS", "admin"
    )
    assert subject is None
    assert "already exists" in error


def test_list_subjects_sorted(seeded_db):
    subjects = subject_service.list_subjects(seeded_db)
    names = [s.name for s in subjects]
    assert names == sorted(names)
    assert len(subjects) == 6


def test_list_categories(seeded_db):
    categories = subject_service.list_categories(seeded_db)
    assert "Core CS" in categories
    assert "Systems" in categories
