"""Recommendations page (Phase 4): personalized + trending content."""
import streamlit as st

from services import recommendation_service
from utils.helpers import current_user, stars_display


def render():
    user = current_user()
    db = None

    st.markdown("## Recommended for you")
    st.caption("Based on the subjects you complete, ratings, and popularity.")

    recs = recommendation_service.recommendations_for_user(db, user["id"], limit=6)
    if recs:
        cols = st.columns(3)
        for i, rec in enumerate(recs):
            with cols[i % 3]:
                with st.container(border=True):
                    st.caption(rec["subject_name"])
                    st.markdown(f"**{rec['title']}**")
                    if rec["description"]:
                        st.caption(rec["description"][:90])
                    st.caption(
                        f"by {rec['author_name']}   |   "
                        f"{stars_display(rec['avg_rating'], rec['rating_count'])}"
                    )
                    if st.button("Open", key=f"rec_open_{rec['id']}"):
                        st.session_state["open_explanation"] = rec["id"]
                        st.switch_page("pages/explanations.py") if False else None
                        st.session_state["nav_page"] = "Explanations"
                        st.rerun()
    else:
        st.info(
            "No personalized recommendations yet. Complete or rate a few "
            "explanations and recommendations will appear here."
        )

    st.divider()
    st.subheader("Trending now")
    trending = recommendation_service.trending(db, limit=5)
    if trending:
        for t in trending:
            with st.container(border=True):
                col1, col2 = st.columns([4, 1])
                with col1:
                    st.markdown(f"**{t['title']}**")
                    st.caption(f"{t['subject_name']}   |   by {t['author_name']}")
                with col2:
                    st.caption(f"{t['views']} views")
    else:
        st.info("Nothing trending yet.")
