"""Subject catalog. Admins get create/edit/delete tools inline."""
import streamlit as st

import curriculum
from ui.i18n import get_lang, t

from services import subject_service
from utils.helpers import current_user, has_role


def render():
    st.markdown("## Subjects")
    st.caption("Browse the learning catalog.")
    db = None

    # ---- Admin tools -----------------------------------------------------
    if has_role("admin"):
        with st.expander("Manage subjects (admin)", expanded=False):
            tab_create, tab_edit, tab_delete = st.tabs(["Create", "Edit", "Delete"])

            with tab_create:
                with st.form("create_subject_form"):
                    name = st.text_input("Subject name")
                    category = st.text_input("Category", placeholder="e.g. Core CS")
                    description = st.text_area("Description")
                    if st.form_submit_button("Create subject", type="primary"):
                        subject, error = subject_service.create_subject(
                            db, name, description, category, "admin"
                        )
                        if error:
                            st.error(error)
                        else:
                            st.success(f"Created subject '{subject.name}'.")
                            st.rerun()

            with tab_edit:
                subjects_list = subject_service.list_subjects(db)
                if not subjects_list:
                    st.caption("Nothing to edit yet.")
                else:
                    with st.form("edit_subject_form"):
                        options = {s.name: s.id for s in subjects_list}
                        chosen = st.selectbox("Subject", list(options.keys()))
                        current = next(s for s in subjects_list if s.name == chosen)
                        new_name = st.text_input("Name", value=current.name)
                        new_category = st.text_input("Category", value=current.category)
                        new_description = st.text_area("Description",
                                                       value=current.description)
                        if st.form_submit_button("Save changes", type="primary"):
                            subject, error = subject_service.update_subject(
                                db, options[chosen], new_name,
                                new_description, new_category, "admin",
                            )
                            if error:
                                st.error(error)
                            else:
                                st.success(f"Updated subject '{subject.name}'.")
                                st.rerun()

            with tab_delete:
                subjects_list = subject_service.list_subjects(db)
                if not subjects_list:
                    st.caption("Nothing to delete yet.")
                else:
                    options = {s.name: s.id for s in subjects_list}
                    chosen = st.selectbox("Subject to delete", list(options.keys()),
                                          key="delete_subject_select")
                    st.warning("Deleting a subject also deletes its explanations and ratings.")
                    if st.button("Delete subject", type="primary"):
                        ok, error = subject_service.delete_subject(db, options[chosen], "admin")
                        if error:
                            st.error(error)
                        else:
                            st.success(f"Deleted subject '{chosen}'.")
                            st.rerun()

    # ---- Browsing ----------------------------------------------------------
    st.divider()
    ar = get_lang() == "ar"
    idx = 1 if ar else 0
    prefs = {}
    if current_user():
        from services import profile_service
        prefs = profile_service.get_preferences(None, current_user()["id"]) or {}

    level_keys = list(curriculum.LEVELS)
    track_keys = list(curriculum.TRACKS)
    c1, c2, c3 = st.columns([1, 1.4, 1.6])
    level = c1.selectbox(
        t("Level"), ["all"] + level_keys, key="subj_level",
        index=(level_keys.index(prefs["level"]) + 1) if prefs.get("level") in level_keys else 0,
        format_func=lambda k: t("All levels") if k == "all" else curriculum.LEVELS[k][idx],
    )
    track = c2.selectbox(
        t("Track"), ["all"] + track_keys, key="subj_track",
        index=(track_keys.index(prefs["track"]) + 1) if prefs.get("track") in track_keys else 0,
        format_func=lambda k: t("All tracks") if k == "all" else curriculum.TRACKS[k][idx],
    )
    query = c3.text_input(t("Search subjects"), key="subj_query")

    programs = curriculum.programs_for(db)
    subjects_list = subject_service.list_subjects(db)

    def matches(subject):
        pairs = programs.get(subject.id, [])
        if not pairs:  # admin-created subjects stay visible everywhere
            return True
        return any((level in ("all", lv)) and (track in ("all", tr)) for lv, tr in pairs)

    subjects_list = [
        s for s in subjects_list
        if matches(s) and query.strip().lower() in s.name.lower()
    ]
    st.caption(f"{len(subjects_list)} {t('subjects')}")
    if not subjects_list:
        st.info(t("No subjects match."))
        return

    cols = st.columns(3)
    for i, subject in enumerate(subjects_list):
        with cols[i % 3]:
            with st.container(border=True):
                st.markdown(f"### {subject.name}")
                if subject.description:
                    st.caption(subject.description)
                badges = []
                for lv, tr in sorted(programs.get(subject.id, [])):
                    if level != "all" and lv != level:
                        continue
                    if track != "all" and tr != track:
                        continue
                    badges.append(
                        f'<span class="pl-badge pl-badge-red">{curriculum.LEVELS[lv][idx]}</span>'
                        f'<span class="pl-badge pl-badge-dark">{curriculum.TRACKS[tr][idx]}</span>'
                    )
                if not badges:
                    badges.append(f'<span class="pl-badge pl-badge-dark">{html_escape(subject.category)}</span>')
                st.markdown("".join(badges), unsafe_allow_html=True)


def html_escape(text):
    import html
    return html.escape(str(text))
