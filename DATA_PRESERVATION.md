# Data preservation and backup procedure

**Read this before you push anything, reboot the app, or run any migration.**
Goal: every existing user, record and uploaded file survives the move to Supabase, and you can always go back.

Nothing in this document deletes or changes production data. Nothing here has been run against production.

---

## 0. What is at risk, in plain words

The live site stores everything in two places **inside the Streamlit Cloud container**:

| What | Where (inside the container) |
|---|---|
| Users (with password hashes), subjects, explanations, ratings, comments, groups, messages, GPA data, notifications... | `data/peerlearn.db` (SQLite) |
| Files sent in study groups | `data/uploads/` |

That container's disk is **temporary**. A reboot, a long sleep, or a redeploy *may* reset it. I cannot tell from here whether a `git push` keeps the files (the project's own `DEPLOY.md` assumes it does not). So:

> **Treat every push, "Reboot app" click or dependency change as something that can erase the live data, until a verified backup is on your own computer.**

Do **not** click "Reboot app" and do **not** run `scripts/reset_data.py` against production. (Earlier in our chat I mentioned rebooting to clear a *test* site; that is wrong for a site with real users.)

---

## 1. Step 0 - right now, zero risk (no code change)

Log in to the live site as admin: **Admin Panel -> Data export**

1. Click **Download users CSV** and save the file.
2. Click **Generate JSON** and save the file.
3. Take screenshots of the Admin Panel user list and the dashboard numbers (users, explanations).

**These are partial.** They do *not* contain password hashes, group chats, GPA data, explanation text or files. They are only an emergency record of who exists and how much content there is. The real backup is Step 1.

---

## 2. Step 1 - get a COMPLETE backup out of the live site

The live app has no button for a full backup, and Streamlit Cloud gives no shell access, so a tiny feature must be added: an admin-only **"Create full backup"** button (Admin Panel -> Data export) that downloads one ZIP with the database + every uploaded file + a checksum manifest.

I prepared it as a **separate, minimal patch** (`backup-only-patch/`, 4 files). It:
- only **reads** data (uses SQLite's online backup API; the live database and uploads are not modified),
- does **not** touch `requirements.txt`, `database.py` or anything PostgreSQL-related,
- was tested on top of the exact code that is on GitHub today (28 tests pass; admin page loads; button present).

The unavoidable risk is the push itself (see section 0). To keep it as small as possible:

1. Make sure nobody is mid-way through something important, and do Step 0 first.
2. Copy the 4 patch files into your local clone of the repository (same paths).
3. Check what you are about to push (PowerShell, in the project folder):
   ```powershell
   git status
   git diff --stat
   ```
   Expected: only `peerlearn_pages/admin.py` modified and `services/backup_service.py`, `scripts/backup_full.py`, `tests/test_backup_service.py` added. **If anything else shows up, stop.**
4. **Only after you approve it**, push those files (I will not push for you):
   ```powershell
   git add peerlearn_pages/admin.py services/backup_service.py scripts/backup_full.py tests/test_backup_service.py
   git commit -m "Add admin full backup (database + uploads)"
   git push
   ```
5. Wait for Streamlit to redeploy, log in as admin, and **first check the users and content are still there**.
   - Still there: continue to step 6.
   - Gone: the push wiped the data; use Step 0 files as the emergency record, and tell me. (This is why Step 0 comes first.)
6. **Admin Panel -> Data export -> Create full backup**, wait for the green "Backup verified" message, click **Download backup ZIP**.

---

## 3. Step 2 - prove the backup is good (on your computer)

Put the ZIP somewhere safe (for example `C:\PeerLearnBackups\`), then in PowerShell from the project folder:

```powershell
py scripts/backup_full.py verify C:\PeerLearnBackups\peerlearn_full_backup_YYYYMMDD_HHMMSS.zip
```
You should see `OK`, the number of rows per table, and the number of files. Then restore it into a **new empty folder** and open it with the app:

```powershell
py scripts/backup_full.py restore C:\PeerLearnBackups\peerlearn_full_backup_YYYYMMDD_HHMMSS.zip C:\PeerLearnRestore
$env:PEERLEARN_DB_PATH = "C:\PeerLearnRestore\peerlearn.db"
py -m streamlit run app.py
```
Log in with a real user's own password: if it works, password hashes and accounts came through. Open a study group with a file and download the file.

What the ZIP contains:

| Item | Contents |
|---|---|
| `peerlearn.db` | **Users** (username, email, role, bcrypt hash), every record, group chats, GPA data, everything |
| `uploads/groups/<id>/...` | **Uploaded files** (stored names, exactly as the database refers to them) |
| `MANIFEST.json` | Row count of every table and SHA-256 of every file, used by `verify` |

---

## 4. Keep the backup safe

- Keep **3 copies**: your PC, a cloud drive you trust, and a USB drive / second device.
- The ZIP contains **emails and password hashes of every user**: treat it like a password. **Never commit it to GitHub** (the repository is public; `.gitignore` now blocks `*.db` and `peerlearn_full_backup_*.zip`).
- Do not delete the backup after migrating. Keep it until Supabase has run correctly for a few weeks.

---

## 5. How the later migration protects the data (design rules)

These are built into the migration script that comes next; I will not run it against Supabase or production until you say so.

1. It reads **your restored copy** of the backup, never the live site.
2. Supabase only ever receives a **copy**. The old SQLite data is never modified or deleted.
3. It copies tables in foreign-key order, keeps every `id`, can be re-run safely (`ON CONFLICT DO NOTHING`), then compares row counts table by table and reports any difference.
4. Uploaded files are copied to a private Supabase Storage bucket by a separate step, and are verified by checksum.
5. You test the new site on a **separate, new Streamlit app** (or locally) first. The old app stays untouched until the new one is proven.

**Rollback**: while the old app still runs, rolling back = remove the `DATABASE_URL` secret (the app returns to SQLite) or simply keep using the old app. If the container disk was reset meanwhile, restore from your ZIP (section 3 shows how).

---

## 6. After moving to Supabase

- Supabase's **free plan does not include downloadable automatic backups** (check your dashboard; paid plans do). So make your own regularly with `pg_dump` using the **Session pooler** connection string (port 5432), because the Transaction Pooler (port 6543) is not meant for `pg_dump`. Store the dump next to your SQLite backups. I will add a ready-made script and instructions in `DATABASE_MIGRATION.md`.
- Supabase free projects pause after about a week with no activity; open the site regularly or upgrade.
- **Latency:** Streamlit Community Cloud runs in the US and your database is in London, so each query costs round-trip time. The code runs schema creation and curriculum sync only once per process to limit this, but pages with many queries will feel slower than SQLite did. This cannot be changed after the project is created; mention it if you find the site sluggish.

---

## 7. Checklist before ANY production change

- [ ] Step 0 files (CSV, JSON, screenshots) saved.
- [ ] Full backup ZIP downloaded.
- [ ] `verify` printed `OK` and row counts look right (users, explanations, groups...).
- [ ] Restored copy opened locally; a real user could log in; a file downloaded.
- [ ] 3 copies stored; none in GitHub.
- [ ] You told me explicitly: "approved: push" / "approved: migrate".
