# PeerLearn integration report

Worked on a copy of `PeerLearn.rar`. Nothing was pushed, deployed or connected to Supabase. Your `.env` was not opened and is
not in the ZIP. `.venv`, caches and `data/` are not in the ZIP either (they must never go to GitHub).

## What was merged
| Change set found in your folder | State before | Now |
|---|---|---|
| Base: handover + Stage 3 migration script (`scripts/migrate_sqlite_to_postgres.py`, its tests, `DATABASE_MIGRATION.md`) | in the main tree | kept as is |
| `PeerLearn_app_email_changes` (secrets loader, Gmail/SMTP hardening, uniform login error, startup guards, 3 new test files) | **not applied** | applied |
| `PeerLearn-qa-changes` (delete-group confirmation, requirement bounds, `.gitignore`, readiness tests, `qa_smoke.py`, checklist) | **not applied** | applied |
| `backup-only-patch` (for the old live app) | already contained in the main tree | not shipped |

## Conflicts and bugs fixed
1. `app.py`: both sets added a "database unreachable" guard. Kept the stronger one (friendly screen + Try again button, bootstrap admin once per process,
   demo-seed guard, `PEERLEARN_REQUIRE_POSTGRES`); my simpler one was dropped. `ui/i18n.py` merged cleanly (3-way merge, both sets of strings present).
2. `peerlearn_pages/force_password.py` was dead and broken (it called `auth_service.set_new_password`, which does not exist). Removed.
   Also removed leftovers `THEME-INSTALL.txt` and `.gitkeep`.
3. `DEPLOY.md` was out of date (no PostgreSQL, no safe order). Rewritten; `DEPLOY_CHECKLIST.md` and `README.md` updated to match the merged behaviour.
4. `HANDOVER_*.md` (they name your Supabase project and URLs) are left out of the ZIP and ignored by `.gitignore`.

## Test results (exact)
| Run | Result |
|---|---|
| Final tree, SQLite, full suite | PASSED: 348 passed, 28 skipped (skips = PostgreSQL-only tests) |
| Integrated tree, local PostgreSQL 16 `en_US.UTF-8`, full suite except startup tests | PASSED: 363 passed, 7 skipped |
| Integrated tree, local PostgreSQL 16 `C` collation | PASSED: 354 passed, 3 skipped |
| Final tree, PostgreSQL-mode re-run of the PG/migration/auth/groups tests | PASSED: 121 passed, 4 skipped |
| `scripts/qa_smoke.py` (69 checks) | PASSED: 69 of 69 |
| Real Supabase, Streamlit Cloud, Gmail delivery, Windows | NOT RUN / BLOCKED BY MISSING CREDENTIALS (forbidden) |

"PostgreSQL" above is a throw-away local PostgreSQL 16, never Supabase.

## Your data
- Your `data/peerlearn.db` (29 tables, 153 rows: 3 users, 1 group, 3 explanations) and `data/uploads` were never modified: SHA-256 identical before and after.
  The uploads folder contained no files.
- Integrated app on a **copy** of that database: 24 page loads (all roles), 0 errors, 0 rows lost or changed, no schema change needed.
- Migration script on the same copy into a local scratch PostgreSQL: dry run PASSED, real run PASSED (43 foreign keys, 0 violations; 24 sequences OK),
  second run (idempotent) PASSED, and the app on the migrated copy: 24 page loads, 0 errors.

## Decision for you
- `tests/test_auth.py`: two assertions were changed (login must give one message for wrong password and unknown user, to stop account enumeration).

## Still open (needs your decision or schema work)
Email verification and login lockout (need new columns in both schemas), mid-session database drop shows Streamlit's generic error,
`streamlit<1.70` pin must stay, real Gmail/Supabase/Streamlit Cloud checks are yours (see `DEPLOY_CHECKLIST.md`).
