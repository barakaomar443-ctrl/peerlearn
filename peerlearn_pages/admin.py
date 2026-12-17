"""Admin panel (Phases 1+8): stats, user management, moderation, export."""
import streamlit as st

from services import admin_service, analytics_service, email_service, explanation_service
from utils.helpers import current_user


def render():
    user = current_user()
    db = None

    # Backend-enforced check: only admins get in.
    if user.get("role") != "admin":
        st.error("You do not have permission to view the admin panel.")
        st.stop()

    st.markdown("## Admin panel")
    st.caption("Platform overview, user management, and content moderation.")

    platform = analytics_service.platform_stats(db)
    cols = st.columns(5)
    for i, (label, key) in enumerate([
        ("Users", "users"), ("Students", "students"), ("Explainers", "explainers"),
        ("Explanations", "explanations"), ("Total views", "views"),
    ]):
        with cols[i]:
            st.metric(label, platform[key])

    _email_settings(user)
    st.divider()

    tab_users, tab_content, tab_export = st.tabs(
        ["User management", "Content moderation", "Data export"]
    )

    # ---- User management -------------------------------------------------
    with tab_users:
        search = st.text_input("Search users", placeholder="Username, email, or name...")
        users = admin_service.list_users(db, search=search)
        if not users:
            st.info("No users match your search.")
        else:
            st.dataframe(
                [{k: u[k] for k in ("username", "email", "role", "explanations",
                                    "comments", "ratings")}
                 for u in users],
                use_container_width=True,
                hide_index=True,
            )

            st.subheader("Change a user's role")
            with st.form("role_form"):
                usernames = [u["username"] for u in users
                             if u["id"] != user["id"]]
                if not usernames:
                    st.caption("No other users to manage.")
                    target = None
                else:
                    target = st.selectbox("User", usernames)
                    new_role = st.selectbox(
                        "New role",
                        ["student", "explainer", "advisor", "admin"],
                        format_func=str.capitalize,
                    )
                    if st.form_submit_button("Update role", type="primary"):
                        target_id = next(u["id"] for u in users
                                         if u["username"] == target)
                        error = admin_service.change_user_role(
                            db, user, target_id, new_role
                        )
                        if error:
                            st.error(error)
                        else:
                            st.success(f"{target} is now a {new_role}.")
                            st.rerun()

            st.subheader("Delete a user")
            st.warning("Deleting a user removes all their explanations, "
                       "comments, and ratings. This cannot be undone.")
            deletable = [u["username"] for u in users if u["id"] != user["id"]]
            if deletable:
                victim = st.selectbox("User to delete", deletable,
                                      key="delete_user_select")
                if st.button("Delete user", type="primary"):
                    victim_id = next(u["id"] for u in users if u["username"] == victim)
                    ok, error = admin_service.delete_user(db, user, victim_id)
                    if error:
                        st.error(error)
                    else:
                        st.success(f"Deleted user '{victim}'.")
                        st.rerun()

    # ---- Content moderation ------------------------------------------------
    with tab_content:
        explanations = explanation_service.list_explanations(db)
        if not explanations:
            st.info("No explanations published yet.")
        else:
            for exp in explanations:
                with st.container(border=True):
                    col_main, col_del = st.columns([5, 1])
                    with col_main:
                        st.markdown(f"**{exp.title}**")
                        st.caption(
                            f"{exp.subject_name}   |   by {exp.author_name}   |   "
                            f"{exp.views} views"
                        )
                    with col_del:
                        if st.button("Delete", key=f"admin_del_{exp.id}"):
                            ok, error = explanation_service.delete_explanation(
                                db, exp.id, user
                            )
                            if error:
                                st.error(error)
                            else:
                                st.success(f"Deleted '{exp.title}'.")
                                st.rerun()

    # ---- Data export ---------------------------------------------------------
    with tab_export:
        st.subheader("Export users (CSV)")
        st.caption("All user records with contribution counts.")
        if st.button("Download users CSV"):
            csv_data = admin_service.export_users_csv(db)
            if csv_data:
                st.download_button("Save CSV file", csv_data,
                                   file_name="peerlearn_users.csv",
                                   mime="text/csv")
            else:
                st.info("No users to export.")

        st.subheader("Export platform snapshot (JSON)")
        st.caption("Complete snapshot of subjects, explanations, ratings, and comments.")
        if st.button("Generate JSON"):
            st.download_button("Save JSON file",
                               admin_service.export_platform_json(db),
                               file_name="peerlearn_snapshot.json",
                               mime="application/json")


_EMAIL_ERRORS = {
    "not_configured": "SMTP is not configured in .env.",
    "auth": "The mail server rejected the username or password. For Gmail use an App password.",
    "connection": "Could not reach the mail server (check SMTP_HOST, SMTP_PORT and SMTP_SECURITY).",
    "rejected": "The mail server refused the message.",
}


def _email_settings(user):
    """Admin-only: shows whether password-reset emails can be sent and sends a test message to the admin."""
    status = email_service.get_email_status()
    label = "Email for password reset: ready" if status["configured"] else "Email for password reset: not set up"
    with st.expander(label, expanded=not status["configured"]):
        if not status["configured"]:
            st.warning("Forgot-password emails cannot be sent yet. Add these lines to the .env file next to app.py "
                       "(Gmail example; use an App password, not your normal password):")
            st.code("SMTP_HOST=smtp.gmail.com\nSMTP_PORT=587\nSMTP_USER=you@gmail.com\nSMTP_PASSWORD=your-app-password",
                    language="bash")
            st.caption("Free options: a Gmail account with 2-step verification and an App password, or the free SMTP plan of "
                       "Brevo or Mailjet. Changes in .env apply without restarting.")
            return
        st.write(f"Server: `{status['host']}:{status['port']}` ({status['security']}) · From: `{status['sender']}`")
        if email_service.last_error:
            st.warning("Last reset email failed: " + _EMAIL_ERRORS.get(email_service.last_error, email_service.last_error))
        if st.button("Send a test email to my address", key="smtp_test"):
            ok, code = email_service.send_email(
                user["email"], "PeerLearn test email",
                "If you can read this, password-reset emails will work.")
            if ok:
                st.success(f"Sent to {user['email']}. Check the inbox (and spam).")
            else:
                st.error(_EMAIL_ERRORS.get(code, "The email could not be sent."))
