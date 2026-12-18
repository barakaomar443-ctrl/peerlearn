"""Study groups: browse, create, chat (text, photos and any file), Google Meet links, timer, members."""
import html
import re

import streamlit as st
import streamlit.components.v1 as components

from services import file_service, group_service, subject_service
from ui.i18n import t
from utils.helpers import current_user

URL_RE = re.compile(r"(https?://[^\s<]+)")


def render():
    user = current_user()
    db = None

    open_id = st.session_state.get("open_group")
    if open_id:
        if st.button("← " + t("Study Groups"), key="back_to_groups"):
            st.session_state.pop("open_group", None)
            st.rerun()
        _group_space(db, user, open_id)
        return

    st.markdown(t("## Study groups"))
    st.caption(t("Learn together: discussions, shared resources, and sessions."))

    my_groups = group_service.my_groups(db, user["id"])
    tab_browse, tab_my, tab_create = st.tabs(
        [t("Browse groups"), f"{t('My groups')} ({len(my_groups)})", t("+ Create")]
    )
    with tab_browse:
        _browse(db, user)
    with tab_my:
        _my_groups(db, user, my_groups)
    with tab_create:
        _create(db, user)


def _browse(db, user):
    search = st.text_input(t("Search groups"), placeholder=t("Search by name..."),
                           label_visibility="collapsed")
    groups = group_service.list_groups(db, search=search)
    if not groups:
        st.info(t("No groups found. Create the first one!"))
        return
    for g in groups:
        with st.container(border=True):
            col_main, col_action = st.columns([4, 1])
            with col_main:
                st.markdown(f"**{g['name']}**")
                if g["description"]:
                    st.caption(g["description"][:120])
                st.caption(f"{t('Subject')}: {g['subject_name'] or t('General')}   |   "
                           f"{g['owner_name']}   |   {g['member_count']} {t('Members')}")
            with col_action:
                if not group_service.is_member(db, g["id"], user["id"]):
                    if st.button(t("Join"), key=f"join_{g['id']}"):
                        error = group_service.join_group(db, g["id"], user["id"])
                        if error:
                            st.error(error)
                        else:
                            st.session_state["open_group"] = g["id"]
                            st.rerun()
                else:
                    st.success(t("Member"))
            if st.button(t("Open group"), key=f"open_{g['id']}"):
                st.session_state["open_group"] = g["id"]
                st.rerun()


def _my_groups(db, user, my_groups):
    if not my_groups:
        st.info(t("You haven't joined any groups yet. Browse groups to find one."))
        return
    for g in my_groups:
        with st.container(border=True):
            st.markdown(f"**{g['name']}**   ({g['member_count']} {t('Members')})")
            if st.button(t("Open"), key=f"my_open_{g['id']}"):
                st.session_state["open_group"] = g["id"]
                st.rerun()


def _create(db, user):
    subjects = subject_service.list_subjects(db)
    subject_names = [t("General")] + [s.name for s in subjects]
    with st.form("create_group_form"):
        name = st.text_input(t("Group name"))
        description = st.text_area(t("Description"), placeholder=t("What will this group study?"))
        subject = st.selectbox(t("Related subject"), subject_names)
        if st.form_submit_button(t("Create group"), type="primary"):
            subject_id = None
            if subject != t("General"):
                subject_id = next(s.id for s in subjects if s.name == subject)
            group, error = group_service.create_group(db, name, description, subject_id, user["id"])
            if error:
                st.error(error)
            else:
                # Go straight into the new group: its chat is ready for members.
                st.session_state["open_group"] = group["id"]
                st.rerun()


