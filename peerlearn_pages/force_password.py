"""Shown right after signing in with a temporary (emailed) password."""
import streamlit as st

from services import auth_service
from utils.helpers import current_user


def render():
    user = current_user()
    st.markdown("## Choose a new password")
    st.info("You signed in with a temporary password. Pick a new one to continue.")
    with st.form("force_password_form"):
        new_pw = st.text_input("New password", type="password",
                               help="At least 8 characters, including a letter and a number.")
        confirm = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Save new password", type="primary"):
            if new_pw != confirm:
                st.error("New passwords do not match.")
            else:
                error = auth_service.set_new_password(None, user["id"], new_pw)
                if error:
                    st.error(error)
                else:
                    st.session_state.pop("pw_change_checked", None)
                    st.success("Password updated.")
                    st.rerun()
