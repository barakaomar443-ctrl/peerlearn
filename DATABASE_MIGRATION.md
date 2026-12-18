# Moving your data from SQLite to Supabase (PostgreSQL)

Script: `scripts/migrate_sqlite_to_postgres.py`. It **copies** every table (all 29), keeping every id, every empty value and every date.
It never changes or deletes your old data.

> **Do not run the real migration until you have said "approved: migrate" to your assistant** and you have a **verified full backup**
> on your own computer (`DATA_PRESERVATION.md`). A dry run is safe and writes nothing (see step 4).

## 0. What this script does and does not do

| It does | It does not |
|---|---|
| Reads a **restored copy** of your backup (never the live file) | Copy uploaded files (group attachments). Those need Stage 4 (Supabase Storage). Keep your backup's `uploads` folder |
| Creates the empty PostgreSQL tables (the same `schema_postgres.sql` the app uses) | Start the app or run `sync_curriculum` (do that **after** the copy) |
| Copies rows with their original ids; a second run never duplicates anything | Print your password, `DATABASE_URL` or any row contents |
| Checks counts, every row, foreign keys and id counters, then prints PASS or FAIL | Ever delete anything in Supabase |

## 1. Prepare (once)

1. Take and verify the full backup (`DATA_PRESERVATION.md`), then restore it into a **new empty folder** (never the live one):
   ```powershell
   py scripts/backup_full.py verify C:\PeerLearnBackups\peerlearn_full_backup_YYYYMMDD_HHMMSS.zip
   py scripts/backup_full.py restore C:\PeerLearnBackups\peerlearn_full_backup_YYYYMMDD_HHMMSS.zip C:\PeerLearnRestored
   ```
   The file to migrate is `C:\PeerLearnRestored\peerlearn.db`.
2. Put the database address in your **local** `.env` file (this file is never uploaded to GitHub). Example **shape** (replace the two
   `<...>` parts yourself; if the password has symbols such as `@ # / %` they must be URL-encoded):
   ```
   DATABASE_URL=postgresql://postgres.<project-ref>:<YOUR-PASSWORD>@aws-1-eu-west-2.pooler.supabase.com:6543/postgres
   ```
   Never paste this line into a chat, a screenshot or a file you share.
3. Install the requirements: `py -m pip install -r requirements.txt`.

## 2. Important order

1. **Empty database first.** Do **not** start the app against the new Supabase database before the copy. On start-up the app creates
   the subjects by name, which would give them new ids and break the copy of your old data.
2. Copy the data (this script). 3. Only then start the app.

## 3. Check the safety refusals (optional, 10 seconds)

```powershell
py scripts/migrate_sqlite_to_postgres.py --source C:\PeerLearnRestored\peerlearn.db
```
It must print `RESULT: REFUSED`, because the real run needs `--yes-i-have-a-verified-backup`. Nothing is changed.

## 4. Dry run (safe: everything is rolled back)

```powershell
py scripts/migrate_sqlite_to_postgres.py --source C:\PeerLearnRestored\peerlearn.db --dry-run
```
It does the **whole** migration inside one transaction and then cancels it, so Supabase is left exactly as it was.
Look for `RESULT: PASS (dry run, nothing was written)`. A dry run still opens a connection to the database in `DATABASE_URL`.
If it says `FAIL`, read the `PROBLEM:` lines. Nothing was written.

## 5. The real run (only after "approved: migrate")

```powershell
py scripts/migrate_sqlite_to_postgres.py --source C:\PeerLearnRestored\peerlearn.db --yes-i-have-a-verified-backup --report migration_report.json
```
It prints one line per table (`source`, `inserted`, `skipped`, `failed`, `dest`, checksum). At the end you want:

- every table `OK`, `Source file unchanged : YES`, `Check foreign_keys ... 0 violated`, `Check sequences ... 0 problems`, **`RESULT: PASS`**.

`migration_report.json` contains counts and ids only (no passwords, no emails, no messages).

