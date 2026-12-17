"""Bookmarks page (Phase 2): saved explanations and completion tracking."""
import streamlit as st

from services import interaction_service
from utils.helpers import current_user, stars_display


def render():
    user = current_user()
    db = None

    st.markdown("## My library")
    st.caption("Explanations you saved and completed.")

    completed_ids = interaction_service.list_completed_ids(db, user["id"])
    bookmarks = interaction_service.list_bookmarks(db, user["id"])

    col1, col2 = st.columns(2)
    with col1:
        st.metric("Saved", len(bookmarks))
    with col2:
        st.metric("Completed", len(completed_ids))

    st.subheader("Saved explanations")
    if not bookmarks:
        st.info(
            "No saved explanations yet. Open any explanation and press "
            "'Save' to add it to your library."
        )
        return

    for b in bookmarks:
        done = b["id"] in completed_ids
        with st.container(border=True):
            col_main, col_action = st.columns([4, 1])
            with col_main:
                st.markdown(f"**{b['title']}**  {':white_check_mark:' if done else ''}")
                st.caption(
                    f"{b['subject_name']}   |   by {b['author_name']}   |   "
                    f"{stars_display(b['avg_rating'], b['rating_count'])}"
                )
            with col_action:
                toggle = "Unsave" if st.button(
                    "Unsave", key=f"unsave_{b['id']}"
                ) else None
                if toggle:
                    interaction_service.toggle_bookmark(db, user["id"], b["id"])
                    st.rerun()
                label = "Mark not done" if done else "Mark done"
                if st.button(label, key=f"done_{b['id']}"):
                    interaction_service.toggle_completion(db, user["id"], b["id"])
                    st.rerun()
            if st.button("Read", key=f"read_{b['id']}"):
                st.session_state["open_explanation"] = b["id"]
                st.session_state["nav_page"] = "Explanations"
                st.rerun()
