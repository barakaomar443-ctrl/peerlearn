"""Login page: sign in, forgot password (temporary password by email) and the forced password change."""
import streamlit as st

from services import auth_service, email_service
from ui.i18n import t
from utils.helpers import current_user, login_user


def _back_home():
    st.session_state["entered"] = False


def back_button():
    st.button(t("← Back to start"), key="back_home", type="tertiary", on_click=_back_home)


def render():
    if current_user():
        st.info("You are already logged in.")
        return

    back_button()
    st.markdown("## Welcome back")
    st.caption("Sign in to continue learning with your peers.")

    with st.form("login_form", clear_on_submit=False):
        identifier = st.text_input("Username or email", placeholder="e.g. sara_student")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)

        if submitted:
            user, error = auth_service.login_user(None, identifier, password)
            if error:
                st.error(error)
            else:
                login_user(auth_service.user_to_session(user))
                st.session_state["force_pw_change"] = auth_service.must_change_password(None, user.id)
                st.rerun()

    with st.expander(t("Forgot your password?")):
        _forgot_password()
    return None


def _forgot_password():
    st.caption(t("Enter the email of your account. We will email you a new temporary password. "
                 "You will choose your own password right after you sign in with it."))
    with st.form("forgot_form", clear_on_submit=False):
        email = st.text_input(t("Account email"), placeholder="name@example.com", key="forgot_email")
        go = st.form_submit_button(t("Email me a new password"), use_container_width=True)
    if not go:
        return
    result = auth_service.request_password_reset(None, email)
    if result == "invalid_email":
        st.error(t("Enter a valid email address."))
    elif result == "not_configured":
        st.error(t("Email sending is not set up on this server yet. Ask the administrator to configure SMTP in .env."))
    else:   # identical for existing and unknown addresses
        st.success(t("If an account exists for this email, a new temporary password is on its way. "
                     "It can take a minute, and please check your spam folder. You can ask again after 10 minutes."))


def render_force_change():
    """Shown right after a login with a temporary password; nothing else is reachable until it is changed."""
    user = current_user()
    st.markdown(f"## {t('Choose your new password')}")
    st.info(t("You signed in with a temporary password. Choose a new password to continue."))
    with st.form("force_change_form"):
        new_pw = st.text_input(t("New password"), type="password", help=t("At least 8 characters, with a letter and a number."))
        confirm = st.text_input(t("Confirm new password"), type="password")
        go = st.form_submit_button(t("Save and continue"), type="primary", use_container_width=True)
    if go:
        if new_pw != confirm:
            st.error(t("The two passwords do not match."))
            return
        error = auth_service.set_new_password_after_reset(None, user["id"], new_pw)
        if error:
            st.error(t(error))
        else:
            st.session_state["force_pw_change"] = False
            st.toast(t("Password updated."))
            st.rerun()
