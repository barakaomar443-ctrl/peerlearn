"""Explanation browsing, reading, publishing, editing, and rating."""
import streamlit as st

from services import (discussion_service, engagement_service,
                      explanation_service, interaction_service,
                      rating_service, subject_service)
from utils.helpers import current_user, has_role, mark_viewed, stars_display


def render():
    user = current_user()
    db = None

    # ---- Publish (explainers / advisors / admins) -----------------------
    if has_role("explainer", "advisor", "admin"):
        with st.expander("Publish a new explanation", expanded=False):
            _publish_form(db, user)

    st.divider()

    # ---- Search and filters ---------------------------------------------
    st.subheader("Browse explanations")
    col_search, col_subject, col_category = st.columns([2, 1, 1])
    with col_search:
        search = st.text_input("Search", placeholder="Search by title or keyword...",
                               label_visibility="collapsed")
    with col_subject:
        subjects_list = subject_service.list_subjects(db)
        subject_names = ["All subjects"] + [s.name for s in subjects_list]
        chosen_subject = st.selectbox("Subject", subject_names, label_visibility="collapsed")
    with col_category:
        categories = subject_service.list_categories(db)
        category = st.selectbox("Category", ["All categories"] + categories,
                                label_visibility="collapsed")

    subject_id = None
    if chosen_subject != "All subjects":
        subject_id = next(s.id for s in subjects_list if s.name == chosen_subject)
    category = None if category == "All categories" else category

    results = explanation_service.list_explanations(
        db, search=search, subject_id=subject_id, category=category
    )

    st.caption(f"{len(results)} explanation(s) found")

    if not results:
        st.info(
            "No explanations match your search. Try different keywords, "
            "or clear the filters."
        )
        return

    # ---- Explanation cards -----------------------------------------------
    for exp in results:
        with st.container(border=True):
            top = st.columns([4, 1])
            with top[0]:
                st.markdown(f"### {exp.title}")
                st.caption(f"{exp.subject_name}   |   by {exp.author_name}")
            with top[1]:
                st.markdown(
                    f'<div class="pl-accent" style="text-align:right;font-weight:600;">'
                    f'{stars_display(exp.avg_rating, exp.rating_count)}</div>'
                    f'<div class="pl-muted-text" style="text-align:right;">{exp.views} views</div>',
                    unsafe_allow_html=True,
                )
            if exp.description:
                st.write(exp.description)

            actions = st.columns([1, 1, 6])
            with actions[0]:
                if st.button("Read", key=f"read_{exp.id}"):
                    st.session_state["open_explanation"] = exp.id
                    st.rerun()

    # ---- Detail view -------------------------------------------------------
    open_id = st.session_state.get("open_explanation")
    if open_id:
        _detail_view(db, open_id, user)


def _publish_form(db, user):
    subjects_list = subject_service.list_subjects(db)
    if not subjects_list:
        st.warning("No subjects exist yet. An admin must create one first.")
        return
    with st.form("publish_form"):
        subject = st.selectbox("Subject", [s.name for s in subjects_list])
        title = st.text_input("Title")
        description = st.text_area("Short description", placeholder="One or two sentences...")
        content = st.text_area(
            "Content (Markdown)",
            height=300,
            help="Use Markdown. Wrap code in triple backticks.",
        )
        if st.form_submit_button("Publish", type="primary"):
            subject_id = next(s.id for s in subjects_list if s.name == subject)
            exp, error = explanation_service.create_explanation(
                db, subject_id, user["id"], title, description, content, user["role"]
            )
            if error:
                st.error(error)
            else:
                st.success("Explanation published!")
                st.rerun()


