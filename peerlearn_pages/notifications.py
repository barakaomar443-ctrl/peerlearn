"""Notifications page: inbox and persisted category/email preferences."""
import streamlit as st

from services import notification_service, profile_service
from utils.helpers import current_user


def render():
    user = current_user()
    st.markdown("## Notifications")
    unread = notification_service.unread_count(None, user["id"])
    st.caption(f"{unread} unread" if unread else "You're all caught up.")

    left, right = st.columns(2)
    with left:
        if st.button("Mark all as read", disabled=not unread):
            notification_service.mark_all_read(None, user["id"])
            st.rerun()
    prefs = profile_service.get_preferences(None, user["id"])
    with right:
        with st.expander("Notification preferences"):
            with st.form("notification_preferences"):
                values = {
                    "notify_ratings": st.checkbox("Ratings on my explanations", value=bool(prefs["notify_ratings"])),
                    "notify_comments": st.checkbox("Comments on my explanations", value=bool(prefs["notify_comments"])),
                    "notify_replies": st.checkbox("Replies to my comments", value=bool(prefs["notify_replies"])),
                    "notify_groups": st.checkbox("Study group announcements", value=bool(prefs["notify_groups"])),
                    "email_enabled": st.checkbox("Email me these notifications (optional)", value=bool(prefs["email_enabled"])),
                }
                if st.form_submit_button("Save preferences", type="primary"):
                    error = profile_service.update_notification_preferences(None, user["id"], values, user)
                    if error:
                        st.error(error)
                    else:
                        st.success("Notification preferences saved.")
                        st.rerun()
            if notification_service.email_delivery_configured():
                st.caption("Email delivery is configured. Messages are sent only when you opt in.")
            else:
                st.caption("Email opt-in is saved, but delivery remains off until the deployment administrator configures SMTP.")

    items = notification_service.list_notifications(None, user["id"])
    if not items:
        st.info("No notifications yet. Choose the categories you want to receive above.")
        return

    for item in items:
        with st.container(border=True):
            col_main, col_action = st.columns([5, 1])
            with col_main:
                st.markdown(f"**{item['message']}**" if not item["is_read"] else item["message"])
                st.caption(item["created_at"])
            with col_action:
                if not item["is_read"] and st.button("Mark read", key=f"notif_{item['id']}"):
                    notification_service.mark_read(None, user["id"], item["id"])
                    st.rerun()
