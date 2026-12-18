# PeerLearn

PeerLearn is a collaborative learning platform for Computer Science students:
share explanations, publish educational content, discover materials, discuss
with peers, join study groups, and track learning progress.

Built with **Python**, **Streamlit**, **SQLite** (`sqlite3`), **bcrypt**,
**pandas**, and **pytest**.

---

## Feature overview (all eight phases)

| Phase | Features |
|---|---|
| 1. Core platform | Registration/login (bcrypt cost 12), 4 roles with backend-enforced permissions, subject CRUD, explanation publishing with Markdown + code blocks, search/filter, view counting, 1–5 ratings |
| 2. Learning interactions | Threaded comments, like/helpful reactions, bookmarks, personal library, completion tracking, content reporting, tags, related explanations, recently viewed, achievements |
| 3. Study groups | Create/join/leave groups, owner permissions, group discussion, shared resources, announcements (with notifications), scheduled sessions, member management |
| 4. AI assistant | Summarize, simplify, practice questions, MCQ quiz, hints. Optional OpenAI/Anthropic integration; **works fully offline** with a clearly-labeled study toolkit when no key is configured |
| 5. Analytics | Personal activity stats, platform overview, top subjects/authors, charts (pandas), activity log — never invents data |
| 6. Profiles | Custom display name, bio, university, major, interests, skills, icon, public/private visibility, persistent dark mode, contribution stats, secure password change |
| 7. Notifications | In-app notification center, unread badge, per-category preferences, optional SMTP email delivery with explicit user opt-in |
| 8. Administration | User management, role changes, account deletion with cascades, moderation queue (reports), CSV/JSON export, database backup script |

## What's new (faculty edition)

- **Faculty subjects**: the catalog now holds the real curriculum (49 subjects, Levels 1-4, tracks General / AI & Cybersecurity / CS / IS / IT). Edit `curriculum.py` to change it; it syncs automatically on startup and never deletes explanations (old demo subjects are merged into the closest real subject).
- **Arabic / English** with RTL, switchable from the sidebar before and after login; saved per account. Add translations in `ui/i18n.py` (`AR` dictionary, English text is the key).
- **Light / Dark mode** toggle in the sidebar (saved per account) and animated cards, buttons and hero.
- **Study groups**: creating a group opens its live chat (auto-refreshes every 4 seconds); any member can add others by username; Google Meet button + paste-the-link-to-chat; study timer (Pomodoro).
- **GPA calculator** (scale of 4.0): semesters, cumulative GPA, academic warning (1 to 3) for every semester ending under 2.0 with an in-app notification, and a planner showing the GPA needed next semester to reach 2.0. Grade scale lives in `services/gpa_service.py` (`GRADE_POINTS`); change it if your faculty table differs.
- **My study program** (profile): level + track pre-filter the Subjects page and dashboard.

Upgrade note: run `py -m pip install -U -r requirements.txt` (Streamlit 1.46+ is needed). Delete the old `pages/` folder if it still exists; screens live in `peerlearn_pages/`.

## Files and photos (study groups + AI assistant)

**Study groups.** The *Discussion* chat now takes text, photos and any file: pick them with the uploader under the
message box and press Send (text is optional). Images show inline, audio/video play in the chat, everything else
gets a download button. Only group members (and admins) can open the files; outsiders see the names only.
Files are stored in `data/uploads/groups/<id>/` under random names and are deleted with the group. Any type is
accepted except Windows programs/installers (`BLOCKED_EXTENSIONS` in `services/file_service.py`). Limits (25 MB,
5 files per message) are set with `GROUP_MAX_FILE_MB` / `GROUP_MAX_FILES`; the global upload ceiling is
`server.maxUploadSize` in `.streamlit/config.toml`.

**AI assistant.** The chat box has a paperclip: attach files and ask anything about them (summarize, explain,
translate, solve, fix code, make notes...). The chat no longer needs a selected material. Files stay available for
follow-up questions until you press *Remove files* or *Clear chat*, and flashcards/quiz/quick actions can be built
from them too. Reading is done on the server with free libraries, no paid service:

| Type | How it is read |
|---|---|
| Text, code (any language), Markdown, CSV, JSON, XML, HTML, logs, notebooks | decoded as text (UTF-8, UTF-16 or Arabic Windows-1256) |
| PDF (with selectable text), Word `.docx`, PowerPoint `.pptx`, Excel `.xlsx` | text extraction (`pymupdf`, `pypdf`, `openpyxl`) |
| ZIP | file list plus a few small text files |
| Photos (PNG, JPG, GIF, WEBP, BMP) | sent to a vision model: **Gemini** (free key), **Groq** (Llama 4 Scout), or **Ollama** with `ollama pull llava` |
| Scanned PDFs (no text layer) | the first 4 pages are rendered as images for a vision model |
| Old `.doc/.ppt/.xls`, audio, video | not readable; the page says so |