| Exit code | Meaning |
|---|---|
| 0 | PASS: everything copied and verified |
| 1 | A data problem or a failed check (the `PROBLEM:` lines say which table and row id) |
| 2 | Refused for safety (live file as source, missing backup flag, target not empty, `DATABASE_URL` missing) |
| 3 | Could not connect to the database (wrong URL/password, project paused, no internet) |

## 6. If it stops half-way

Power cut, closed window, network drop: the tables already finished stay (each table is committed on its own). Run the same command again
with `--resume` added. Rows that are already there are skipped, never duplicated, and the final verification compares **every row**:

```powershell
py scripts/migrate_sqlite_to_postgres.py --source C:\PeerLearnRestored\peerlearn.db --yes-i-have-a-verified-backup --resume
```
Without `--resume` the script refuses a database that already holds data.

## 7. Messages you may see

| Message | What to do |
|---|---|
| `Refusing to read the live database file` | Restore the backup into a new folder and use that file |
| `... failed SQLite's integrity_check ...` | The backup copy is damaged or holds rows that break the table rules. Do not edit it. Tell your assistant |
| `orphan row(s) in the source` | Some rows point to something that no longer exists. Skipping them would lose data, so decide with your assistant |
| `contains a NUL character` | Rare. Re-run with `--strip-nul` to remove those characters (this changes those texts) |
| `Table 'x': N row(s) could not be copied` + `FAILURE x row [id] column ...: reason` | That table was rolled back. The reason is a code (`not_an_integer`, `constraint=...`). Tell your assistant the row id |
| `The target database already contains data` | Use `--resume` only if an earlier run was interrupted; otherwise use an empty database |
| `row contents differ` | A row with the same id but different content already exists in the target. Stop and ask |

## 8. After a PASS

1. Add `DATABASE_URL` to your local `.env`, start the app on your computer (`py -m streamlit run app.py`) and check: log in with a real
   account, open Explanations, Groups, GPA, Admin. **Group attachments will not open yet (Stage 4).**
2. Only when you are happy, and after "approved: deploy", add `DATABASE_URL` to the Streamlit Cloud **Secrets** (never to GitHub).

## 9. Going back (rollback)

- Your old SQLite file and your backup ZIP were never changed. Keep them.
- To go back to SQLite, remove the `DATABASE_URL` secret / line; the app then uses SQLite again.
- To repeat the migration from zero, the simplest clean way is a **new empty Supabase project** (free). Do not delete tables in the
  Supabase dashboard unless you are completely sure which database you are in.

## 10. Extra safety copy of Supabase itself (optional)

After a successful migration you can also dump Supabase with `pg_dump` through the **Session pooler** (port `5432`, same host and user as above).
The Transaction pooler (6543) is not suitable for `pg_dump`. This needs the PostgreSQL client tools on your PC and a client version at least as
new as the server. **This command was not run or verified here.**
```powershell
pg_dump "postgresql://postgres.<project-ref>:<YOUR-PASSWORD>@aws-1-eu-west-2.pooler.supabase.com:5432/postgres" -Fc -f peerlearn_after_migration.dump
```

## 11. What was tested (local throwaway PostgreSQL only; Supabase: BLOCKED BY MISSING CREDENTIALS)

24 tests in `tests/test_migration_sqlite_to_postgres.py` (10 need no database; 14 need PostgreSQL and are skipped without
`PEERLEARN_TEST_DATABASE_URL`): full copy of all 29 tables with ids/NULLs/Arabic/emoji/floats; reply-before-parent ordering; id counters
continue after the highest id; a migrated password hash logs in through the app; dry run leaves nothing behind; running twice is refused,
`--resume` is idempotent; an interrupted run resumes; all-or-nothing mode; a row rejected by PostgreSQL is reported by id and its table is
rolled back without leaking data; text in an integer column; a conflicting row is caught by the checksum; NUL characters; an un-merged
`-wal` file is included and the source folder stays byte-identical; the password never appears in output; the live file is refused;
the test-suite cannot migrate into a non-local database.
Not tested: Supabase itself, a slow internet link (a local run copies 30,000 rows in about 2 seconds; a remote link will be slower), Windows.
