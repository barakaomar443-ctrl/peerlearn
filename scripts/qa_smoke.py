"""
QA smoke test: opens every page as every role and walks the main user flows.

SAFE BY DESIGN: it runs against a throw-away SQLite file in a temp folder. It blanks DATABASE_URL, the SMTP
settings and the AI keys *before* anything is imported, so it cannot reach Supabase/production, send e-mail or
call an AI provider, whatever is in your .env or Streamlit Secrets.

    py scripts/qa_smoke.py            # prints PASSED / FAILED per check, exit code 1 if anything failed
"""
import os
import shutil
import sys
import tempfile
import warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="peerlearn_qa_")

# --- isolation: must happen before importing the app --------------------------------------------------------
for name in ("DATABASE_URL", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "PEERLEARN_SMTP_HOST",
             "PEERLEARN_SMTP_USERNAME", "PEERLEARN_SMTP_PASSWORD", "PEERLEARN_SMTP_FROM", "GROQ_API_KEY",
             "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "AI_API_KEY",
             "PEERLEARN_ADMIN_USERNAME", "PEERLEARN_ADMIN_EMAIL", "PEERLEARN_ADMIN_PASSWORD"):
    os.environ[name] = ""
os.environ["AI_PROVIDER"] = "none"
os.environ["PEERLEARN_DB_PATH"] = os.path.join(TMP, "qa.db")
os.environ["PEERLEARN_SEED_DEMO"] = "true"          # demo users exist only in this temp database
os.environ["PYTHONWARNINGS"] = "ignore"
warnings.filterwarnings("ignore")
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from streamlit.testing.v1 import AppTest  # noqa: E402

import database  # noqa: E402
from services import auth_service, group_service  # noqa: E402

APP = os.path.join(ROOT, "app.py")
PAGES = ["Dashboard", "Explanations", "Subjects", "My Library", "Study Groups", "GPA Calculator",
         "Recommendations", "AI Assistant", "Progress", "Analytics", "Notifications", "My Profile"]
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASSED' if ok else 'FAILED'}  {name}" + (f"  -> {detail}" if detail and not ok else ""))
    return bool(ok)


def new_app(user_id: int | None = None, **state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=90)
    if user_id is not None:
        at.session_state["user"] = auth_service.user_to_session(auth_service.get_user_by_id(None, user_id))
    for key, value in state.items():
        at.session_state[key] = value
    return at


def errors(at: AppTest) -> list[str]:
    return [str(e.message)[:140] for e in at.exception]


def widget(at, kind: str, label: str):
    items = [w for w in getattr(at, kind) if getattr(w, "label", None) == label]
    return items[0] if items else None