Free tiers have small request limits, so only about `AI_FILE_CHARS` (default 12000) characters of file text and the
last 3 images are sent per question; the page tells the student when a file is longer than that. Without any AI
connected the offline toolkit still searches the text of attached documents. After updating, run
`py -m pip install -U -r requirements.txt` (new: `pymupdf`, `pypdf`, `openpyxl`, `Pillow`).

## Interface & theme

Light and dark mode are driven by one token table (`ui/theme.py`) and a single stylesheet (`ui/theme.css`), so both modes
style every widget identically, including Streamlit's own selects, alerts, tables, charts and code blocks.
The sidebar is a real navigation list with icons; the AI assistant has an animated icon (`ui/ai_icon.py`).
Animations respect `prefers-reduced-motion`. Toggle the mode from the sidebar (saved per account).

## Quick start

### Windows

```bat
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

### Linux / macOS

```bash
python3 -m pip install -r requirements.txt
python3 -m streamlit run app.py
```

The app opens in your browser. The SQLite database is created and migrated in place at `data/peerlearn.db` by default; existing data is preserved. Demo seeding is opt-in (`PEERLEARN_SEED_DEMO=true`) and only occurs when the database is empty. It is disabled by default. For a fresh production database, keep seeding disabled and create the first admin with `python scripts/create_admin.py`.

### Demo accounts (local development only — never reuse these passwords)

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Student | `sara_student` | `student123` |
| Explainer | `omar_explainer` | `explainer123` |
| Advisor | `lina_advisor` | `advisor123` |

For a fresh local demo install, set `PEERLEARN_SEED_DEMO=true` before startup; this creates the demo accounts and sample content. The existing bundled database is preserved for continuity and is a development/demo database—do not use its demo credentials on a public host. For production, point `PEERLEARN_DB_PATH` at a new durable database file, keep demo seeding disabled, then run `python scripts/create_admin.py` once.

## Landing page, sign-in and forgot password

The site opens on an animated landing page (moving cartoon background, animated logo, one big **Start your journey**
button, plus *Sign in* / *Create account*). After logging out you return to it.

**Forgot your password?** (sign-in page) emails a **one-time temporary password** to the account's address. The user signs in
with it (it works once and expires after 30 minutes) and must choose their own password immediately. Design notes:
* The old password keeps working until the temporary one is used, so nobody can lock another person out just by typing their email.
* The answer is the same whether or not the email has an account, so the form cannot be used to find out who is registered.
* Nothing is stored unless the email was really sent; one request per account per 10 minutes.
* It needs SMTP settings (see `.env.example`; Gmail with an App password is free). The Admin panel shows whether
  email is ready and can send a test message to the admin.

## GPA calculator (faculty bylaw)

`services/gpa_service.py` follows the *Faculty of Computers and Information, Damanhour University* credit-hour bylaw (2023), articles 21-25:
the 13-grade 4.0 scale (A+ 4.0 ... D- 1.0, F 0) with the percentage bands, semester GPA over all registered courses, **cumulative GPA over passed
courses only**, retakes counted once with the best grade and capped at B, overall grade (Excellent / Very Good / Good / Pass / Weak / Very Weak),
level by passed hours, the academic warning (not for the first semester) and dismissal after **4 consecutive or 6 separate** warnings.
Please check the two points the bylaw wording leaves open with the faculty: that failed (F) courses are excluded from the CGPA until passed, and that
suspended-enrolment semesters are simply not entered.

## Progress, streaks and the monthly leaderboard

The **Progress** page turns studying into a daily habit:

* **XP** for real learning actions: reading (+2), completing (+10), rating (+3), commenting (+3), asking the AI tutor (+2),
  creating flashcards (+5), finishing a quiz (+5 plus +1 per correct answer). Each action has a daily limit, so points cannot be farmed.
* **Daily productivity**: today's XP as a percentage of a 30 XP goal. **Streak**: consecutive days with at least 5 XP.
  Constants live at the top of `services/study_service.py`.
* **Monthly leaderboard** for all students, or only your department, level or batch (set them in *My Profile*;
  students with a private profile show as anonymous). The overall #1 of each finished month (at least 20 XP) wins that month's
  cartoon avatar (12 characters, `ui/avatars.py`); the current leader wears it with a crown.
* A top bar shows today's date, a live clock (the browser's time zone), your streak and today's productivity.

Streak days use the server's date. The demo data includes sample study history for the demo accounts.
The page background has animated cartoon doodles (`ui/backdrop.py`); they stop for users who prefer reduced motion.

## AI assistant

The **AI Assistant** page offers: summaries / simplify / practice questions (*Study tools*), a streaming
chat **tutor** that answers from the selected material, **flashcards** (flip deck with progress), and a graded
**quiz**. You can study from a published explanation or paste your own notes. Arabic and English are supported
(answers follow the interface language).

With no AI connected, every tool still works through a deterministic offline toolkit, clearly labelled
"Offline study toolkit" (it is text analysis, not a language model). If a connected provider fails (bad key, rate
limit, ...) the page tells you why before falling back.

### Free options (no payment)

| Option | Where it runs | Setup |
|---|---|---|
| **Ollama** | your computer | Install from ollama.com/download, run `ollama pull llama3.2:3b`. **Nothing else**: PeerLearn auto-detects it (or any model you already installed). |
| **Groq** | free cloud tier | Key at console.groq.com/keys, then `AI_PROVIDER=groq` + `GROQ_API_KEY=...` |
| **Google Gemini** | free cloud tier | Key at aistudio.google.com/apikey, then `AI_PROVIDER=gemini` + `GEMINI_API_KEY=...` |
| **OpenRouter** | free `:free` models | Key at openrouter.ai/keys, then `AI_PROVIDER=openrouter` + `OPENROUTER_API_KEY=...` (default model `openrouter/free`) |

Copy `.env.example` to `.env` next to `app.py`. **Edits to `.env` are picked up automatically** (no restart);
the Assistant page has a setup guide, a *Re-check* button and a *Send a test message* button.
Free tiers have per-minute/per-day limits and free model names change over time; override with `AI_MODEL`
if you see "model not found". Paid providers (`openai`, `anthropic`) and any OpenAI-compatible server
(`AI_PROVIDER=custom`, `AI_BASE_URL=...`, e.g. LM Studio) work too.

`AI_PROVIDER` unset means `auto`: a running Ollama first, then any provider whose own key variable is set, then offline.
Keys are read only from the server environment; they are never stored in the database or sent to the browser.
Cloud providers receive the study text you send them; Ollama keeps it on your machine.

## Running the tests

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pytest
```

