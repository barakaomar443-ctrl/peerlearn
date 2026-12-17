"""
Shared UI helpers: session management and small display utilities.

Session state keys used across the app:
    user            — dict for the logged-in user (None when logged out)
    viewed_explanations — set of explanation ids already counted this session
"""

import streamlit as st

RTL_STYLESHEET = """
<style>
[dir="rtl"] { text-align: right; }
</style>
"""

SUPPORTED_LANGUAGES = ("en", "ar")


def init_session():
    """Make sure the expected session keys exist on every rerun."""
    if "user" not in st.session_state:
        st.session_state.user = None
    if "viewed_explanations" not in st.session_state:
        st.session_state.viewed_explanations = set()


def current_user() -> dict | None:
    """Return the logged-in user dict, or None."""
    return st.session_state.get("user")


def is_logged_in() -> bool:
    return current_user() is not None


def has_role(*roles: str) -> bool:
    """True when the current user has one of the given roles."""
    user = current_user()
    return bool(user and user.get("role") in roles)


def login_user(user_dict: dict):
    st.session_state.user = user_dict


def logout_user():
    st.session_state.user = None
    st.session_state.viewed_explanations = set()


def mark_viewed(explanation_id: int) -> bool:
    """Mark an explanation as viewed in this session.

    Returns True the first time it is seen, so the caller only
    increments the view counter once per browser session — this
    prevents duplicate counting from Streamlit reruns.
    """
    seen = st.session_state.viewed_explanations
    if explanation_id in seen:
        return False
    seen.add(explanation_id)
    return True


def stars_display(avg: float | None, count: int) -> str:
    """Render a star string like '****  4.2 (5 ratings)'."""
    if avg is None:
        return "No ratings yet"
    full = int(round(avg))
    stars = "\u2605" * full + "\u2606" * (5 - full)
    label = "rating" if count == 1 else "ratings"
    return f"{stars} {avg:.1f} ({count} {label})"


def apply_rtl(lang: str):
    """Placeholder for future Arabic / right-to-left support."""
    if lang == "ar":
        st.markdown(RTL_STYLESHEET, unsafe_allow_html=True)
