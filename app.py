"""
PeerLearn — Collaborative Learning Platform.

Run locally with:
    streamlit run app.py
"""

import html
import logging
import os
import re
import streamlit as st


_TRUE = ("1", "true", "yes", "on")
_CONFIG_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
_secrets_unreadable = False      # True when a Secrets file exists but is not valid TOML (see the check after set_page_config)


def _load_streamlit_secrets_into_env() -> None:
    """Hosted deployments keep settings in Streamlit "Secrets"; expose plain values as environment variables
    (real environment variables win). Must run before the modules below read their configuration.

    * Top-level values are exported as they are. Values inside a [table] are exported too when their name looks like a
      setting (UPPER_CASE), so a DATABASE_URL pasted under a table header is not silently ignored.
    * "No secrets at all" (a normal local run) is fine; a Secrets file that exists but cannot be parsed is remembered,
      and the app refuses to start instead of quietly falling back to the temporary SQLite file.
    """
    global _secrets_unreadable

    def export(mapping, depth=0):
        for key, value in mapping.items():
            if isinstance(value, (str, int, float, bool)):
                if depth == 0 or _CONFIG_NAME.match(str(key)):
                    os.environ.setdefault(str(key), str(value))
            elif hasattr(value, "items") and depth < 2:
                export(value, depth + 1)

    try:
        export(st.secrets)
    except Exception as exc:
        if "parsing" in str(exc).lower():          # "Error parsing secrets file ..." (invalid TOML)
            _secrets_unreadable = True
        # otherwise: no secrets configured (local run)


_load_streamlit_secrets_into_env()

from curriculum import sync_curriculum  # noqa: E402
from database import init_db, seed_demo_data, using_postgres  # noqa: E402
from peerlearn_pages import dashboard  # noqa: E402
from utils.helpers import current_user, init_session, is_logged_in, logout_user  # noqa: E402
from ui.i18n import LANGUAGES, LANG_KEY, apply_direction, install_auto_translate, t  # noqa: E402
from ui.backdrop import backdrop_html  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

