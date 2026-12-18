# PeerLearn - safety review (before Stage 3)

Scope: review only. Nothing was pushed, deployed, migrated, or connected to Supabase/production. Every test ran on
temporary SQLite files or on a **throwaway local PostgreSQL 16** in the sandbox (not Supabase).

## 1. Full backup

**How the ZIP is built** (`services/backup_service.py::create_full_backup`, CLI `scripts/backup_full.py`):
1. Opens the live SQLite file **read-only** (`file:...?mode=ro`) and copies it with SQLite's *online backup API* into a
   temporary file. This is a consistent point-in-time snapshot even while the app writes (WAL included).
2. Runs `PRAGMA integrity_check` on the snapshot (aborts if not `ok`).
3. Adds `peerlearn.db` and every file under `<db folder>/uploads/` to the ZIP, computing SHA-256 of each.
4. Writes `MANIFEST.json` (UTC time, row count of every table, size + SHA-256 of the database and every upload).
5. `verify_backup()` re-opens the ZIP: ZIP CRC test, database SHA-256, `integrity_check`, row counts vs manifest, SHA-256 of
   every upload. `restore_to_folder()` verifies first, then unpacks, and **refuses any non-empty folder**.

| Question | Answer (evidence) |
|---|---|
| Complete SQLite database? | Yes: the whole file via the backup API (53 subjects, 63 programs, all 29 tables in the demo run). |
| Password hashes? | Yes. A user logged in with their password on the **restored** copy (bcrypt hash preserved). |
| All uploaded files? | Yes, byte-identical (`tree` hash of restored `uploads/` == original, including a file named in Arabic). |
| Every relevant directory? | The app writes to exactly two places: the DB file (+ `-wal`/`-shm`) and `uploads/` (grep of every `mkdir/write_bytes/open('w')`). Both are covered. `.env`/secrets are deliberately NOT included. |
| Manifest/checksums verified? | Yes: `verify` = OK; tampering with one upload makes it fail (`Checksum mismatch`). |
| Restore into a separate empty folder? | Yes (`/tmp/restore_empty`); rows equal original; restore into the live folder is refused. |
| Original untouched? | The main database file and every upload are **byte-identical** before/after backup + restore. Caveat found and verified: reading a WAL-mode database makes SQLite create `peerlearn.db-wal` (0 bytes) and `peerlearn.db-shm` (32 KB scratch index) if absent; SQLite removes them on the next normal connection. They contain no data. A flaw in my first version (it created an empty `uploads/` folder) was **fixed** and the fix is in the backup-only patch. |
| Consistent under live writes? | Yes: a writer inserted rows during the backup (5 rows, 0 errors); the snapshot passed integrity + verification and its row count was <= the live count. |

**Limits of Streamlit Cloud's temporary filesystem**
- The data lives in the app container's disk (`data/peerlearn.db`, `data/uploads/`). It is **not persistent**: a reboot,
  sleep/wake, or redeploy may reset it. I cannot verify from here whether a `git push` preserves it.
- There is **no shell, SFTP or file browser**, so the only way to get the files out is code running inside the app:
  hence the admin-only "Create full backup" button. Delivering that button needs a push, which is itself the one unavoidable risk.
- The existing admin CSV/JSON exports are partial (no password hashes, group chats, GPA data, explanation text, files).
- Streamlit Cloud has no "download my app's files" feature. A backup must be taken **before** any other change, then
  verified on your computer (`DATA_PRESERVATION.md`).

## 2. Supabase security

**`schema_postgres.sql`: RLS/policies/grants (reviewed line by line)**
- `ENABLE ROW LEVEL SECURITY` on all **29** tables; **0 policies** (default deny for any role subject to RLS).
- New: guarded `REVOKE ALL ... FROM anon, authenticated` on all 29 tables (Supabase grants new tables to these roles by default).
  Tested: with those roles granted everything, the schema run removes every privilege; `SET ROLE anon; SELECT * FROM users`
  raises `InsufficientPrivilege`.
- **RLS alone is NOT the security of this app.** The app connects as the database owner (`postgres`), which bypasses RLS.
  RLS + REVOKE only protect against the *Supabase REST/GraphQL API* and anyone holding the public anon key.
  Per-user access control lives in the Python services (below). `service_role` is a server-side admin key: it is not
  used by the app and must never be added to Secrets, code, or logs.
