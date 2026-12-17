"""Tests for Phase 3 (comments) and study groups."""
import pytest

from services import discussion_service, group_service, subject_service


def uid(tmp_db, username, role="student"):
    """Create a real user and return its id (FK-valid)."""
    from services import auth_service

    user, _ = auth_service.register_user(
        tmp_db, username, f"{username}@t.edu", "passw0rd", username.title(), role
    )
    return user.id


def make_explanation(tmp_db, author_id, title="Post"):
    subject, _ = subject_service.create_subject(
        tmp_db, f"Subj-{title}", "d", "G", "admin"
    )
    from services import explanation_service

    exp, _ = explanation_service.create_explanation(
        tmp_db, subject.id, author_id, title, "d", "content", "explainer"
    )
    return exp.id


def actor_of(user_id, role="student"):
    return {"id": user_id, "role": role}


@pytest.fixture
def comment_world(tmp_db):
    author_id = uid(tmp_db, "blog_author", "explainer")
    commenter_id = uid(tmp_db, "commenter")
    other_id = uid(tmp_db, "bystander")
    exp_id = make_explanation(tmp_db, author_id, "Commented Post")
    return {"db": tmp_db, "author": author_id, "commenter": commenter_id,
            "other": other_id, "exp": exp_id}


# ---- Comments -------------------------------------------------------------
def test_add_comment(comment_world):
    w = comment_world
    cid, err = discussion_service.add_comment(w["db"], w["exp"], w["commenter"], "Great post!")
    assert err is None and cid is not None


def test_empty_comment_rejected(comment_world):
    w = comment_world
    cid, err = discussion_service.add_comment(w["db"], w["exp"], w["commenter"], "   ")
    assert cid is None and err


def test_replies_threaded(comment_world):
    w = comment_world
    parent, _ = discussion_service.add_comment(w["db"], w["exp"], w["commenter"], "Question here")
    discussion_service.add_comment(w["db"], w["exp"], w["author"], "Answer here", parent_id=parent)
    tree = discussion_service.list_comments(w["db"], w["exp"])
    assert len(tree) == 1  # only root at top level
    assert tree[0]["replies"][0]["body"] == "Answer here"


def test_reply_to_missing_parent_rejected(comment_world):
    w = comment_world
    cid, err = discussion_service.add_comment(
        w["db"], w["exp"], w["commenter"], "orphan", parent_id=999
    )
    assert cid is None and err


def test_delete_comment_permissions(comment_world):
    w = comment_world
    cid, _ = discussion_service.add_comment(w["db"], w["exp"], w["commenter"], "mine")
    # A random user cannot delete it.
    ok, err = discussion_service.delete_comment(w["db"], cid, actor_of(w["other"]))
    assert not ok and err
    # The comment's own author can.
    ok, err = discussion_service.delete_comment(w["db"], cid, actor_of(w["commenter"]))
    assert ok and err is None


def test_explanation_author_can_delete_comments(comment_world):
    w = comment_world
    cid, _ = discussion_service.add_comment(w["db"], w["exp"], w["commenter"], "on your post")
    ok, err = discussion_service.delete_comment(w["db"], cid, actor_of(w["author"]))
    assert ok


# ---- Study groups -----------------------------------------------------------
def test_create_group(tmp_db):
    owner = uid(tmp_db, "group_owner")
    group, err = group_service.create_group(tmp_db, "Algo Squad", "desc", None, owner)
    assert err is None and group["name"] == "Algo Squad"
    assert group["member_count"] == 1  # owner auto-joined


def test_duplicate_group_name(tmp_db):
    o1, o2 = uid(tmp_db, "owner1"), uid(tmp_db, "owner2")
    group_service.create_group(tmp_db, "Dup", "d", None, o1)
    group, err = group_service.create_group(tmp_db, "dup", "d", None, o2)
    assert group is None and "already exists" in err


def test_join_leave_group(tmp_db):
    owner, member = uid(tmp_db, "g_owner"), uid(tmp_db, "g_member")
    group, _ = group_service.create_group(tmp_db, "Joinable", "d", None, owner)
    err = group_service.join_group(tmp_db, group["id"], member)
    assert err is None
    assert group_service.is_member(tmp_db, group["id"], member)
    err = group_service.leave_group(tmp_db, group["id"], member)
    assert err is None
    assert not group_service.is_member(tmp_db, group["id"], member)


def test_owner_cannot_leave_own_group(tmp_db):
    owner = uid(tmp_db, "stuck_owner")
    group, _ = group_service.create_group(tmp_db, "Ownerbound", "d", None, owner)
    err = group_service.leave_group(tmp_db, group["id"], owner)
    assert err and "owner" in err.lower()


