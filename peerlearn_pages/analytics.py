"""Analytics page (Phase 5): platform statistics with charts."""
import streamlit as st

import pandas as pd

from services import analytics_service
from utils.helpers import current_user


def render():
    user = current_user()
    db = None

    st.markdown("## Analytics")
    st.caption("Platform activity and learning statistics.")

    # ---- Personal stats -----------------------------------------------------
    st.subheader("Your activity")
    stats = analytics_service.user_stats(db, user["id"])
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Completed", stats["completed"])
    with col2:
        st.metric("Bookmarks", stats["bookmarks"])
    with col3:
        st.metric("Ratings given", stats["ratings_given"])
    with col4:
        st.metric("Comments", stats["comments_written"])

    if stats["explanations_authored"]:
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Explanations authored", stats["explanations_authored"])
        with col2:
            st.metric(
                "Views received",
                stats["views_on_authored"],
                help="Total views across all your explanations",
            )
        if stats["avg_rating_received"]:
            st.metric("Average rating received", stats["avg_rating_received"])

    st.divider()

    # ---- Platform stats -------------------------------------------------------
    st.subheader("Platform overview")
    platform = analytics_service.platform_stats(db)
    cols = st.columns(5)
    labels = [
        ("Users", platform["users"]),
        ("Explanations", platform["explanations"]),
        ("Ratings", platform["ratings"]),
        ("Comments", platform["comments"]),
        ("Total views", platform["views"]),
    ]
    for i, (label, value) in enumerate(labels):
        with cols[i]:
            st.metric(label, value)

    # ---- Charts -----------------------------------------------------------------
    left, right = st.columns(2)

    with left:
        st.subheader("Top subjects")
        top = analytics_service.top_subjects(db)
        if top:
            df = pd.DataFrame(top).rename(columns={
                "name": "Subject",
                "explanation_count": "Explanations",
                "total_views": "Views",
            })
            st.bar_chart(df.set_index("Subject")[["Explanations"]])
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("No data yet.")

    with right:
        st.subheader("Top authors")
        authors = analytics_service.top_authors(db)
        if authors:
            df = pd.DataFrame(authors).rename(columns={
                "full_name": "Author",
                "avg_rating": "Avg rating",
                "rating_count": "Ratings",
            })
            st.dataframe(df[["Author", "Avg rating", "Ratings"]],
                         use_container_width=True, hide_index=True)
        else:
            st.info("No rated explanations yet.")