- The two helper functions (`pl_now`, `pl_now_plus`) are harmless pure functions callable by API roles; not revoked.

**Connection is server-side only.** Streamlit runs all Python on the server; there is no JavaScript client with database
access and no PostgREST/Supabase client library in the app. `DATABASE_URL` is read from environment/Streamlit Secrets in
`database.py` only. `app.py` copies secrets into the server process environment. Grep found **no** place that prints, logs,
or displays `os.environ`, `st.secrets`, the URL, or the password. AI keys are sent in an `Authorization` header (not in URLs),
so request errors cannot leak them.

**Leak hardening added:** (a) `pg_compat.connect` wraps every connection failure in `DatabaseUnavailable` with a fixed message
(no host/user/driver text; chained exception suppressed) and logs only a **redacted** message; tested with a fake password.
(b) `.streamlit/config.toml` now sets `[client] showErrorDetails = "none"` so visitors never see stack traces
(psycopg messages can include SQL and constraint details with user data). **This only takes effect if the file sits at
`.streamlit/config.toml` in the repository; GitHub currently has it at the repo root (wrong place).**

**Authorization model (who may touch which record).** Login keeps the user in `st.session_state` (server-side). Pages pass
`user["id"]`/the user object into services. Services enforce access in code, mostly inside the SQL:
`WHERE id = ? AND user_id = ?` (GPA terms, notifications, bookmarks, completions), role/owner checks with an `actor`
(admin_service, edit/delete explanation, delete comment, reports, subjects), and membership checks for study groups
(non-members cannot read or post; file download requires membership). I scanned every `UPDATE/DELETE ... WHERE id = ?`
and read the high-risk ones; none lets a caller act on another user's row without a check. Public content (published
explanations, subjects, public profiles) is readable by any logged-in user by design.

**Security findings that remain (pre-existing, not caused by the migration; not fixed yet):**
1. **No brute-force protection**: unlimited password attempts; fixing needs a schema change (attempt counter/lockout).
2. **Account enumeration**: login says "No account found" vs "Incorrect password". Use one message.
3. `PEERLEARN_SEED_DEMO` must stay off in production (known demo passwords).
4. Admin bootstrap password stays in Secrets until removed after the first login.
5. Authorization lives only in Python: any future query that forgets a check has no database-level safety net.

## 3. PostgreSQL compatibility (`pg_compat.py`)

An AST scan found **246** SQL statements: `?` placeholders in 212; INSERT 44 (+`RETURNING id` where the table has an
identity id); `INSERT OR IGNORE` 11; `datetime('now')` 6. Statements the layer refuses: **1**
(`backup_service`, which is SQLite-only and blocked on PostgreSQL by design). Dynamically-built fragments (search `LIKE`
clauses, `WHERE` pieces) are not visible to the scan; they are covered by the test-suite running on PostgreSQL.

**Needed manual PostgreSQL work (done):** `analytics_service.activity_last_days` (SQLite date arithmetic) rewritten portably;
7 `GROUP BY` queries now list joined columns; `HAVING xp > 0` -> `HAVING SUM(e.points) > 0`; single-row explanation lookup got
`GROUP BY`; `init_db`/`sync_curriculum` run once per process on PostgreSQL; schema file replaces `executescript`/`_migrate`.

