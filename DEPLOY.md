# نشر PeerLearn (Streamlit Community Cloud)

> الخطوات التفصيلية في [`DEPLOY_CHECKLIST.md`](DEPLOY_CHECKLIST.md). إعداد الـ Secrets والإيميل في
> [`STREAMLIT_SECRETS_AND_GMAIL.md`](STREAMLIT_SECRETS_AND_GMAIL.md). نقل البيانات من SQLite إلى Supabase في
> [`DATABASE_MIGRATION.md`](DATABASE_MIGRATION.md). النسخ الاحتياطي في [`DATA_PRESERVATION.md`](DATA_PRESERVATION.md).

## الترتيب الآمن (لا تغيّره)
1. **خُد نسخة احتياطية كاملة وتأكد منها** (`py scripts/backup_full.py create` ثم `verify`) قبل أي رفع أو نقل.
2. نظّف الريبو على GitHub (قسم 1 في `DEPLOY_CHECKLIST.md`) وارفع الكود **بعد موافقتك**.
3. أنشئ التطبيق من https://share.streamlit.io : الريبو، الفرع `main`، الملف `app.py`، وPython 3.12.
4. حط الإعدادات في **Secrets** بصيغة TOML (القيم بين علامات تنصيص، أسماء بدون جداول).
5. انقل البيانات القديمة لـ PostgreSQL بالسكريبت `scripts/migrate_sqlite_to_postgres.py` (جرّب `--dry-run` أولاً).
6. بعد ما `DATABASE_URL` يشتغل، أضف `PEERLEARN_REQUIRE_POSTGRES = "true"` عشان التطبيق يرفض يشتغل على SQLite المؤقت.

## تنبيهات
- بدون `DATABASE_URL` التطبيق بيشتغل على SQLite داخل `data/`، وده **بيتمسح** عند أي ريبوت أو إعادة نشر على Streamlit Cloud.
- لا تفعّل `PEERLEARN_SEED_DEMO` على موقع حقيقي (كلمات سر حسابات التجربة معروفة). على PostgreSQL التطبيق بيتجاهله أصلاً.
- ملف `.env` و`data/` ممنوع يترفعوا على GitHub (موجودين في `.gitignore`).
- مساعد الذكاء الاصطناعي بـ Ollama بيشتغل على جهازك فقط. على الاستضافة استخدم Groq أو Gemini أو OpenRouter.

## تشغيل محلي
```bash
py -m pip install -r requirements.txt
py -m streamlit run app.py
```
للاختبارات: `py -m pip install -r requirements-dev.txt` ثم `py -m pytest`، ولفحص كل الصفحات: `py scripts/qa_smoke.py`.
