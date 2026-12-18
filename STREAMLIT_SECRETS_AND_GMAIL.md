# Streamlit Cloud Secrets and Gmail: beginner guide

Nothing in this file is a real secret. Replace every `<PLACEHOLDER>` yourself. **Never paste a password, App password or
database URL into a chat, a GitHub file, a screenshot or an issue.** They go only into *Streamlit > Settings > Secrets*
(online) or into your private `.env` file (your computer).

## 1. How the app reads settings

1. Real environment variables win.
2. On Streamlit Cloud, everything in **Settings > Secrets** is copied into environment variables when the app starts
   (`app.py`). Values inside a `[table]` are copied too when the name is UPPER_CASE.
3. Locally, the `.env` file next to `app.py` is read (edits apply without restarting; Secrets need an app restart).

The Secrets box is **TOML**, not `.env`. The difference that bites beginners: **every text value needs quotes**.

| Wrong (`.env` style) | Right (Secrets / TOML) |
|---|---|
| `SMTP_HOST=smtp.gmail.com` | `SMTP_HOST = "smtp.gmail.com"` |
| `DATABASE_URL=postgresql://...` | `DATABASE_URL = "postgresql://..."` |
| `SMTP_PORT=587` | `SMTP_PORT = 587` (a number may stay without quotes) |

If the Secrets text is not valid TOML the app now **stops on purpose** and says so, instead of quietly running on the
temporary SQLite file (which loses data at every restart).

## 2. A complete Secrets example (placeholders only)

```toml
# --- Database (Supabase Transaction Pooler, port 6543) ---
DATABASE_URL = "<paste the pooler connection string here>"
PEERLEARN_REQUIRE_POSTGRES = "true"      # refuse to run on the temporary SQLite file

# --- First administrator (created once if no admin exists; delete the password line after the first login) ---
PEERLEARN_ADMIN_USERNAME = "<admin username>"
PEERLEARN_ADMIN_EMAIL = "<your email>"
PEERLEARN_ADMIN_NAME = "Administrator"
PEERLEARN_ADMIN_PASSWORD = "<a strong password, 8+ characters, letters and numbers>"

# --- Gmail for "Forgot password" and notifications ---
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USER = "<your full Gmail address>"
SMTP_PASSWORD = "<16-character App password>"
SMTP_FROM = "PeerLearn <your full Gmail address>"

# --- AI assistant (optional, free tier) ---
AI_PROVIDER = "groq"
GROQ_API_KEY = "<key from console.groq.com>"
```

Do **not** add `PEERLEARN_SEED_DEMO = "true"` on a real site: demo accounts have public passwords. (On PostgreSQL the app
ignores it anyway, unless `PEERLEARN_ALLOW_DEMO_SEED_ON_POSTGRES` is also set.)

## 3. Gmail, step by step

1. Use a Gmail account you control (a dedicated one such as `peerlearn.app@gmail.com` is best).
2. Turn on **2-Step Verification**: Google Account > Security > 2-Step Verification.
3. Create an **App password**: Google Account > Security > search for "App passwords" > name it "PeerLearn" > copy the
   16 characters. (Your normal Gmail password will **not** work. If "App passwords" is missing, 2-Step Verification is
   off, or the account is a managed work/school account that blocks it.)
4. Put it in `SMTP_PASSWORD`. Spaces are fine, they are ignored for Gmail.
5. Keep `SMTP_USER` = the full address that owns the App password. `SMTP_FROM` should be the same address (Gmail rewrites
   other senders).
6. Port/mode pairs that work: **587 + starttls** (default) or **465 + ssl** (the app switches to SSL by itself when the port
   is 465). Do not mix them.
7. Free Gmail allows roughly 500 messages per day: fine for password resets.

### Test it safely

Log in as admin > **Admin Panel > Email for password reset > Send a test email to my address**. The panel shows one of:

| Code shown | Meaning | Fix |
|---|---|---|
| ready / "Sent to ..." | works | check inbox **and spam** |
| rejected the username or password | wrong user or not an App password | redo step 3, check `SMTP_USER` |
| did not answer in time (timeout) | wrong port/mode or blocked network | use 587 + starttls |
| secure connection failed (tls) | port and mode do not match | see step 6 |
| could not reach the mail server | typo in `SMTP_HOST` or no internet | `smtp.gmail.com` |
| not configured | settings missing/typo, or the Secrets were not restarted | see section 4 |

Passwords and message text are never written to the logs.

## 4. After changing Secrets

After you save Secrets, give the app a minute and reload the page; new values are read when the app (re)starts.
If a new value does not seem to apply, check the spelling first. **Do not click "Reboot app" on a live site that still uses
the temporary SQLite file** (it can erase the data). Once `DATABASE_URL` works, rebooting is safe because data lives in Supabase.

## 5. Quick checks if something looks wrong

* *"The app settings (Secrets) could not be read"*: a value is missing its quotes, or a quote/bracket is unbalanced.
* *"PeerLearn cannot reach its database right now"*: wait a minute and press **Try again**. If it persists, open the
  Supabase dashboard (a free project **pauses after about a week without traffic**: press *Restore*), then look at
  *Manage app > Logs*. The password never appears on screen.
* *"... set to require PostgreSQL, but no working DATABASE_URL"*: the key is missing, misspelled, or in the wrong place.
* The forgot-password page says email is not set up: the `SMTP_HOST` and `SMTP_FROM` (or `SMTP_USER`) values are missing.

## بالعربي باختصار

* مربع الـ Secrets بصيغة **TOML**: كل قيمة نصية لازم بين علامتي تنصيص: `SMTP_HOST = "smtp.gmail.com"`.
* لو النص غلط، التطبيق بيتوقف ويقولك بدل ما يشتغل على قاعدة بيانات مؤقتة وتضيع بيانات المستخدمين.
* Gmail: فعّل التحقق بخطوتين، اعمل **App password** (16 حرف)، حطه في `SMTP_PASSWORD`. الأفضل المنفذ 587 مع starttls.
* جرّب الإرسال من لوحة الأدمن (**Send a test email**) وبص على الـ spam.
* ماتبعتش أي باسورد أو رابط قاعدة بيانات لأي حد في شات أو GitHub.