def _detail_view(db, explanation_id, user):
    exp = explanation_service.get_explanation(db, explanation_id)
    if exp is None:
        st.error("This explanation is no longer available.")
        st.session_state.pop("open_explanation", None)
        return

    # Count a view once per session; reruns of this page do not recount.
    first_view = mark_viewed(exp.id)
    explanation_service.increment_views_once(db, exp.id, already_viewed=not first_view)
    if first_view:
        engagement_service.record_view(db, user["id"], exp.id)
        engagement_service.log_activity(db, user["id"], "view", exp.title)
    exp = explanation_service.get_explanation(db, exp.id)  # refresh count

    with st.container(border=True):
        st.markdown(f"## {exp.title}")
        st.caption(f"{exp.subject_name}   |   by {exp.author_name}   |   {exp.views} views")
        st.markdown(f"**{stars_display(exp.avg_rating, exp.rating_count)}**")
        st.divider()

        if exp.description:
            st.markdown(f"*{exp.description}*")

        _render_content(exp)

        st.divider()
        _engagement_bar(db, exp, user)
        _rating_block(db, exp, user)
        _comments_section(db, exp, user)
        _related_block(db, exp)
        _author_actions(db, exp, user)

        if st.button("Close"):
            st.session_state.pop("open_explanation", None)
            st.rerun()


def _render_content(exp):
    st.markdown(exp.content, unsafe_allow_html=False)


def _rating_block(db, exp, user):
    """Students rate 1-5 stars; authors see a note instead."""
    my_score = rating_service.get_user_rating(db, exp.id, user["id"])
    if exp.author_id == user["id"]:
        st.info("This is your explanation — ratings from your peers appear here.")
        return

    st.subheader("Your rating")
    if my_score:
        st.caption(f"You rated this {my_score}/5. You can update it below.")

    cols = st.columns(5)
    for score in range(1, 6):
        with cols[score - 1]:
            label = f"\u2605 {score}"
            if st.button(label, key=f"rate_{exp.id}_{score}", use_container_width=True):
                _, error = rating_service.rate_explanation(
                    db, exp.id, user["id"], score, user["role"]
                )
                if error:
                    st.error(error)
                else:
                    st.success(f"Rated {score}/5. Thank you!")
                    st.rerun()


def _engagement_bar(db, exp, user):
    """Reactions, save/unsave, complete toggle, and report controls."""
    reactions = engagement_service.get_reactions(db, exp.id)
    mine = engagement_service.get_user_reactions(db, exp.id, user["id"])
    saved = interaction_service.is_bookmarked(db, user["id"], exp.id)
    done = interaction_service.is_completed(db, user["id"], exp.id)

    cols = st.columns(6)
    with cols[0]:
        label = f"\U0001F44D Like ({reactions['like']})"
        if st.button(label, key=f"like_{exp.id}"):
            engagement_service.toggle_reaction(db, exp.id, user["id"], "like")
            if "like" not in mine:
                engagement_service.log_activity(db, user["id"], "rate", "liked")
            st.rerun()
    with cols[1]:
        label = f"\U0001F6D1 Helpful ({reactions['helpful']})"
        if st.button(label, key=f"helpful_{exp.id}"):
            engagement_service.toggle_reaction(db, exp.id, user["id"], "helpful")
            st.rerun()
    with cols[2]:
        save_label = "Unsave" if saved else "Save"
        if st.button(save_label, key=f"save_{exp.id}"):
            active, _ = interaction_service.toggle_bookmark(
                db, user["id"], exp.id
            )
            if active:
                engagement_service.log_activity(db, user["id"], "bookmark", exp.title)
            st.rerun()
    with cols[3]:
        done_label = "Completed" if done else "Mark done"
        if st.button(done_label, key=f"done_{exp.id}"):
            active, _ = interaction_service.toggle_completion(
                db, user["id"], exp.id
            )
            if active:
                engagement_service.log_activity(db, user["id"], "complete", exp.title)
                engagement_service.check_and_award(db, user["id"])
            st.rerun()
    with cols[4]:
        if st.button("Report", key=f"report_{exp.id}"):
            st.session_state[f"reporting_{exp.id}"] = True
            st.rerun()

    if st.session_state.get(f"reporting_{exp.id}"):
        with st.form(f"report_form_{exp.id}"):
            reason = st.selectbox(
                "Why are you reporting this?",
                ["spam", "offensive", "inaccurate", "other"],
            )
            details = st.text_area("Details (optional)")
            if st.form_submit_button("Submit report"):
                _, error = engagement_service.report_explanation(
                    db, exp.id, user["id"], reason, details
                )
                if error:
                    st.error(error)
                else:
                    st.session_state.pop(f"reporting_{exp.id}", None)
                    st.success("Report submitted. Our moderators will review it.")


