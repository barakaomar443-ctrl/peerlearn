# نشر PeerLearn مجاناً (Streamlit Community Cloud)

## 1) ارفع المشروع على GitHub
- اعمل Repository جديد (خاص أو عام) وارفع محتوى مجلد `PeerLearn` (الملف `app.py` لازم يكون في الجذر).
- **لا ترفع** `.env` ولا مجلد `data/` ولا `.venv/` (موجودين في `.gitignore` بالفعل).

## 2) أنشئ التطبيق
1. ادخل على https://share.streamlit.io وسجّل بحساب GitHub.
2. اضغط **Create app** واختر الريبو، الفرع `main`، والملف الرئيسي `app.py`.
3. من **Advanced settings** اختر Python 3.11 (أو 3.12).
4. من **Secrets** الصق الإعدادات بصيغة TOML (القيم بين علامات تنصيص). أقل إعدادات مطلوبة:

```toml
# أول مدير للمنصة (بيتعمل تلقائياً مرة واحدة لو مفيش أدمن). احذف السطر الأخير بعد أول دخول.
PEERLEARN_ADMIN_USERNAME = "admin"
PEERLEARN_ADMIN_EMAIL = "you@example.com"
PEERLEARN_ADMIN_NAME = "Administrator"
PEERLEARN_ADMIN_PASSWORD = "اختار-كلمة-سر-قوية-8-حروف-فيها-حروف-وأرقام"

# مساعد الذكاء الاصطناعي (Groq مجاني): المفتاح من https://console.groq.com/keys
AI_PROVIDER = "groq"
GROQ_API_KEY = "gsk_..."

# إيميل "نسيت كلمة المرور" والإشعارات (Gmail + App password)
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = "587"
SMTP_USER = "you@gmail.com"
SMTP_PASSWORD = "app-password-من-جوجل"
SMTP_FROM = "PeerLearn <you@gmail.com>"
```

5. اضغط **Deploy** وانسخ اللينك.

> الأسماء القديمة `AI_API_KEY` و`PEERLEARN_SMTP_*` لسه شغالة لو كنت مستخدمها قبل كده.
> **لا تفعّل** `PEERLEARN_SEED_DEMO` على موقع حقيقي: حسابات التجربة كلمات سرها معروفة (موجودة في README).

## 3) تنبيهات مهمة قبل ما تعتمد عليه
- قاعدة SQLite والملفات المرفوعة (في `data/`) على Streamlit Cloud **بتتمسح** عند أي ريبوت أو إعادة نشر،
  والتطبيق بينام بعد فترة بدون زيارات. مناسب للتجربة مع الأصحاب وعرض المشروع.
- للاستمرارية الدائمة: شغّل التطبيق على سيرفر/VM أو Docker وحط `PEERLEARN_DB_PATH` على قرص دائم، وجدول نسخ احتياطي
  بـ `python scripts/backup_db.py`.
- مساعد الذكاء الاصطناعي بـ Ollama بيشتغل على جهازك فقط. على الاستضافة استخدم Groq أو Gemini أو OpenRouter.
- لو الإيميل مش متظبط، "نسيت كلمة المرور" بتعرض رسالة واضحة، وصفحة الأدمن فيها زر لتجربة الإرسال.

## 4) تشغيل محلي
```bash
py -m pip install -r requirements.txt     # ويندوز
py -m streamlit run app.py
```
للاختبارات: `py -m pip install -r requirements-dev.txt` ثم `py -m pytest`.
