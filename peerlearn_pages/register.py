"""Registration page. Admin can never be selected here."""
import streamlit as st

from services import auth_service
from peerlearn_pages.login import back_button
from utils.helpers import current_user, login_user

ROLE_DESCRIPTIONS = {
    "student": "Browse subjects, read explanations, and rate them.",
    "explainer": "Publish well-crafted explanations for your peers.",
    "advisor": "Review content and guide learners.",
}


def render():
    if current_user():
        st.info("You are already logged in.")
        return

    back_button()
    st.markdown("## Create your account")
    st.caption("Join PeerLearn and start learning together.")

    with st.form("register_form", clear_on_submit=False):
        full_name = st.text_input("Full name", placeholder="e.g. Sara Ahmed")
        username = st.text_input("Username", placeholder="e.g. sara_student")
        email = st.text_input("Email", placeholder="you@university.edu")
        role = st.radio(
            "I want to join as",
            ["student", "explainer", "advisor"],
            format_func=lambda r: r.capitalize(),
            horizontal=True,
            help="Admin accounts are managed by the platform only.",
        )
        st.caption(ROLE_DESCRIPTIONS[role])
        col1, col2 = st.columns(2)
        with col1:
            password = st.text_input("Password", type="password",
                                     help="At least 8 characters, with letters and numbers.")
        with col2:
            confirm = st.text_input("Confirm password", type="password")

        submitted = st.form_submit_button("Create account", type="primary",
                                          use_container_width=True)

        if submitted:
            if password != confirm:
                st.error("Passwords do not match. Please try again.")
                return
            user, error = auth_service.register_user(
                None, username, email, password, full_name, role
            )
            if error:
                st.error(error)
            else:
                login_user(auth_service.user_to_session(user))
                st.success(f"Welcome to PeerLearn, {user.full_name}!")
                st.rerun()