st.set_page_config(
    page_title="PeerLearn",
    page_icon="\U0001F393",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_session()

_log = logging.getLogger("peerlearn.startup")

if _secrets_unreadable:
    st.error(t("The app settings (Secrets) could not be read."))
    st.info(t('The Secrets text is not valid TOML. Every value needs quotes, for example: DATABASE_URL = "postgresql://...". '
              "The app was stopped on purpose so it does not run on a temporary database."))
    st.stop()

if os.getenv("PEERLEARN_REQUIRE_POSTGRES", "").strip().lower() in _TRUE and not using_postgres():
    # Optional safety latch for production: never silently serve (and lose) data on the temporary SQLite file.
    st.error(t("PeerLearn cannot reach its database right now."))
    st.info(t("This site is set to require PostgreSQL, but no working DATABASE_URL was found in the settings. "
              "The app was stopped on purpose so it does not run on a temporary database."))
    st.stop()


@st.cache_resource(show_spinner=False)
def _bootstrap_admin_once():
    """First admin from PEERLEARN_ADMIN_* (no shell needed). Runs once per server process, not on every rerun.
    A configuration problem goes to the app logs only: visitors must not see deployment details."""
    from services.auth_service import ensure_bootstrap_admin
    status, error = ensure_bootstrap_admin()
    if error:
        _log.warning("Bootstrap admin not created: %s", error)
    return status


# Create tables on first run, then seed clearly-labeled demo content.
try:
    init_db()
    sync_curriculum()  # idempotent: faculty subjects + level/track mapping
    _bootstrap_admin_once()
except Exception as _exc:
    if type(_exc).__name__ != "DatabaseUnavailable":       # (a real bug: let Streamlit report it)
        raise
    _log.error("Database unavailable at startup (%s)", _exc)
    st.error(t("PeerLearn cannot reach its database right now."))
    st.info(t("Please wait a minute and press Try again. If it keeps happening, the administrator should check the "
              "database (for example a paused Supabase project) and the app logs."))
    st.button(t("Try again"))
    st.stop()

# Demo accounts have publicly known passwords (admin123 ...). Never create them on a PostgreSQL (production) database
# unless someone deliberately opts in with PEERLEARN_ALLOW_DEMO_SEED_ON_POSTGRES=true.
SEED_DEMO = os.getenv("PEERLEARN_SEED_DEMO", "false").strip().lower() in _TRUE
if SEED_DEMO and using_postgres() and os.getenv("PEERLEARN_ALLOW_DEMO_SEED_ON_POSTGRES", "").strip().lower() not in _TRUE:
    _log.warning("PEERLEARN_SEED_DEMO ignored: demo accounts are not created on a PostgreSQL database.")
    SEED_DEMO = False
if SEED_DEMO:
    seed_demo_data()

active_user = current_user()
dark_mode = bool(st.session_state.get("ui_dark", False))  # logged-out default
if active_user:
    # Revalidate identity and role against the database on each rerun. This prevents
    # deleted accounts and stale privileged sessions after an admin role change.
    from services.auth_service import get_user_by_id, user_to_session
    from utils.helpers import logout_user
    verified_user = get_user_by_id(None, active_user["id"])
    if verified_user is None:
        logout_user()
        active_user = None
    else:
        active_user = user_to_session(verified_user)
        st.session_state.user = active_user
        from services.profile_service import get_preferences
        _prefs = get_preferences(None, active_user["id"])
        dark_mode = bool(_prefs["dark_mode"])
        st.session_state[LANG_KEY] = _prefs.get("language") or "en"

st.session_state["ui_dark"] = dark_mode
install_auto_translate()

# Apply the saved color palette and text direction before rendering any page.
apply_theme(dark_mode)
apply_direction()
st.markdown(backdrop_html(), unsafe_allow_html=True)   # animated cartoon doodles behind the page


def brand_header():
    st.markdown(
        """
        <div class="pl-brand">
          <div class="pl-brand-mark">P</div>
          <div class="pl-brand-name">Peer<b>Learn</b></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------
NAV_KEY = "nav_page"


def _on_dark_change():
    value = bool(st.session_state["dark_toggle"])
    me = current_user()
    if me:
        from services import profile_service
        profile_service.set_ui_prefs(None, me["id"], dark_mode=value)
    st.session_state["ui_dark"] = value


def _on_lang_change():
    value = st.session_state["lang_radio"]
    me = current_user()
    if me:
        from services import profile_service
        profile_service.set_ui_prefs(None, me["id"], language=value)
    st.session_state[LANG_KEY] = value


def ui_controls():
    """Language switch and light/dark toggle, available before and after login."""
    from ui.i18n import get_lang
    st.session_state["lang_radio"] = get_lang()
    st.session_state["dark_toggle"] = bool(st.session_state.get("ui_dark", False))
    st.radio("Language", list(LANGUAGES), format_func=LANGUAGES.get, horizontal=True,
             key="lang_radio", on_change=_on_lang_change, label_visibility="collapsed")
    st.toggle("Dark mode", key="dark_toggle", on_change=_on_dark_change)


def _do_logout():
    """Runs before the next rerun, so it may safely reset widget-bound keys such as the menu selection."""
    logout_user()
    st.session_state[NAV_KEY] = "Dashboard"
    st.session_state["entered"] = False          # back to the landing page


def nav_label(choice: str) -> str:
    if choice.startswith("Notifications ("):
        return t("Notifications") + choice[len("Notifications"):]
    return t(choice)

with st.sidebar:
    brand_header()
    st.caption("Learn together. Explain it once, help everyone.")
    ui_controls()

    from peerlearn_pages import (  # noqa: E402
        admin,
        analytics,
        assistant,
        dashboard,
        explanations,
        groups,
        landing,
        gpa,
        library,
        login,
        notifications,
        profile,
        progress,
        recommendations,
        register,
        subjects,
    )

    user = current_user()

    if not is_logged_in():
        st.radio("Navigate", ["Login", "Register"], format_func=t,
                 key="auth_choice", label_visibility="collapsed")
        if SEED_DEMO:
            st.divider()
            st.caption("Local demo accounts are listed in the README.")
    else:
        _name = str(user["full_name"])
        from services import study_service
        from ui.avatars import cartoon_avatar, initial_avatar
        _awards = study_service.user_awards(None, user["id"])
        if _awards["leading"]:
            _face = cartoon_avatar(int(_awards["current_month"][5:7]), size=44, crown=True)
        elif _awards["won_months"]:
            _face = cartoon_avatar(int(_awards["won_months"][0][5:7]), size=44)
        else:
            from services import profile_service as _ps
            _face = (f'<span class="pl-avatar" style="width:38px;height:38px;font-size:20px">'
                     f'{_ps.get_avatar_emoji(None, user["id"])}</span>')
        st.markdown(
            f"""
            <div class="pl-user-card">
              {_face}
              <div>
                <div class="pl-user-name">{html.escape(_name)}</div>
                <div class="pl-user-role">{html.escape(str(user['role']))}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        from services import notification_service

        unread = notification_service.unread_count(None, user["id"])
        choices = [
            "Dashboard", "Explanations", "Subjects", "My Library",
            "Study Groups", "GPA Calculator", "Recommendations", "AI Assistant", "Progress", "Analytics",
            (f"Notifications ({unread})" if unread else "Notifications"),
            "My Profile",
        ] + (["Admin Panel"] if user["role"] == "admin" else [])
        if NAV_KEY not in st.session_state or st.session_state[NAV_KEY] not in choices:
            st.session_state[NAV_KEY] = "Dashboard"
        st.radio("Navigate", choices, key=NAV_KEY, format_func=nav_label,
                 label_visibility="collapsed")

        st.divider()
        st.button(t("Log out"), use_container_width=True, on_click=_do_logout)

# ---------------------------------------------------------------------------
# Main content area (NOT inside the sidebar)
# ---------------------------------------------------------------------------
if not is_logged_in():
    if not st.session_state.get("entered", False):
        landing.render()
    elif st.session_state.get("auth_choice", "Login") == "Login":
        login.render()
    else:
        register.render()
else:
    from services import auth_service, notification_service

    if auth_service.must_change_password(None, current_user()["id"]):
        login.render_force_change()      # signed in with an emailed temporary password
        st.stop()

    from services import study_service
    from ui.i18n import get_lang, is_rtl
    from ui.topbar import render_topbar

    render_topbar(study_service.streak_info(None, current_user()["id"]), get_lang(), dark_mode, is_rtl(),
                  {"days": t("days"), "today": t("Today")})
    page = st.session_state.get(NAV_KEY, "Dashboard")
    if page.startswith("Notifications"):
        page = "Notifications"
    if page == "Dashboard":
        dashboard.render()
    elif page == "Subjects":
        subjects.render()
    elif page == "Explanations":
        explanations.render()
    elif page == "My Library":
        library.render()
    elif page == "Study Groups":
        groups.render()
    elif page == "GPA Calculator":
        gpa.render()
    elif page == "Recommendations":
        recommendations.render()
    elif page == "AI Assistant":
        assistant.render()
    elif page == "Progress":
        progress.render()
    elif page == "Analytics":
        analytics.render()
    elif page == "Notifications":
        notifications.render()
    elif page == "My Profile":
        profile.render()
    elif page == "Admin Panel":
        admin.render()
