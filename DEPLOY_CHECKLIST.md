# PeerLearn deployment checklist (simple version)

Rules: nothing here is done for you. **Do not push, deploy or reboot until you have a verified backup and you have
decided it is the right time.** Never paste a password or key into a file that goes to GitHub.

## 0. Safe order
Backup (`py scripts/backup_full.py create`, then `verify`) -> clean the repo (section 1) -> push (only after you approve)
-> create the app and Secrets (section 3) -> migrate the data (`DATABASE_MIGRATION.md`, `--dry-run` first)
-> add `PEERLEARN_REQUIRE_POSTGRES = "true"`.

## 1. Clean the repository (once, on your PC, PowerShell inside the project folder)
These commands only change what Git *tracks*; your files stay on your disk. Run `git status` after each step.

- [ ] Streamlit reads settings only from `.streamlit/config.toml`. If a `config.toml` also sits in the repo root:
      `git rm --cached --ignore-unmatch config.toml` then delete that file.
- [ ] Stop tracking cache files:
      `git ls-files | Where-Object { $_ -match '__pycache__|\.pyc$' } | ForEach-Object { git rm --cached --quiet $_ }`
- [ ] Stop tracking the internal hand-over notes (they name your Supabase project and URLs):
      `git rm --cached --ignore-unmatch HANDOVER_PROMPT.md HANDOVER_STATUS.md`
- [ ] Remove the unused old file if it still exists: `git rm --ignore-unmatch peerlearn_pages/force_password.py`
- [ ] `git status` must NOT list: `.env`, `data/`, any `*.db`, `.streamlit/secrets.toml`, backup `.zip` files.
- [ ] Skim `git diff --staged --stat` before committing. Commit only after you approve it.

## 2. Test on your PC first
- [ ] `py -m pip install -r requirements-dev.txt`
- [ ] `py -m pytest -q`  (expected: all passed; the PostgreSQL tests are skipped unless you set `PEERLEARN_TEST_DATABASE_URL`)
- [ ] `py scripts/qa_smoke.py`  (opens every page as every role on a throw-away database; expected: 0 failed)
- [ ] `py -m streamlit run app.py`, open http://localhost:8501 and click through once.

## 3. Streamlit Community Cloud settings (App > Settings)
- [ ] Repository = your repo, Branch = `main`, Main file path = `app.py`.
- [ ] Python version = 3.12 (this is what the project was tested on).
- [ ] No `packages.txt` is needed (all dependencies install as ready-made wheels).
- [ ] Secrets (TOML, flat keys only, values in double quotes; nested `[tables]` are ignored by the app):

| Secret name | Needed? | Notes |
|---|---|---|
| `DATABASE_URL` | for PostgreSQL | Supabase **Transaction pooler**, port 6543. If the password has `@ # / % : ?` it must be URL-encoded. Leave it out to use SQLite (data is lost on reboot). |
| `PEERLEARN_ADMIN_USERNAME`, `PEERLEARN_ADMIN_EMAIL`, `PEERLEARN_ADMIN_PASSWORD` | first deploy only | Creates the first admin when none exists. Delete the password secret afterwards. |
| `AI_PROVIDER`, `GROQ_API_KEY` | for the AI tutor | Or `GEMINI_API_KEY` / `OPENROUTER_API_KEY`. Without them the offline study toolkit is used. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | for "forgot password" | Gmail needs an App password. Use the admin panel's e-mail test button. |
| `PEERLEARN_REQUIRE_POSTGRES` | recommended | Set `"true"` once `DATABASE_URL` works: the app then refuses to run on the temporary SQLite file. |
| `SMTP_TIMEOUT`, `SMTP_SECURITY` | optional | Defaults are fine for Gmail on port 587. Details: `STREAMLIT_SECRETS_AND_GMAIL.md`. |
| `PEERLEARN_SEED_DEMO` | **never** on a real site | Leave it unset or `"false"`: demo accounts have public passwords. |

- [ ] Secrets are read when the app starts. Saving them may restart the app, so do it only when you are ready.

## 4. After the app is live: 5-minute check (use a test account, not real users' data)
- [ ] Landing page loads, no red error box.
- [ ] Register a test student, log out, log in again.
- [ ] "Forgot password": with SMTP set you get the "on its way" message; without it, a clear "not set up" message.
- [ ] Study Groups: create a group, send a message and a photo, leave/delete (delete asks for a tick first).
- [ ] AI Assistant: ask a question, attach a small text file.
- [ ] Admin panel opens for the admin only.
- [ ] If you see "PeerLearn cannot reach its database": check `DATABASE_URL` and that the Supabase project is not paused.

## 5. Go back if something is wrong
- [ ] Remove the `DATABASE_URL` secret (the app returns to SQLite) or fix the value; keep your backup `.zip` safe.
- [ ] To undo a bad code change: `git revert <commit>` (a new commit that cancels it), then push **only after your approval**.

## Known limits (not bugs)
- Streamlit Cloud's disk is temporary: SQLite data and uploaded files vanish on reboot/redeploy until uploads move to Supabase Storage.
- A paused Supabase project (free plan, after about a week idle) makes the site show the "cannot reach its database" message.
- Keep `streamlit<1.70` in `requirements.txt`: the app still uses `st.components.v1.html`, which newer releases remove.