# --------------------------------------------------------------------------
# Chat helpers
# --------------------------------------------------------------------------
def _linkify(text: str) -> str:
    safe = html.escape(text)
    return URL_RE.sub(lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>', safe)


@st.cache_data(max_entries=60, show_spinner=False)
def _attachment_bytes(group_id: int, file_id: int, user_id: int, role: str):
    """Cached read so the 4-second chat refresh does not re-read files from disk."""
    return group_service.read_attachment(None, group_id, file_id, {"id": user_id, "role": role})


def _render_file(group_id, f, user, can_view):
    icon = {"image": "🖼️", "audio": "🎧", "video": "🎬"}.get(f["kind"], "📎")
    label = f"{icon} {f['name']} · {file_service.human_size(f['size'])}"
    if not can_view:
        st.caption(f"{label} — {t('Join the group to view files.')}")
        return
    name, mime, data = _attachment_bytes(group_id, f["id"], user["id"], user["role"])
    if data is None:
        st.caption(f"{label} — {t(mime)}")
        return
    if f["kind"] == "image":
        st.image(data, width=280, caption=f["name"])
    elif f["kind"] == "audio":
        st.audio(data, format=mime)
    elif f["kind"] == "video":
        st.video(data, format=mime)
    st.download_button(f"⬇ {label}", data=data, file_name=name, mime=mime,
                       key=f"dl_{group_id}_{f['id']}", on_click="ignore")


def _render_messages(messages, user, group_id, can_view_files, can_moderate=False):
    if not messages:
        st.caption(t("No messages yet. Say hi!"))
        return
    for m in messages:
        mine = " me" if m["author_id"] == user["id"] else ""
        text = f'<div>{_linkify(m["body"])}</div>' if m["body"] else ""
        st.markdown(
            f'<div class="pl-msg{mine}"><div class="who">{html.escape(m["author_name"])}'
            f' <span class="when">· {html.escape(m["created_at"][:16])}</span></div>{text}</div>',
            unsafe_allow_html=True,
        )
        for f in m["files"]:
            _render_file(group_id, f, user, can_view_files)
        if m["author_id"] == user["id"] or can_moderate:
            if st.button("🗑 " + t("Delete message"), key=f"delmsg_{group_id}_{m['id']}", type="tertiary"):
                error = group_service.delete_message(None, group_id, user, m["id"])
                if error:
                    st.error(t(error))
                else:
                    st.rerun(scope="fragment")


@st.fragment(run_every=4)
def _chat(db, user, group_id, is_member, is_owner=False):
    """Chat that refreshes itself every few seconds without reloading the page."""
    can_view = is_member or user["role"] == "admin"
    box = st.container(height=420, border=True)
    with box:
        _render_messages(group_service.list_messages_chronological(db, group_id, limit=60),
                         user, group_id, can_view, can_moderate=is_owner)
    if is_member:
        with st.form(f"msg_form_{group_id}", clear_on_submit=True):
            body = st.text_input(t("Write a message"), label_visibility="collapsed",
                                 placeholder=t("Share something with the group..."))
            files = st.file_uploader(
                t("Attach files, photos or any document"), accept_multiple_files=True,
                key=f"msg_files_{group_id}",
                help=t("Up to {n} files, {mb} MB each.", n=file_service.max_files_per_message(),
                       mb=file_service.max_file_bytes() // (1024 * 1024)),
            )
            if st.form_submit_button(t("Send"), type="primary"):
                payload = [(f.name, f.getvalue()) for f in (files or [])]
                error = group_service.post_message(db, group_id, user, body, files=payload)
                if error:
                    st.error(t(error))
                else:
                    st.rerun(scope="fragment")
    else:
        st.caption(t("Join the group to join the discussion."))


def _meet_box(db, user, group_id):
    with st.expander("📹 Google Meet"):
        st.caption(t("Open a new Google Meet, copy its link, and paste it here so everyone can join from the chat."))
        st.link_button(t("Start Google Meet"), "https://meet.google.com/new")
        with st.form(f"meet_form_{group_id}", clear_on_submit=True):
            link = st.text_input(t("Google Meet link"), placeholder="https://meet.google.com/abc-defg-hij")
            if st.form_submit_button(t("Send link to chat")):
                error = group_service.post_meeting_link(db, group_id, user, link)
                if error:
                    st.error(error)
                else:
                    st.rerun()


def _pomodoro():
    dark = st.session_state.get("ui_dark", False)
    fg, bg, accent = ("#ece8e0", "#1d1c1a", "#e0897e") if dark else ("#1c1b19", "#ffffff", "#b85450")
    labels = {"focus": t("Focus"), "short": t("Short break"), "long": t("Long break"),
              "start": t("Start"), "pause": t("Pause"), "reset": t("Reset")}
    components.html(f"""
    <div style="font-family:Inter,Cairo,sans-serif;color:{fg};background:{bg};border-radius:14px;padding:18px;text-align:center">
      <div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap;margin-bottom:10px">
        <button class="m" data-m="25">{labels['focus']} 25</button>
        <button class="m" data-m="5">{labels['short']} 5</button>
        <button class="m" data-m="15">{labels['long']} 15</button>
      </div>
      <div id="time" style="font-size:56px;font-weight:700;letter-spacing:2px;color:{accent}">25:00</div>
      <div style="margin-top:10px;display:flex;gap:8px;justify-content:center">
        <button id="go">{labels['start']}</button><button id="reset">{labels['reset']}</button>
      </div>
    </div>
    <style>
      button{{border:1px solid {accent};background:transparent;color:{fg};padding:7px 14px;border-radius:9px;cursor:pointer;font-size:14px}}
      button:hover,button.on{{background:{accent};color:#fff}}
    </style>
    <script>
      let mins=25,left=mins*60,timer=null;
      const el=document.getElementById('time'),go=document.getElementById('go');
      const show=()=>{{el.textContent=String(Math.floor(left/60)).padStart(2,'0')+':'+String(left%60).padStart(2,'0')}};
      const stop=()=>{{clearInterval(timer);timer=null;go.textContent='{labels['start']}'}};
      document.querySelectorAll('.m').forEach(b=>b.onclick=()=>{{stop();mins=+b.dataset.m;left=mins*60;show();
        document.querySelectorAll('.m').forEach(x=>x.classList.remove('on'));b.classList.add('on')}});
      go.onclick=()=>{{ if(timer){{stop();return}} go.textContent='{labels['pause']}';
        timer=setInterval(()=>{{left--;show();if(left<=0){{stop();left=mins*60;show();try{{new Audio('data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=').play()}}catch(e){{}}}}}},1000)}};
      document.getElementById('reset').onclick=()=>{{stop();left=mins*60;show()}};
    </script>
    """, height=250)


def _group_space(db, user, group_id):
    group = group_service.get_group(db, group_id)
    if group is None:
        st.error(t("This group no longer exists."))
        st.session_state.pop("open_group", None)
        return

    is_owner = group_service.is_owner(db, group_id, user["id"], user["role"])
    is_member = group_service.is_member(db, group_id, user["id"])

    st.subheader(group["name"])
    st.caption(f"{group['member_count']} {t('Members')}   |   "
               f"{t('You own this group') if is_owner else t('Member') if is_member else t('Not a member')}")

    for a in group_service.list_announcements(db, group_id):
        st.info(f"**{a['author_name']}:** {a['body']}")
    if is_owner:
        with st.expander(t("Post announcement")):
            with st.form(f"ann_form_{group_id}"):
                body = st.text_area(t("Announcement"))
                if st.form_submit_button(t("Post")):
                    error = group_service.post_announcement(db, group_id, user, body)
                    if error:
                        st.error(error)
                    else:
                        st.rerun()

    tab_chat, tab_res, tab_sess, tab_timer, tab_members = st.tabs(
        [t("Discussion"), t("Resources"), t("Sessions"), t("Study timer"), t("Members")]
    )

    with tab_chat:
        _chat(db, user, group_id, is_member, is_owner)
        if is_member:
            _meet_box(db, user, group_id)

    with tab_res:
        if is_member:
            with st.form(f"res_form_{group_id}"):
                title = st.text_input(t("Resource title"))
                url = st.text_input(t("URL"))
                if st.form_submit_button(t("Add resource")):
                    error = group_service.add_resource(db, group_id, user, title, url)
                    if error:
                        st.error(error)
                    else:
                        st.rerun()
        for r in group_service.list_resources(db, group_id):
            st.markdown(f"[{r['title']}]({r['url']})")
            st.caption(f"{r['author_name']}")

    with tab_sess:
        if is_member:
            with st.form(f"sess_form_{group_id}"):
                title = st.text_input(t("Session title"))
                when = st.text_input(t("When (YYYY-MM-DD HH:MM)"), placeholder="2026-01-15 18:00")
                if st.form_submit_button(t("Schedule session")):
                    error = group_service.schedule_session(db, group_id, user, title, when)
                    if error:
                        st.error(error)
                    else:
                        st.rerun()
        sessions = group_service.list_sessions(db, group_id)
        if sessions:
            for s in sessions:
                st.markdown(f"**{s['title']}**")
                st.caption(f"{s['scheduled_at']}   |   {s['creator_name']}")
        else:
            st.info(t("No sessions scheduled yet."))

    with tab_timer:
        _pomodoro()

    with tab_members:
        if is_member:
            with st.form(f"add_member_form_{group_id}", clear_on_submit=True):
                uname = st.text_input(t("Username to add"), placeholder="@username")
                if st.form_submit_button(t("Add member")):
                    error = group_service.add_member_by_username(db, group_id, user, uname)
                    if error:
                        st.error(error)
                    else:
                        st.rerun()
        for m in group_service.list_members(db, group_id):
            col_m, col_x = st.columns([4, 1])
            with col_m:
                st.markdown(f"{m['full_name']} (@{m['username']}) · {m['role']}")
            with col_x:
                if is_owner and m["id"] != user["id"]:
                    if st.button(t("Remove"), key=f"rm_{group_id}_{m['id']}"):
                        error = group_service.remove_member(db, group_id, user, m["id"])
                        if error:
                            st.error(error)
                        else:
                            st.rerun()
        if is_member and not is_owner:
            st.divider()
            if st.button("🚪 " + t("Leave group"), key=f"leave_{group_id}"):
                error = group_service.leave_group(db, group_id, user["id"])
                if error:
                    st.error(t(error))
                else:
                    st.session_state.pop("open_group", None)
                    st.toast(t("You left the group."))
                    st.rerun()
        elif is_owner and group["owner_id"] == user["id"]:
            st.caption(t("Owners cannot leave their own group. Delete it instead."))
        if is_owner:
            st.divider()
            st.warning(t("Deleting the group removes its chat, files, resources and sessions for everyone. This cannot be undone."))
            sure = st.checkbox(t("I understand, delete this group"), key=f"del_sure_{group_id}")
            if st.button(t("Delete group"), type="primary", disabled=not sure, key=f"del_{group_id}"):
                error = group_service.delete_group(db, group_id, user)
                if error:
                    st.error(t(error))
                else:
                    st.session_state.pop("open_group", None)
                    st.toast(t("Group deleted."))
                    st.rerun()

    if not is_member and st.button(t("Join this group")):
        error = group_service.join_group(db, group_id, user["id"])
        if error:
            st.error(error)
        else:
            st.rerun()