The test suite runs against temporary SQLite databases — the real data file is
never touched. Coverage includes authentication, all four roles, permissions,
subjects, explanations, comments/replies, reactions, bookmarks, study groups
and their permission rules, AI fallback behavior, analytics calculations,
profiles, notifications, admin operations, and database integrity.

## Database backup and restore

```bash
python3 scripts/backup_db.py                     # create backup in backups/
python3 scripts/backup_db.py restore backups/peerlearn_backup_YYYYMMDD_HHMMSS.db
```

Backups use SQLite's online backup API and are integrity-checked. Restore validates that the input is a PeerLearn database, asks for `YES`, saves a safety copy of the active database, and swaps the restored file into place only after verification. Use the `PEERLEARN_DB_PATH` environment variable to select a persistent-volume path on hosting. Keep data and backups on durable storage: ephemeral container filesystems are not suitable for user data.

## Deployment

**Free and quick (for trying it with friends): Streamlit Community Cloud, step by step in [`DEPLOY.md`](DEPLOY.md).**
Checklist: [`DEPLOY_CHECKLIST.md`](DEPLOY_CHECKLIST.md). Secrets and Gmail: [`STREAMLIT_SECRETS_AND_GMAIL.md`](STREAMLIT_SECRETS_AND_GMAIL.md). Moving data to PostgreSQL: [`DATABASE_MIGRATION.md`](DATABASE_MIGRATION.md).
Settings go into the app's *Secrets* (same names as `.env.example`). Because hosts without a terminal cannot run
`scripts/create_admin.py`, the first administrator can be created at startup from `PEERLEARN_ADMIN_USERNAME`,
`PEERLEARN_ADMIN_EMAIL` and `PEERLEARN_ADMIN_PASSWORD` (only when no admin exists yet; remove the password afterwards).
Streamlit Cloud wipes the SQLite file and uploaded files on every reboot/redeploy, so it is for demos only.

For real, durable use:

1. Host on a machine/VM with Python 3.10+ (or Docker, Hugging Face Spaces ...).
2. Copy the project, create a virtual environment, install `requirements.txt`.
3. Run the Streamlit server: `streamlit run app.py --server.port 8501`.
4. Put a reverse proxy (nginx/caddy) in front for TLS if exposing publicly.
5. Set `PEERLEARN_SEED_DEMO=false`, point `PEERLEARN_DB_PATH` at a new durable database file (not a demo database), and use your host's secret manager for SMTP/AI credentials. Create the first admin with `python scripts/create_admin.py` (or the `PEERLEARN_ADMIN_*` variables). Never expose demo accounts on a public deployment.
6. Keep `.env` out of version control; terminate TLS at a trusted reverse proxy or hosting platform.
7. Schedule regular backups of the database file **and** the `data/uploads/` folder (`python scripts/backup_db.py` covers the database).

## Project structure

```text
PeerLearn/
├── app.py                    # Entry point, theme, navigation
├── database.py               # Connection, schema, in-place migration, bcrypt
├── models.py                 # Data classes
├── requirements.txt         # runtime dependencies (what hosting installs)
├── requirements-dev.txt     # + pytest
├── DEPLOY.md                # step-by-step free hosting guide (Arabic)
├── pytest.ini
├── .env.example              # Configuration template (no real secrets)
├── README.md
├── peerlearn_pages/          # Internal screen modules; avoid Streamlit's reserved pages/ folder
│   ├── landing.py  login.py  register.py  dashboard.py  subjects.py
│   ├── explanations.py       # Browse/read/publish/edit/rate/discuss
│   ├── library.py            # Bookmarks + completions
│   ├── groups.py             # Study groups
│   ├── recommendations.py  assistant.py  analytics.py  progress.py
│   ├── notifications.py  profile.py  admin.py
├── services/                 # All business logic and permission checks
│   ├── auth_service.py       subject_service.py
│   ├── explanation_service.py  rating_service.py
│   ├── interaction_service.py  engagement_service.py
│   ├── discussion_service.py   group_service.py
│   ├── recommendation_service.py  ai_service.py
│   ├── analytics_service.py  profile_service.py
│   ├── notification_service.py  admin_service.py  email_service.py
│   ├── study_service.py  gpa_service.py  file_service.py  file_reader.py
├── utils/                    # security, validators, session/UI helpers
├── scripts/backup_db.py      # Backup/restore tooling
├── scripts/create_admin.py   # Secure first-admin provisioning
├── data/                     # SQLite database (created on first run)
└── tests/                    # pytest suite (temporary databases)
```

## Email setup (password reset and notifications)

Password-reset mail and notification mail share one SMTP configuration: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`,
`SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SECURITY` (`starttls` | `ssl` | `none`). The older `PEERLEARN_SMTP_*` names (including
`PEERLEARN_SMTP_SSL` / `PEERLEARN_SMTP_STARTTLS`) are still accepted. Users must enable email notifications in their own
notification preferences; without SMTP settings the preference is saved but nothing is sent and the in-app inbox keeps working.
Credentials are read only from the server environment (`.env` or hosting secrets) and are never stored in SQLite.

## Security notes

- Passwords hashed with bcrypt (cost 12); never stored or logged in plain text. Emailed reset passwords are one-time, expire after 30 minutes and are stored only as bcrypt hashes.
- Every SQL query is parameterized; search input has LIKE wildcards escaped.
- Foreign keys enforced on every connection; cascading deletes keep data consistent.
- All permission checks (admin-only management, author-only editing, group
  membership, moderation) live in the service layer — UI tampering cannot
  bypass them.
- Public registration can never create an admin; admins cannot delete or
  demote themselves.
- Schema changes run as safe in-place migrations (`ADD COLUMN` only);
  existing data is preserved.
- No secrets in code: configuration comes from deployment environment variables (see `.env.example`).
- Email delivery requires explicit user opt-in and a configured SMTP relay; SMTP failures do not disrupt core learning actions.
- Restore rejects invalid SQLite files and creates a pre-restore safety copy.

## Internationalization

The UI is English with a structure ready for Arabic/RTL: a language helper
and stylesheet hook exist in `utils/helpers.py`.

## Known limitations

- The UI was verified by automated tests, startup checks, and code review;
  this environment has no browser, so a visual click-through on your machine
  is recommended.
- The offline AI toolkit is a deterministic text analyzer, not a language
  model — connect Ollama or a free cloud key for genuine AI output.
- Email delivery is optional and depends on a correctly configured SMTP relay; it is not tested against a real provider in automated tests.
- Scheduled sessions are date/time strings without reminders.