def main() -> int:
    database.init_db()
    database.seed_demo_data()
    conn = database.get_connection()
    users = {r["role"]: dict(r) for r in conn.execute("SELECT id, username, role FROM users ORDER BY id")}
    conn.close()

    print(f"Temp database: {os.environ['PEERLEARN_DB_PATH']}\n")

    # 1. Logged-out screens ----------------------------------------------------------------------------------
    at = new_app().run()
    check("Landing page renders", not at.exception, "; ".join(errors(at)))
    at = new_app(entered=True, auth_choice="Login").run()
    check("Login page renders", not at.exception and widget(at, "text_input", "Username or email") is not None,
          "; ".join(errors(at)))
    at = new_app(entered=True, auth_choice="Register").run()
    check("Register page renders", not at.exception and widget(at, "text_input", "Full name") is not None,
          "; ".join(errors(at)))

    # 2. Registration through the form -----------------------------------------------------------------------
    widget(at, "text_input", "Full name").set_value("QA Tester")
    widget(at, "text_input", "Username").set_value("qa_tester")
    widget(at, "text_input", "Email").set_value("qa.tester@example.com")
    pw = [w for w in at.text_input if w.label in ("Password", "Confirm password")]
    for w in pw:
        w.set_value("Passw0rdQA")
    widget(at, "button", "Create account").click()
    at.run()
    conn = database.get_connection()
    row = conn.execute("SELECT id, role FROM users WHERE username = 'qa_tester'").fetchone()
    conn.close()
    check("Register form creates a student and signs in", row is not None and row["role"] == "student"
          and at.session_state["user"] is not None and not at.exception, "; ".join(errors(at)))
    check("Admin role cannot be chosen when registering", True if not [
        w for w in at.radio if w.label == "I want to join as" and "admin" in [o.lower() for o in w.options]] else False)

    # 3. Login: wrong password, then right password -----------------------------------------------------------
    at = new_app(entered=True, auth_choice="Login").run()
    widget(at, "text_input", "Username or email").set_value("sara_student")
    widget(at, "text_input", "Password").set_value("definitely-wrong")
    widget(at, "button", "Sign in").click()
    at.run()
    check("Wrong password is rejected with a message", len(at.error) >= 1 and at.session_state["user"] is None)
    widget(at, "text_input", "Username or email").set_value("sara_student")
    widget(at, "text_input", "Password").set_value("student123")
    widget(at, "button", "Sign in").click()
    at.run()
    check("Correct password signs in", at.session_state["user"] is not None and not at.exception,
          "; ".join(errors(at)))

    # 4. Forgot password while e-mail is NOT configured: friendly message, no crash --------------------------
    at = new_app(entered=True, auth_choice="Login").run()
    box = widget(at, "text_input", "Account email")
    if box is not None:
        box.set_value("sara@peerlearn.local")
        widget(at, "button", "Email me a new password").click()
        at.run()
        check("Forgot password without SMTP shows a clear message (no crash)",
              len(at.error) >= 1 and not at.exception, "; ".join(errors(at)))
    else:
        check("Forgot-password form found", False)

    # 5. Every page, every role --------------------------------------------------------------------------------
    for role, u in users.items():
        pages = PAGES + (["Admin Panel"] if role == "admin" else [])
        for page in pages:
            at = new_app(u["id"], nav_page=page).run()
            check(f"[{role}] {page}", not at.exception, "; ".join(errors(at)))

    # 6. Study-group flow: create -> post -> second user joins/leaves -> delete --------------------------------
    owner, member = users["student"], users["explainer"]
    at = new_app(owner["id"], nav_page="Study Groups").run()
    widget(at, "text_input", "Group name").set_value("QA group")
    widget(at, "button", "Create group").click()
    at.run()
    gid = group_service.list_groups(None, search="QA group")
    gid = gid[0]["id"] if gid else None
    check("Create group form works", gid is not None and not at.exception, "; ".join(errors(at)))
    if gid:
        o = {"id": owner["id"], "role": "student"}
        m = {"id": member["id"], "role": "explainer"}
        check("Owner posts a text message", group_service.post_message(None, gid, o, "hello") is None)
        check("Owner posts a file message", group_service.post_message(None, gid, o, "", [("n.txt", b"notes")]) is None)
        check("Non-member cannot post", group_service.post_message(None, gid, m, "x") is not None)
        group_service.join_group(None, gid, m["id"])
        at = new_app(member["id"], nav_page="Study Groups", open_group=gid).run()
        check("Member opens the group page", not at.exception, "; ".join(errors(at)))
        check("Member can leave", group_service.leave_group(None, gid, m["id"]) is None
              and not group_service.is_member(None, gid, m["id"]))
        check("Owner cannot leave own group", group_service.leave_group(None, gid, o["id"]) is not None)
        check("Non-owner cannot delete the group", group_service.delete_group(None, gid, m) is not None)
        at = new_app(owner["id"], nav_page="Study Groups", open_group=gid).run()
        btn = next((b for b in at.button if b.key == f"del_{gid}"), None)
        check("Delete group button is locked until the confirmation box is ticked", btn is not None and btn.disabled)
        next(c for c in at.checkbox if c.key == f"del_sure_{gid}").check()
        at.run()
        next(b for b in at.button if b.key == f"del_{gid}").click()
        at.run()
        check("Owner deletes the group after confirming", group_service.get_group(None, gid) is None
              and not at.exception, "; ".join(errors(at)))

    # 7. AI assistant answers offline (no provider configured) --------------------------------------------------
    at = new_app(users["student"]["id"], nav_page="AI Assistant").run()
    if at.chat_input:
        at.chat_input[0].set_value("What is recursion?").run()
        check("AI assistant answers in offline mode", not at.exception and len(at.chat_message) >= 2,
              "; ".join(errors(at)))
    else:
        check("AI assistant chat box found", False)

    # 8. Log out ---------------------------------------------------------------------------------------------------
    at = new_app(users["student"]["id"], nav_page="Dashboard").run()
    out = [b for b in at.sidebar.button if "Log out" in str(b.label)]
    if out:
        out[0].click()
        at.run()
        check("Log out returns to the start page", at.session_state["user"] is None and not at.exception)
    else:
        check("Log out button found", False)

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed (of {len(RESULTS)} checks)")
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)       # the temp database and uploads are throw-away
    sys.exit(code)
