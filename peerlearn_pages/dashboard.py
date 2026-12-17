"""Main dashboard: welcome, stats, search, subjects, recent explanations."""
import html

import streamlit as st

from services import explanation_service, subject_service
from ui.ai_icon import ai_icon
from ui.i18n import get_lang, t
from utils.helpers import current_user, stars_display


def render():
    user = current_user()
    first = user['full_name'].split()[0]
    if get_lang() == "ar":
        welcome = f"أهلاً بعودتك يا {first}"
        intro = (f'أنت هنا بدور <b class="pl-accent">{user["role"]}</b>. '
                 "استكشف المواد واقرأ الشروحات وشارك اللي تعرفه.")
    else:
        welcome = f"Welcome back, {first}"
        intro = (f'You\'re learning as a <b class="pl-accent">{user["role"]}</b>. '
                 "Explore subjects, read explanations, and share what you know.")
    st.markdown(
        f"""
        <div class="pl-hero">
          <h1>{welcome}</h1>
          <p>{intro}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- Learning statistics -------------------------------------------
    db = None  # services accept None to use the default database
    n_subjects = subject_service.count_subjects(db)
    n_explanations = explanation_service.count_explanations(db)
    total_views = explanation_service.total_views(db)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Subjects", n_subjects)
    with col2:
        st.metric("Explanations", n_explanations)
    with col3:
        st.metric("Total views", total_views)

    # ---- AI assistant + streak shortcuts --------------------------------
    from services import study_service
    me = study_service.streak_info(None, user["id"])
    streak_title = f'{me["current"]} {t("day streak")}'
    streak_sub = f'{t("Productivity today")}: {me["today_pct"]}% ({me["today_xp"]}/{me["goal"]} XP)'
    ai_col, streak_col = st.columns(2)
    ai_col.markdown(
        f'<div class="pl-cta pl-pop" style="margin:0 0 .5rem">{ai_icon(54, uid="cta")}<div><b>{html.escape(t("AI learning assistant"))}</b>'
        f'<span>{html.escape(t("Summaries, flashcards, quizzes and a tutor for any explanation."))}</span></div></div>',
        unsafe_allow_html=True)
    ai_col.button(t("Open assistant"), type="primary", use_container_width=True, key="dash_open_ai",
                  on_click=lambda: st.session_state.__setitem__("nav_page", "AI Assistant"))
    streak_col.markdown(
        f'<div class="pl-cta pl-pop" style="margin:0 0 .5rem"><span style="font-size:2.1rem">🔥</span><div>'
        f'<b>{html.escape(streak_title)}</b><span>{html.escape(streak_sub)}</span></div></div>',
        unsafe_allow_html=True)
    streak_col.button(t("Open progress"), use_container_width=True, key="dash_open_progress",
                      on_click=lambda: st.session_state.__setitem__("nav_page", "Progress"))

    st.divider()

    # ---- Search bar -----------------------------------------------------
    query = st.text_input(
        "Search explanations",
        placeholder="Search by title or keyword...",
        label_visibility="collapsed",
    )

    # ---- Recently published --------------------------------------------
    st.subheader("Recently published")
    recent = explanation_service.list_explanations(db, search=query, limit=6)
    if not recent:
        st.info("No explanations have been published yet. Be the first to share one!")
    else:
        cols = st.columns(3)
        for i, exp in enumerate(recent):
            with cols[i % 3]:
                with st.container(border=True):
                    st.caption(exp.subject_name)
                    st.markdown(f"**{exp.title}**")
                    if exp.description:
                        st.caption(exp.description[:100] + ("..." if len(exp.description) > 100 else ""))
                    st.caption(
                        f"by {exp.author_name}   |   {stars_display(exp.avg_rating, exp.rating_count)}   |   {exp.views} views"
                    )

    # ---- Subjects --------------------------------------------------------
    st.divider()
    st.subheader("Available subjects")
    subjects_list = subject_service.list_subjects(db)
    if not subjects_list:
        st.info("No subjects available yet.")
        return
    # Show the student's own program first (set in My Profile), else a sample.
    import curriculum
    from services import profile_service
    prefs = profile_service.get_preferences(db, user["id"]) or {}
    programs = curriculum.programs_for(db)
    if prefs.get("level") or prefs.get("track"):
        mine = [s for s in subjects_list if any(
            (not prefs.get("level") or lv == prefs["level"]) and (not prefs.get("track") or tr == prefs["track"])
            for lv, tr in programs.get(s.id, []))]
        subjects_list = mine or subjects_list
    shown = subjects_list[:9]
    cat_cols = st.columns(3)
    idx = 1 if get_lang() == "ar" else 0
    for i, subject in enumerate(shown):
        with cat_cols[i % 3]:
            with st.container(border=True):
                st.markdown(f"**{subject.name}**")
                if subject.description:
                    st.caption(subject.description)
                pairs = sorted(programs.get(subject.id, []))[:1]
                label = (f"{curriculum.LEVELS[pairs[0][0]][idx]} · {curriculum.TRACKS[pairs[0][1]][idx]}"
                         if pairs else subject.category)
                st.markdown(f'<span class="pl-badge pl-badge-red">{label}</span>', unsafe_allow_html=True)
    if len(subjects_list) > len(shown):
        st.caption(f"+ {len(subjects_list) - len(shown)} — " + ("افتح صفحة المواد لعرض الكل" if idx else "open Subjects to see all"))