def _comments_section(db, exp, user):
    """Threaded discussion under the explanation."""
    comments = discussion_service.list_comments(db, exp.id)
    n = discussion_service.count_comments(db, exp.id)
    st.subheader(f"Discussion ({n})")

    with st.form(f"comment_form_{exp.id}"):
        body = st.text_area("Add a comment", label_visibility="collapsed",
                            placeholder="Ask a question or share a tip...")
        if st.form_submit_button("Comment"):
            _, error = discussion_service.add_comment(
                db, exp.id, user["id"], body
            )
            if error:
                st.error(error)
            else:
                engagement_service.log_activity(db, user["id"], "comment", "")
                engagement_service.check_and_award(db, user["id"])
                st.rerun()

    if not comments:
        st.caption("No comments yet. Start the discussion!")
        return

    def render_comment(node, depth=0):
        with st.container(border=True):
            st.markdown(f"**{node['author_name']}** ({node['author_role']})")
            st.write(node["body"])
            st.caption(node["created_at"])
            cols = st.columns([1, 6])
            with cols[0]:
                if st.button("Reply", key=f"reply_{node['id']}"):
                    st.session_state[f"replying_{node['id']}"] = True
                    st.rerun()
            with cols[1]:
                if (node["author_username"] == user["username"]
                        or user["role"] == "admin" or exp.author_id == user["id"]):
                    if st.button("Delete", key=f"cdel_{node['id']}"):
                        ok, error = discussion_service.delete_comment(
                            db, node["id"], user
                        )
                        if error:
                            st.error(error)
                        else:
                            st.rerun()
            if st.session_state.get(f"replying_{node['id']}"):
                with st.form(f"reply_form_{node['id']}"):
                    reply = st.text_input("Your reply")
                    if st.form_submit_button("Send reply"):
                        _, error = discussion_service.add_comment(
                            db, exp.id, user["id"], reply, parent_id=node["id"]
                        )
                        if error:
                            st.error(error)
                        else:
                            st.session_state.pop(f"replying_{node['id']}", None)
                            st.rerun()
        for reply in node["replies"]:
            with st.container():
                st.markdown("   " * depth + "\u21b3 *reply:*")
                render_comment(reply, depth + 1)

    for c in comments:
        render_comment(c)


def _related_block(db, exp):
    related = interaction_service.list_related(db, exp.id, limit=3)
    if related:
        st.subheader("Related explanations")
        for r in related:
            with st.container(border=True):
                st.markdown(f"**{r['title']}**")
                st.caption(
                    f"{r['subject_name']}   |   by {r['author_name']}   |   "
                    f"{stars_display(r['avg_rating'], r['rating_count'])}"
                )
                if st.button("Open", key=f"rel_{r['id']}"):
                    st.session_state["open_explanation"] = r["id"]
                    st.rerun()


def _author_actions(db, exp, user):
    """Edit / delete controls shown only to the author or an admin."""
    if user["id"] != exp.author_id and user["role"] != "admin":
        return

    st.subheader("Manage")
    edit_col, del_col = st.columns(2)
    with edit_col:
        with st.expander("Edit explanation"):
            subjects_list = subject_service.list_subjects(db)
            with st.form(f"edit_form_{exp.id}"):
                new_title = st.text_input("Title", value=exp.title)
                new_description = st.text_area("Short description", value=exp.description)
                new_content = st.text_area("Content (Markdown)", value=exp.content, height=300)
                if st.form_submit_button("Save changes", type="primary"):
                    _, error = explanation_service.update_explanation(
                        db, exp.id, new_title, new_description, new_content, user
                    )
                    if error:
                        st.error(error)
                    else:
                        st.success("Changes saved.")
                        st.rerun()
    with del_col:
        st.warning("Deleting cannot be undone.")
        if st.button("Delete explanation", key=f"del_{exp.id}"):
            ok, error = explanation_service.delete_explanation(db, exp.id, user)
            if error:
                st.error(error)
            else:
                st.success("Explanation deleted.")
                st.session_state.pop("open_explanation", None)
                st.rerun()
