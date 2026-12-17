"""Profile page: user customization, contribution history, and password settings."""
import streamlit as st

import curriculum
from ui.i18n import get_lang

from services import profile_service
from utils.helpers import current_user, stars_display

AVATAR_LABELS = {
    "graduate": "Graduate", "book": "Book", "lightbulb": "Lightbulb",
    "laptop": "Laptop", "atom": "Atom", "star": "Star",
}
AVATAR_EMOJI = profile_service.AVATAR_EMOJI


def render():
    user = current_user()
    target_id = st.session_state.get("view_profile_id", user["id"])
    profile = profile_service.get_profile(None, target_id)
    if profile is None:
        st.error("Profile not found.")
        return

    is_own = profile["id"] == user["id"]
    if not is_own and not profile["profile_public"]:
        st.info("This member has chosen to keep their profile private.")
        return

    st.markdown(f"## {AVATAR_EMOJI.get(profile['avatar'], '🎓')}  {profile['full_name']}")
    st.caption(f"@{profile['username']}  |  {profile['role'].capitalize()}  |  Joined {profile['created_at'][:10]}")
    if profile["bio"]:
        st.write(profile["bio"])
    details = [x for x in (profile["university"], profile["major"]) if x]
    if details:
        st.caption(" · ".join(details))
    if profile["interests"]:
        st.markdown(f"**Interests:** {profile['interests']}")
    if profile["skills"]:
        st.markdown(f"**Skills:** {profile['skills']}")

    st.subheader("Contributions")
    cols = st.columns(4)
    for col, label, value in zip(cols, ("Explanations", "Total views", "Comments", "Completed"),
                                (len(profile["explanations"]), profile["total_views"], profile["comments_posted"], profile["completions"])):
        col.metric(label, value)

    st.subheader("Published explanations")
    if profile["explanations"]:
        for exp in profile["explanations"]:
            with st.container(border=True):
                st.markdown(f"**{exp['title']}**")
                st.caption(f"{exp['subject_name']}  |  {exp['views']} views  |  {stars_display(exp['avg_rating'], exp['rating_count'])}")
    else:
        st.info("No explanations published yet.")

    if not is_own:
        return

    st.divider()
    st.subheader("Customize your profile")
    with st.form("customize_profile_form"):
        left, right = st.columns(2)
        with left:
            full_name = st.text_input("Display name", value=profile["full_name"], max_chars=100)
            avatar = st.selectbox("Profile icon", tuple(AVATAR_LABELS),
                                  format_func=lambda key: f"{AVATAR_EMOJI[key]}  {AVATAR_LABELS[key]}",
                                  index=tuple(AVATAR_LABELS).index(profile["avatar"])
                                  if profile["avatar"] in AVATAR_LABELS else 0)
            university = st.text_input("University", value=profile["university"], max_chars=120)
            major = st.text_input("Major / program", value=profile["major"], max_chars=120)
        with right:
            bio = st.text_area("About me", value=profile["bio"], max_chars=500, height=108)
            interests = st.text_input("Learning interests", value=profile["interests"], max_chars=300)
            skills = st.text_input("Skills", value=profile["skills"], max_chars=300)
            public = st.checkbox("Make my profile visible to other members", value=bool(profile["profile_public"]))
            dark = st.toggle(
                "Use dark mode",
                value=bool(profile["dark_mode"]),
                help="Save profile settings to apply this theme.",
            )
        if st.form_submit_button("Save profile settings", type="primary"):
            values = {"full_name": full_name, "bio": bio, "university": university, "major": major,
                      "interests": interests, "skills": skills, "avatar": avatar,
                      "profile_public": public, "dark_mode": dark}
            error = profile_service.update_customization(None, user["id"], values, user)
            if error:
                st.error(error)
            else:
                st.session_state["user"]["full_name"] = full_name.strip()
                st.success("Profile saved. Your theme updates now.")
                st.rerun()

    prefs = profile_service.get_preferences(None, user["id"]) or {}
    idx = 1 if get_lang() == "ar" else 0
    levels, tracks = [""] + list(curriculum.LEVELS), [""] + list(curriculum.TRACKS)
    with st.expander("My study program"):
        with st.form("study_program_form"):
            lv = st.selectbox("Level", levels, index=levels.index(prefs.get("level", "")) if prefs.get("level", "") in levels else 0,
                              format_func=lambda k: "—" if not k else curriculum.LEVELS[k][idx])
            tr = st.selectbox("Track", tracks, index=tracks.index(prefs.get("track", "")) if prefs.get("track", "") in tracks else 0,
                              format_func=lambda k: "—" if not k else curriculum.TRACKS[k][idx])
            bt = st.text_input("Batch (e.g. 2024)", value=prefs.get("batch", ""), max_chars=20,
                               help="Used for your batch leaderboard.")
            if st.form_submit_button("Save study program", type="primary"):
                error = profile_service.set_study_program(None, user["id"], lv, tr, bt)
                if error:
                    st.error(error)
                else:
                    st.session_state.pop("subj_level", None)
                    st.session_state.pop("subj_track", None)
                    st.success("Study program saved.")

    with st.expander("Change password"):
        with st.form("change_password_form"):
            current_pw = st.text_input("Current password", type="password")
            new_pw = st.text_input("New password", type="password", help="At least 8 characters, including a letter and a number.")
            confirm_pw = st.text_input("Confirm new password", type="password")
            if st.form_submit_button("Change password", type="primary"):
                if new_pw != confirm_pw:
                    st.error("New passwords do not match.")
                else:
                    error = profile_service.change_password(None, user["id"], current_pw, new_pw)
                    if error:
                        st.error(error)
                    else:
                        st.success("Password changed successfully.")