**Silent-behaviour differences found, and what was done:**
| Difference | Status |
|---|---|
| `LIKE` without ESCAPE: PostgreSQL default escape is `\` | **Fixed**: layer adds `ESCAPE ''` (tested: backslash literal, `%`/`_` still wildcards). |
| Text ordering: `en_US.UTF-8` ignores spaces ("Databases" < "Data Structures") | **Found by running the suite on an en_US database; fixed** with `COLLATE "C"` on all 83 text columns; ordering test passes on SQLite and both PostgreSQL collations. |
| Case-insensitive columns | `CITEXT COLLATE "C"` = ASCII-only folding = SQLite `NOCASE`; `ILIKE` folds ASCII only like SQLite `LIKE`. |
| `NUMERIC` (AVG/SUM) arrives as `Decimal` | Loader returns int/float like SQLite. |
| `lastrowid` | Only for tables with an identity id (all 9 uses verified); `None` on a skipped `INSERT OR IGNORE`. |
| `NULL` ordering differs | Checked every `ORDER BY`; none sorts a nullable column. |
| `INSERT OR IGNORE` also swallowed NOT NULL/CHECK violations in SQLite | **Known, accepted**: PostgreSQL ignores only unique conflicts and raises on the rest (stricter, louder). |
| Aggregates without `GROUP BY` returned one NULL row in SQLite | Fixed where used (explanation lookup). |
| SQLite coerces types silently (bool into INTEGER, etc.) | PostgreSQL rejects; whole suite passes, so no current query relies on it. |

**Cursors/rowcount/transactions/pool:** `rowcount` (UPDATE/DELETE/INSERT-IGNORE) matches SQLite (tested). `executemany`
returns a cursor like sqlite3 (fixed). Uncommitted work is discarded on close (tested on both). After an error the service
must `rollback()` (PostgreSQL aborts the transaction; SQLite does not) - tested; services that catch errors should roll back.
Pool: one pool per process, 5 connections, `prepare_threshold=None` (transaction pooler), SSL required for remote hosts,
idle/lifetime limits, liveness check; **no leaks** (40 open/close cycles; 20 threads x 10 inserts, 200 unique ids; after 37 page loads
pool size == available). Closing twice is harmless. A service that forgets `close()` would starve the pool (not detected anywhere today).

**Does the layer silently change query behaviour?** Not for any difference found; every translation is a closed, listed rule,
unknown SQLite syntax raises `UnsupportedSQL`, and parity tests (`tests/test_compat_behaviour.py`) run on both backends.
Residual risk: behaviour I did not think to test, and the first run on real Supabase (different server version, pooler).

## 4. The two local test failures

- **Root cause (reproduced for #2):** `ai_service` re-reads the developer's `.env` on **every** call (even undoing
  `monkeypatch.delenv`) and in `auto` mode probes `localhost:11434` for Ollama. `test_ai_provider_status_safe` therefore
  fails on a PC whose `.env` has e.g. `GROQ_API_KEY=...` or that runs Ollama. Reproduced with fake values in a scratch copy.
- `test_offline_quiz_and_flashcards_are_deterministic_and_valid` fails when an AI backend actually **works** (valid key +
  internet, or an installed Ollama model): the provider is then not "offline". Not reproducible here (no working backend);
  to be confirmed by your run of the diagnostic.
- **Fix (no test deleted or weakened):** `tests/conftest.py` autouse fixture clears AI env vars, neutralises the `.env` reader
  and blocks Ollama for every test; the `.env` parser test is tagged `@pytest.mark.real_env_loader` to keep the real loader.
  With a realistic `.env`, the old setup fails and the new one passes; 67 AI-related tests pass.
- **Windows diagnosis:** `powershell -ExecutionPolicy Bypass -File scripts\diagnose_tests.ps1` prints key NAMES only (values
  hidden), whether Ollama answers, runs the two tests in place and in a clean-room temp copy without `.env`, and gives a verdict.
  It is **not executed on Windows** (no PowerShell in the sandbox). Windows default-encoding was ruled out by emulation.

## Test results (exact)
| Run | Result |
|---|---|
| Full suite, SQLite | **286 passed, 14 skipped** (the skips are the PostgreSQL-only integration file) |
| Full suite, local PostgreSQL 16, `C` collation | **297 passed, 3 skipped** (3 SQLite-only backup tests) |
| Full suite, local PostgreSQL 16, `en_US.UTF-8` (Supabase-like) | **297 passed, 3 skipped** |
| Real Streamlit app on PostgreSQL, student/explainer/admin | 37 page loads, **0 uncaught errors**, pool leak-free |
| Backup-only patch on the ORIGINAL live code | 28 passed (+1 harmless "unknown marker" warning) |
| `scripts/diagnose_tests.ps1` on Windows | **NOT RUN** |
| Anything against Supabase | **BLOCKED BY MISSING CREDENTIALS** |