def test_owner_permissions(tmp_db):
    owner, member = uid(tmp_db, "real_owner"), uid(tmp_db, "plain_member")
    group, _ = group_service.create_group(tmp_db, "Owned", "d", None, owner)
    group_service.join_group(tmp_db, group["id"], member)
    assert group_service.is_owner(tmp_db, group["id"], owner)
    assert not group_service.is_owner(tmp_db, group["id"], member)
    err = group_service.delete_group(tmp_db, group["id"], actor_of(member))
    assert err and "owner" in err.lower()
    err = group_service.delete_group(tmp_db, group["id"], actor_of(owner))
    assert err is None


def test_non_member_cannot_post(tmp_db):
    owner, outsider = uid(tmp_db, "closed_owner"), uid(tmp_db, "outsider")
    group, _ = group_service.create_group(tmp_db, "Closed", "d", None, owner)
    err = group_service.post_message(tmp_db, group["id"], actor_of(outsider), "hi")
    assert err and "join" in err.lower()


def test_member_can_post_and_resources(tmp_db):
    owner, member = uid(tmp_db, "open_owner"), uid(tmp_db, "open_member")
    group, _ = group_service.create_group(tmp_db, "Open Group", "d", None, owner)
    group_service.join_group(tmp_db, group["id"], member)
    a = actor_of(member)
    assert group_service.post_message(tmp_db, group["id"], a, "hello group") is None
    assert group_service.add_resource(
        tmp_db, group["id"], a, "Textbook", "https://example.com"
    ) is None
    assert len(group_service.list_messages(tmp_db, group["id"])) == 1
    assert len(group_service.list_resources(tmp_db, group["id"])) == 1


def test_announcements_owner_only_and_notify(tmp_db):
    owner, member = uid(tmp_db, "ann_owner"), uid(tmp_db, "ann_member")
    group, _ = group_service.create_group(tmp_db, "Announce", "d", None, owner)
    group_service.join_group(tmp_db, group["id"], member)
    err = group_service.post_announcement(tmp_db, group["id"], actor_of(member), "hi")
    assert err
    err = group_service.post_announcement(tmp_db, group["id"], actor_of(owner), "meeting tomorrow")
    assert err is None
    from services import notification_service

    assert notification_service.unread_count(tmp_db, member) >= 1


def test_sessions_membership_required(tmp_db):
    owner, outsider = uid(tmp_db, "sched_owner"), uid(tmp_db, "sched_out")
    group, _ = group_service.create_group(tmp_db, "Sched", "d", None, owner)
    err = group_service.schedule_session(
        tmp_db, group["id"], actor_of(outsider), "Review", "2026-02-01 18:00"
    )
    assert err and "join" in err.lower()
    err = group_service.schedule_session(
        tmp_db, group["id"], actor_of(owner), "Review", "2026-02-01 18:00"
    )
    assert err is None
    assert len(group_service.list_sessions(tmp_db, group["id"])) == 1


def test_remove_member_rules(tmp_db):
    owner, member, other = uid(tmp_db, "rm_owner"), uid(tmp_db, "rm_member"), uid(tmp_db, "rm_other")
    group, _ = group_service.create_group(tmp_db, "Removal", "d", None, owner)
    group_service.join_group(tmp_db, group["id"], member)
    # Non-owner cannot remove.
    err = group_service.remove_member(tmp_db, group["id"], actor_of(other), member)
    assert err
    # Owner can remove the member.
    err = group_service.remove_member(tmp_db, group["id"], actor_of(owner), member)
    assert err is None
    # But the owner can never be removed.
    err = group_service.remove_member(tmp_db, group["id"], {"id": other, "role": "admin"}, owner)
    assert err and "owner cannot be removed" in err.lower()


def test_delete_message_permissions(tmp_db):
    owner, a, b = uid(tmp_db, "dm_owner"), uid(tmp_db, "dm_a"), uid(tmp_db, "dm_b")
    group, _ = group_service.create_group(tmp_db, "Chatty", "d", None, owner)
    gid = group["id"]
    group_service.join_group(tmp_db, gid, a)
    group_service.join_group(tmp_db, gid, b)
    group_service.post_message(tmp_db, gid, actor_of(a), "from a")
    group_service.post_message(tmp_db, gid, actor_of(a), "second from a", files=[("n.txt", b"hello")])
    first, second = [m["id"] for m in group_service.list_messages_chronological(tmp_db, gid)]
    # another member cannot delete it
    assert group_service.delete_message(tmp_db, gid, actor_of(b), first)
    # the author can
    assert group_service.delete_message(tmp_db, gid, actor_of(a), first) is None
    # the group owner can delete someone else's message (and its attachment)
    assert group_service.delete_message(tmp_db, gid, actor_of(owner), second) is None
    assert group_service.list_messages(tmp_db, gid) == []
    assert group_service.delete_message(tmp_db, gid, actor_of(a), first) == "Message not found."
