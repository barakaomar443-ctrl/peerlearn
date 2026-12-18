"""
Arabic / English support for PeerLearn.

English text is the key. `t("Some text")` returns the Arabic version when the
active language is Arabic, and the English text otherwise (or when no
translation exists), so a missing entry can never break a page.

`install_auto_translate()` also wraps the common Streamlit widgets so older
pages are translated without editing every call.
"""

import re

import streamlit as st

LANG_KEY = "ui_lang"
LANGUAGES = {"en": "English", "ar": "العربية"}

AR = {
    # ---- navigation / shell ----
    "Learn together. Explain it once, help everyone.": "نتعلم مع بعض. اشرح مرة، وساعد الجميع.",
    "Dashboard": "الرئيسية", "Explanations": "الشروحات", "Subjects": "المواد",
    "My Library": "مكتبتي", "Study Groups": "مجموعات المذاكرة",
    "Recommendations": "ترشيحات لك", "AI Assistant": "المساعد الذكي",
    "Analytics": "الإحصائيات", "Notifications": "الإشعارات", "My Profile": "ملفي الشخصي",
    "Admin Panel": "لوحة الإدارة", "GPA Calculator": "حاسبة المعدل التراكمي",
    "Login": "تسجيل الدخول", "Register": "إنشاء حساب", "Log out": "تسجيل الخروج",
    "Language": "اللغة", "Dark mode": "الوضع الداكن",
    # ---- auth ----
    "## Welcome back": "## أهلاً بعودتك",
    "Sign in to continue learning with your peers.": "سجّل دخولك وكمّل مذاكرتك مع زمايلك.",
    "You are already logged in.": "أنت مسجّل دخول بالفعل.",
    "Username or email": "اسم المستخدم أو البريد الإلكتروني",
    "Password": "كلمة المرور", "Sign in": "دخول",
    "## Create your account": "## إنشاء حساب جديد",
    "Join PeerLearn and start learning together.": "انضم إلى PeerLearn وابدأ المذاكرة مع زمايلك.",
    "Full name": "الاسم بالكامل", "Username": "اسم المستخدم", "Email": "البريد الإلكتروني",
    "I want to join as": "عاوز أنضم كـ", "Create account": "إنشاء الحساب",
    "Confirm password": "تأكيد كلمة المرور",
    "Passwords do not match. Please try again.": "كلمتا المرور غير متطابقتين. حاول مرة أخرى.",
    # ---- dashboard ----
    "Search explanations": "ابحث في الشروحات", "Recently published": "أحدث الشروحات",
    "Available subjects": "المواد المتاحة", "Total views": "إجمالي المشاهدات",
    "No explanations have been published yet. Be the first to share one!": "لم يُنشر أي شرح بعد. كن أول من يشارك!",
    "No subjects available yet.": "لا توجد مواد متاحة بعد.",
    # ---- subjects ----
    "## Subjects": "## المواد", "Browse the learning catalog.": "تصفّح مواد الكلية حسب المستوى والتخصص.",
    "Filter by category": "تصفية حسب الفئة", "No subjects in this category yet.": "لا توجد مواد في هذه الفئة.",
    "Manage subjects (admin)": "إدارة المواد (للإدارة)", "Create": "إنشاء", "Edit": "تعديل",
    "Subject name": "اسم المادة", "Create subject": "إنشاء مادة", "Nothing to edit yet.": "لا يوجد شيء للتعديل.",
    "Nothing to delete yet.": "لا يوجد شيء للحذف.", "Subject to delete": "المادة المراد حذفها",
    "Deleting a subject also deletes its explanations and ratings.": "حذف المادة يحذف شروحاتها وتقييماتها أيضاً.",
    "Delete subject": "حذف المادة", "Name": "الاسم", "Category": "الفئة", "Subject": "المادة",
    "Level": "المستوى", "Track": "التخصص", "All levels": "كل المستويات", "All tracks": "كل التخصصات",
    "Level 1": "المستوى الأول", "Level 2": "المستوى الثاني", "Level 3": "المستوى الثالث", "Level 4": "المستوى الرابع",
    "General": "عام", "AI & Cybersecurity": "الذكاء الاصطناعي والأمن السيبراني",
    "Computer Science": "علوم الحاسب", "Information Systems": "نظم المعلومات",
    "Information Technology": "تكنولوجيا المعلومات",
    "Search subjects": "ابحث عن مادة", "subjects": "مادة", "No subjects match.": "لا توجد مواد مطابقة.",
    # ---- explanations / library / recs ----
    "Browse explanations": "تصفّح الشروحات", "Your rating": "تقييمك", "Manage": "إدارة", "Search": "بحث",
    "No explanations match your search. Try different keywords, or clear the filters.": "لا توجد شروحات مطابقة. جرّب كلمات أخرى أو امسح الفلاتر.",
    "No subjects exist yet. An admin must create one first.": "لا توجد مواد بعد. على المشرف إضافة مادة أولاً.",
    "Title": "العنوان", "Short description": "وصف مختصر", "Content (Markdown)": "المحتوى (Markdown)",
    "Publish": "نشر", "This explanation is no longer available.": "هذا الشرح لم يعد متاحاً.", "Close": "إغلاق",
    "This is your explanation — ratings from your peers appear here.": "هذا شرحك — تقييمات زمايلك بتظهر هنا.",
    "Report": "إبلاغ", "Add a comment": "أضف تعليقاً", "Comment": "تعليق",
    "No comments yet. Start the discussion!": "لا توجد تعليقات بعد. ابدأ النقاش!",
    "Related explanations": "شروحات ذات صلة", "Deleting cannot be undone.": "لا يمكن التراجع عن الحذف.",
    "Delete explanation": "حذف الشرح", "Publish a new explanation": "انشر شرحاً جديداً",
    "Why are you reporting this?": "لماذا تبلّغ عن هذا الشرح؟", "Details (optional)": "تفاصيل (اختياري)",
    "Submit report": "إرسال البلاغ", "Edit explanation": "تعديل الشرح", "Read": "قراءة",
    "Explanation published!": "تم نشر الشرح!", "Reply": "رد", "Open": "فتح", "Save changes": "حفظ التعديلات",
    "Explanation deleted.": "تم حذف الشرح.", "Report submitted. Our moderators will review it.": "تم إرسال البلاغ وسيراجعه المشرفون.",
    "Your reply": "ردك", "Send reply": "إرسال الرد", "Changes saved.": "تم حفظ التعديلات.",
    "## My library": "## مكتبتي", "Explanations you saved and completed.": "الشروحات التي حفظتها وأكملتها.",
    "Saved explanations": "الشروحات المحفوظة", "Saved": "محفوظ", "Unsave": "إلغاء الحفظ",
    "No saved explanations yet. Open any explanation and press 'Save' to add it to your library.": "لا توجد شروحات محفوظة. افتح أي شرح واضغط «حفظ» لإضافته لمكتبتك.",
    "## Recommended for you": "## ترشيحات لك", "Based on the subjects you complete, ratings, and popularity.": "بناءً على المواد التي تكملها وتقييماتك وشعبية الشروحات.",
    "Trending now": "الأكثر رواجاً الآن", "Nothing trending yet.": "لا يوجد شيء رائج بعد.",
    "No personalized recommendations yet. Complete or rate a few explanations and recommendations will appear here.": "لا توجد ترشيحات بعد. أكمل أو قيّم بعض الشروحات وستظهر الترشيحات هنا.",
    # ---- AI assistant ----
    "## AI learning assistant": "## المساعد الذكي للمذاكرة", "Choose an explanation to study": "اختر شرحاً للمذاكرة",
    "Load explanation": "تحميل الشرح", "What do you want to do?": "عاوز تعمل إيه؟", "Generate": "إنشاء",
    "No explanations available yet. Publish one first.": "لا توجد شروحات بعد. انشر شرحاً أولاً.",
    "Load an explanation to start studying.": "حمّل شرحاً لتبدأ المذاكرة.",
    # ---- analytics ----
    "## Analytics": "## الإحصائيات", "Platform activity and learning statistics.": "نشاط المنصة وإحصاءات التعلّم.",
    "Your activity": "نشاطك", "Platform overview": "نظرة عامة على المنصة", "Completed": "المكتمل", "Bookmarks": "المحفوظات",
    "Ratings given": "التقييمات التي أعطيتها", "Comments": "التعليقات", "Top subjects": "أكثر المواد نشاطاً",
    "Top authors": "أفضل الكتّاب", "Explanations authored": "الشروحات المنشورة", "Views received": "المشاهدات المستلمة",
    "Average rating received": "متوسط التقييم المستلم", "No data yet.": "لا توجد بيانات بعد.", "No rated explanations yet.": "لا توجد شروحات مقيّمة بعد.",
    # ---- notifications ----
    "## Notifications": "## الإشعارات", "Mark all as read": "تحديد الكل كمقروء", "Mark read": "تحديد كمقروء",
    "No notifications yet. Choose the categories you want to receive above.": "لا توجد إشعارات بعد. اختر الفئات التي تريد استقبالها بالأعلى.",
    "Notification preferences": "تفضيلات الإشعارات", "Save preferences": "حفظ التفضيلات",
    "Notification preferences saved.": "تم حفظ تفضيلات الإشعارات.",
    "Ratings on my explanations": "تقييمات شروحاتي", "Comments on my explanations": "تعليقات على شروحاتي",
    "Replies to my comments": "ردود على تعليقاتي", "Study group announcements": "إعلانات مجموعات المذاكرة",
    "Email me these notifications (optional)": "أرسل لي هذه الإشعارات بالبريد (اختياري)",
    "Email delivery is configured. Messages are sent only when you opt in.": "إرسال البريد مفعّل. لا تُرسل الرسائل إلا بموافقتك.",
    "Email opt-in is saved, but delivery remains off until the deployment administrator configures SMTP.": "تم حفظ موافقتك على البريد، لكن الإرسال متوقف حتى يضبط المسؤول إعدادات SMTP.",
    # ---- profile ----
    "Contributions": "المساهمات", "Published explanations": "الشروحات المنشورة", "Customize your profile": "خصّص ملفك الشخصي",
    "Profile not found.": "الملف الشخصي غير موجود.", "This member has chosen to keep their profile private.": "هذا العضو جعل ملفه الشخصي خاصاً.",
    "Save profile settings": "حفظ إعدادات الملف", "Change password": "تغيير كلمة المرور", "Display name": "الاسم المعروض",
    "Profile icon": "أيقونة الملف", "University": "الجامعة", "Major / program": "التخصص / البرنامج", "About me": "نبذة عني",
    "Learning interests": "اهتماماتي", "Skills": "مهاراتي", "Make my profile visible to other members": "اجعل ملفي ظاهراً للأعضاء",
    "Use dark mode": "استخدم الوضع الداكن", "Current password": "كلمة المرور الحالية", "New password": "كلمة المرور الجديدة",
    "Confirm new password": "تأكيد كلمة المرور الجديدة", "Profile saved. Your theme updates now.": "تم حفظ الملف. يتغيّر المظهر الآن.",
    "New passwords do not match.": "كلمتا المرور الجديدتان غير متطابقتين.", "Password changed successfully.": "تم تغيير كلمة المرور بنجاح.",
    "My study program": "برنامجي الدراسي", "Save study program": "حفظ البرنامج الدراسي", "Study program saved.": "تم حفظ البرنامج الدراسي.",
    # ---- admin ----
    "## Admin panel": "## لوحة الإدارة", "Platform overview, user management, and content moderation.": "نظرة عامة وإدارة المستخدمين ومراجعة المحتوى.",
    "User management": "إدارة المستخدمين", "Content moderation": "مراجعة المحتوى", "Data export": "تصدير البيانات",
    "You do not have permission to view the admin panel.": "ليس لديك صلاحية لعرض لوحة الإدارة.", "Search users": "ابحث عن مستخدم",
    "Export users (CSV)": "تصدير المستخدمين (CSV)", "All user records with contribution counts.": "كل سجلات المستخدمين مع عدد مساهماتهم.",
    "Download users CSV": "تحميل ملف المستخدمين CSV", "Export platform snapshot (JSON)": "تصدير نسخة من المنصة (JSON)",
    "Complete snapshot of subjects, explanations, ratings, and comments.": "نسخة كاملة من المواد والشروحات والتقييمات والتعليقات.",
    "Generate JSON": "إنشاء JSON", "No users match your search.": "لا يوجد مستخدمون مطابقون.", "Change a user's role": "تغيير دور مستخدم",
    "Delete a user": "حذف مستخدم", "Deleting a user removes all their explanations, comments, and ratings. This cannot be undone.": "حذف المستخدم يحذف شروحاته وتعليقاته وتقييماته ولا يمكن التراجع.",
    "No explanations published yet.": "لا توجد شروحات منشورة بعد.", "User to delete": "المستخدم المراد حذفه", "Delete user": "حذف المستخدم",
    "No users to export.": "لا يوجد مستخدمون للتصدير.", "No other users to manage.": "لا يوجد مستخدمون آخرون.", "User": "المستخدم",
    "New role": "الدور الجديد", "Update role": "تحديث الدور", "Delete": "حذف",
    # ---- groups ----
    "## Study groups": "## مجموعات المذاكرة", "Learn together: discussions, shared resources, and sessions.": "ذاكروا مع بعض: شات، مصادر مشتركة، وجلسات مذاكرة.",
    "+ Create": "+ إنشاء", "Search groups": "ابحث عن مجموعة", "Discussion": "الشات", "Resources": "المصادر",
    "Sessions": "الجلسات", "Members": "الأعضاء", "No groups found. Create the first one!": "لا توجد مجموعات. أنشئ أول مجموعة!",
    "You haven't joined any groups yet. Browse groups to find one.": "لم تنضم لأي مجموعة بعد. تصفّح المجموعات للانضمام.",
    "Group name": "اسم المجموعة", "Description": "الوصف", "Related subject": "المادة المرتبطة", "Create group": "إنشاء المجموعة",
    "This group no longer exists.": "هذه المجموعة لم تعد موجودة.", "Join this group": "انضم لهذه المجموعة", "Open group": "فتح المجموعة",
    "Post announcement": "نشر إعلان", "Join the group to join the discussion.": "انضم للمجموعة لتشارك في الشات.",
    "No sessions scheduled yet.": "لا توجد جلسات مجدولة.", "Delete group": "حذف المجموعة", "Announcement": "الإعلان", "Post": "نشر",
    "Write a message": "اكتب رسالة", "Send": "إرسال", "Resource title": "عنوان المصدر", "URL": "الرابط", "Add resource": "إضافة مصدر",
    "Session title": "عنوان الجلسة", "When (YYYY-MM-DD HH:MM)": "الموعد (YYYY-MM-DD HH:MM)", "Schedule session": "جدولة الجلسة",
    "Delete message": "مسح الرسالة", "Leave group": "الخروج من المجموعة", "You left the group.": "خرجت من المجموعة.",
    "You can only delete your own messages.": "تقدر تمسح رسايلك إنت بس.", "Message not found.": "الرسالة مش موجودة.",
    "Owners cannot leave their own group. Delete it instead.": "صاحب المجموعة مينفعش يخرج منها. لو عاوز تنهيها امسحها.",
    "Join": "انضم", "Member": "عضو", "Remove": "إزالة", "Joined!": "تم الانضمام!",
    "Study timer": "مؤقت المذاكرة", "Add member": "إضافة عضو", "Username to add": "اسم المستخدم المراد إضافته",
    "Start Google Meet": "ابدأ اجتماع Google Meet", "Share meeting link": "شارك رابط الاجتماع",
    "Google Meet link": "رابط Google Meet", "Send link to chat": "أرسل الرابط في الشات",
    "Open a new Google Meet, copy its link, and paste it here so everyone can join from the chat.": "افتح اجتماع Google Meet جديد، انسخ رابطه، والصقه هنا ليدخل الجميع من الشات.",
    "Join meeting": "دخول الاجتماع", "No messages yet. Say hi!": "لا توجد رسائل بعد. ابدأ بالسلام!",
    "Pomodoro": "بومودورو", "Focus": "تركيز", "Short break": "استراحة قصيرة", "Long break": "استراحة طويلة",
    "Browse groups": "تصفّح المجموعات", "My groups": "مجموعاتي", "Search by name...": "ابحث بالاسم...",
    "What will this group study?": "إيه اللي هتذاكروه في المجموعة؟", "You own this group": "أنت صاحب المجموعة",
    "Not a member": "لست عضواً", "Share something with the group...": "شارك شيئاً مع المجموعة...",
    "Start": "ابدأ", "Pause": "إيقاف مؤقت", "Reset": "إعادة",
    # ---- GPA ----
    "## GPA calculator": "## حاسبة المعدل التراكمي (GPA)",
    "Track your semesters. The faculty GPA scale is out of 4.0.": "تابع أداءك كل ترم. المعدل في الكلية من 4.0.",
    "Cumulative GPA": "المعدل التراكمي", "Credit hours": "الساعات المعتمدة", "Semesters": "الترمات",
    "Add a semester": "إضافة ترم", "Semester name": "اسم الترم", "Course": "المادة", "Hours": "الساعات", "Grade": "التقدير",
    "Save semester": "حفظ الترم", "Add course": "إضافة مادة", "Remove last": "حذف آخر مادة",
    "Semester GPA": "معدل الترم", "Saved semesters": "الترمات المحفوظة", "No semesters saved yet.": "لا توجد ترمات محفوظة بعد.",
    "Delete semester": "حذف الترم", "Semester saved.": "تم حفظ الترم.", "Semester deleted.": "تم حذف الترم.",
    "Next semester planner": "مخطط الترم القادم", "Planned credit hours next semester": "ساعات الترم القادم",
    "Academic warning": "إنذار أكاديمي", "Add at least one course with credit hours.": "أضف مادة واحدة على الأقل بعدد ساعات.",
    "Your GPA is above 2.0. Keep it up!": "معدلك فوق 2.0. استمر!", "Semester name is required.": "اسم الترم مطلوب.",
    "Grade scale used": "سلّم التقديرات المستخدم", "Pick from your subjects": "اختر من مواد المنهج", "Custom course": "مادة أخرى",
    # ---- AI assistant (free providers, chat, flashcards, quiz) ----
    "Offline study toolkit": "أدوات المذاكرة بدون إنترنت", "Generated by": "تم التوليد بواسطة",
    "The AI provider did not answer: {reason}. Showing the offline toolkit instead.": "مزوّد الذكاء الاصطناعي لم يرد: {reason}. هنعرض أدوات المذاكرة الأوفلاين بدلاً منه.",
    "the API key was rejected": "مفتاح الـ API مرفوض", "the free rate limit was reached, wait a minute and try again": "وصلت للحد المجاني، استنى دقيقة وجرّب تاني",
    "the model name was not found (check AI_MODEL)": "اسم الموديل غير موجود (راجع AI_MODEL)", "the provider took too long to answer": "المزوّد اتأخر في الرد",
    "the provider could not be reached": "تعذّر الوصول للمزوّد", "the provider rejected the request": "المزوّد رفض الطلب",
    "the provider returned an empty answer": "المزوّد رجّع رد فاضي", "the provider returned an error": "المزوّد رجّع خطأ",
    "Connected": "متصل", "Offline toolkit": "أدوات أوفلاين", "no AI connected": "لا يوجد ذكاء اصطناعي متصل",
    "AI learning assistant": "المساعد الذكي للمذاكرة",
    "Ask questions, get summaries, flashcards and quizzes from any explanation or your own notes.": "اسأل، واحصل على ملخصات وكروت مراجعة واختبارات من أي شرح أو من ملاحظاتك.",
    "Connect a free AI (2 minutes)": "اربط ذكاء اصطناعي مجاني (دقيقتين)",
    "Ollama is running but the model is not installed. Run: ollama pull {model}": "Ollama شغّال لكن الموديل مش منزّل. شغّل: ollama pull {model}",
    "Ollama is selected but not running. Start the Ollama app, then press Re-check.": "تم اختيار Ollama لكنه غير شغّال. شغّل تطبيق Ollama ثم اضغط إعادة الفحص.",
    "A provider is selected but its API key is missing in .env.": "تم اختيار مزوّد لكن مفتاح الـ API ناقص في ملف .env.",
    "Everything below is free. Keys stay on the server and are never shown in the browser.": "كل الخيارات تحت مجانية. المفاتيح بتفضل على الخادم ولا تظهر في المتصفح.",
    "Runs on your own computer. Private, no limits, no account.": "يعمل على جهازك. خصوصية كاملة، بدون حدود وبدون حساب.",
    "Fast cloud models with a free tier. Limits are per minute and per day.": "موديلات سحابية سريعة بخطة مجانية. الحدود بالدقيقة وباليوم.",
    "Google's free tier. Good quality for Arabic.": "الخطة المجانية من جوجل. جودة كويسة مع العربي.",
    "One key, many free models. Quality varies by model.": "مفتاح واحد وموديلات مجانية كتير. الجودة بتختلف حسب الموديل.",
    "Re-check connection": "إعادة فحص الاتصال", "Send a test message": "ارسل رسالة تجريبية", "Working...": "جارٍ العمل...",
    "It works: {detail}": "شغّال: {detail}", "Test failed: {reason}": "فشل الاختبار: {reason}",
    "Editing `.env` is picked up automatically; no restart needed.": "أي تعديل في ملف `.env` بيتقرا تلقائياً، مش محتاج إعادة تشغيل.",
    "Install Ollama from https://ollama.com/download and open it.": "نزّل Ollama من https://ollama.com/download وافتحه.",
    "In a terminal run: `ollama pull llama3.2:3b`": "في الـ Terminal شغّل: `ollama pull llama3.2:3b`",
    "Nothing else: PeerLearn detects Ollama automatically.": "خلاص: PeerLearn بيكتشف Ollama تلقائياً.",
    "Create a free account and key at https://console.groq.com/keys (no card needed).": "اعمل حساب ومفتاح مجاني من https://console.groq.com/keys (بدون كارت).",
    "Create a file named `.env` next to `app.py` and paste the lines below.": "اعمل ملف اسمه `.env` جنب `app.py` والصق السطور اللي تحت.",
    "Get a free key at https://aistudio.google.com/apikey": "خد مفتاح مجاني من https://aistudio.google.com/apikey",
    "Create a free key at https://openrouter.ai/keys": "اعمل مفتاح مجاني من https://openrouter.ai/keys",
    "The default model `openrouter/free` picks a free model for you.": "الموديل الافتراضي `openrouter/free` بيختار لك موديل مجاني تلقائياً.",
    "An explanation": "شرح من المنصة", "My own notes": "ملاحظاتي", "Study from": "المذاكرة من",
    "Paste your notes": "الصق ملاحظاتك", "Paste lecture notes, a paragraph from a book, or code...": "الصق ملاحظات المحاضرة أو فقرة من كتاب أو كود...",
    "{n} of {m} characters": "{n} من {m} حرف", "Thinking...": "بفكّر...",
    "Ask anything about the selected material. Answers stay on this page only.": "اسأل أي سؤال عن المادة المختارة. الإجابات بتفضل في الصفحة دي بس.",
    "Clear chat": "مسح المحادثة", "Ask your tutor": "اسأل المدرّس الذكي",
    "Try: Explain this like I am new to it, or: Why does this work?": "جرّب: اشرح لي ده كأني مبتدئ، أو: ليه ده بيشتغل كده؟",
    "Ask a question about this material...": "اسأل سؤال عن المادة دي...",
    "Click the card to flip": "اضغط على الكارت لقلبه", "I know it": "عارفها", "Again": "مرة تانية", "Shuffle": "خلط",
    "Deck finished": "خلّصت الكروت", "Restart": "من الأول", "of": "من",
    "Number of cards": "عدد الكروت", "Create flashcards": "إنشاء كروت المراجعة", "Writing your flashcards...": "بكتب كروت المراجعة...",
    "Press Create flashcards to turn this material into a study deck.": "اضغط إنشاء كروت المراجعة لتحويل المادة لكروت مذاكرة.",
    "Not enough text to make flashcards. Add more content.": "النص قليل لعمل كروت. أضف محتوى أكتر.",
    "Number of questions": "عدد الأسئلة", "Start a new quiz": "ابدأ اختبار جديد", "Writing your quiz...": "بكتب الاختبار...",
    "Press Start a new quiz to test yourself on this material.": "اضغط ابدأ اختبار جديد لتختبر نفسك في المادة دي.",
    "Not enough text to make a quiz. Add more content.": "النص قليل لعمل اختبار. أضف محتوى أكتر.",
    "Check my answers": "صحّح إجاباتي", "Excellent work!": "شغل ممتاز!", "Good progress, review the missed ones.": "تقدّم كويس، راجع الأسئلة اللي غلطت فيها.",
    "Keep going: read the explanation again, then retry.": "كمّل: اقرأ الشرح تاني وجرّب مرة كمان.",
    "No answer": "بدون إجابة", "Your answer": "إجابتك", "Correct answer": "الإجابة الصحيحة", "Try again": "حاول تاني",
    "Paste some notes above to start studying.": "الصق ملاحظات فوق عشان تبدأ المذاكرة.",
    "Study tools": "أدوات المذاكرة", "Ask the tutor": "اسأل المدرّس", "Flashcards": "كروت المراجعة", "Quiz": "اختبار",
    "Summaries, flashcards, quizzes and a tutor for any explanation.": "ملخصات وكروت مراجعة واختبارات ومدرّس ذكي لأي شرح.",
    "Open assistant": "افتح المساعد",
    "Summarize": "لخّص", "Simplify": "بسّط", "Practice questions": "أسئلة تدريب", "Give me a hint": "أعطني تلميحاً",
    # ---- Landing + forgot password ----
    "Learn together. Explain it once, help everyone.": "اتعلّموا سوا. اشرح مرة واحدة وفيد الكل.",
    "Peer explanations": "شروحات من زمايلك", "AI study tutor": "مدرّس ذكي", "Daily streaks": "سلسلة أيام المذاكرة", "Monthly leaderboard": "ترتيب الشهر",
    "Start your journey": "ابدأ رحلتك", "Sign in": "تسجيل الدخول", "Create account": "إنشاء حساب", "Light / dark mode": "الوضع الفاتح / الداكن",
    "← Back to start": "← رجوع للبداية", "Forgot your password?": "نسيت كلمة المرور؟",
    "Enter the email of your account. We will email you a new temporary password. You will choose your own password right after you sign in with it.": "اكتب إيميل حسابك وهنبعتلك كلمة مرور مؤقتة جديدة. هتختار كلمة المرور الخاصة بيك فور ما تدخل بيها.",
    "Account email": "إيميل الحساب", "Email me a new password": "ابعتلي كلمة مرور جديدة", "Enter a valid email address.": "اكتب إيميل صحيح.",
    "Email sending is not set up on this server yet. Ask the administrator to configure SMTP in .env.": "إرسال الإيميل لسه مش مفعّل على السيرفر. اطلب من المسؤول إعداد SMTP في ملف .env.",
    "If an account exists for this email, a new temporary password is on its way. It can take a minute, and please check your spam folder. You can ask again after 10 minutes.": "لو فيه حساب بالإيميل ده، هتوصلك كلمة مرور مؤقتة جديدة. ممكن تاخد دقيقة، وراجع فولدر الـ spam. تقدر تطلب تاني بعد 10 دقايق.",
    "Choose your new password": "اختار كلمة المرور الجديدة", "You signed in with a temporary password. Choose a new password to continue.": "دخلت بكلمة مرور مؤقتة. اختار كلمة مرور جديدة عشان تكمّل.",
    "New password": "كلمة المرور الجديدة", "At least 8 characters, with a letter and a number.": "8 حروف على الأقل، فيها حرف ورقم.",
    "Confirm new password": "تأكيد كلمة المرور الجديدة", "Save and continue": "احفظ وكمّل", "The two passwords do not match.": "كلمتا المرور غير متطابقتين.",
    "Password updated.": "تم تحديث كلمة المرور.", "Choose a password different from the temporary one.": "اختار كلمة مرور مختلفة عن المؤقتة.", "Nothing to change.": "مفيش حاجة تتغير.",
    # ---- GPA (faculty bylaw, articles 21-25) ----
    "Based on the faculty bylaw (articles 21-25): 4.0 scale, passed courses only, retakes capped at B.": "حسب لائحة الكلية (المواد 21-25): مقياس 4.0، المقررات الناجحة فقط، والإعادة بحد أقصى B.",
    "Overall grade": "التقدير العام", "Passed hours": "الساعات المجتازة", "Level (by passed hours)": "المستوى (حسب الساعات)",
    "Your cumulative GPA is 2.0 or above. Keep it up!": "معدلك التراكمي 2.0 أو أعلى. كمّل كده!",
    "Mark %": "الدرجة %", "Points": "النقاط", "Retake": "إعادة", "Level": "المستوى",
    "Convert a mark (%) to a grade": "حوّل الدرجة (%) إلى تقدير", "Course mark (out of 100)": "درجة المقرر (من 100)",
    "A course is passed from 50%. Minimum cumulative GPA: 2.0 out of 4. I (incomplete) and W (withdrawn) carry no points and their hours are not counted.": "النجاح في المقرر من 50%. الحد الأدنى للمعدل التراكمي 2.0 من 4. الرمز I (غير مكتمل) و W (منسحب) بدون نقاط وساعاتهم لا تُحسب.",
    "Tick if you are repeating this course. A retake grade counts at most as B, and the course hours count once. Repeating a course name you already saved is detected automatically.": "علّم هنا لو بتعيد المقرر. درجة الإعادة بتتحسب بحد أقصى B وساعات المقرر بتتحسب مرة واحدة. لو كتبت اسم مقرر سبق حفظه بيتعرف عليه تلقائياً كإعادة.",
    "Failed courses (F) do not enter the cumulative GPA until you pass them in a retake. Every course counts once with the best grade of its attempts.": "المقررات الراسبة (F) لا تدخل في المعدل التراكمي إلا بعد النجاح فيها في الإعادة. كل مقرر بيتحسب مرة واحدة بأفضل درجة من محاولاته.",
    # ---- Progress: streak, productivity, monthly leaderboard, avatars ----
    "Progress": "تقدّمي", "My progress": "تقدّمي في المذاكرة", "Open progress": "افتح تقدّمي",
    "Study every day, build your streak and climb the monthly leaderboard.": "ذاكر كل يوم، كوّن سلسلة أيام متواصلة، واصعد في ترتيب الشهر.",
    "Keep it going! Study today to extend your streak.": "كمّل! ذاكر النهارده عشان تزوّد سلسلة أيامك.",
    "Today is counted. See you tomorrow!": "النهارده اتحسب لك. نشوفك بكرة!",
    "Earn {n} XP today to start a streak.": "اكسب {n} نقطة XP النهارده عشان تبدأ سلسلة أيام.",
    "day streak": "يوم متواصل", "Best streak": "أطول سلسلة", "This week": "هذا الأسبوع", "Productivity today": "إنتاجيتك النهارده",
    "Batch": "الدفعة", "Batch (e.g. 2024)": "الدفعة (مثال: 2024)", "Used for your batch leaderboard.": "بتُستخدم في ترتيب دفعتك.",
    "Month": "الشهر", "All students": "كل الطلاب", "My department": "قسمي", "My level": "مستواي", "My batch": "دفعتي", "Compare with": "قارن مع",
    "Set your level, department and batch in My Profile to see this board.": "حدّد مستواك وقسمك ودفعتك في ملفي الشخصي عشان تشوف الترتيب ده.",
    "No study activity for this board yet. Be the first!": "لسه مفيش نشاط مذاكرة في الترتيب ده. كن أول واحد!",
    "Anonymous student": "طالب مجهول", "days": "أيام", "Today": "النهارده",
    "You are #{rank} with {xp} XP this month.": "ترتيبك #{rank} بـ {xp} نقطة XP الشهر ده.",
    "You have no XP on this board yet. Read, quiz yourself or ask the tutor to earn some.": "لسه معندكش نقاط في الترتيب ده. اقرأ أو اختبر نفسك أو اسأل المدرّس عشان تكسب نقاط.",
    "The overall #1 of each month wins that month's avatar.": "صاحب المركز الأول على مستوى كل الطلاب بياخد أفاتار الشهر.",
    "Won!": "كسبته!", "Leading now": "في المقدمة الآن", "Locked": "مقفول",
    "Finish a month as the overall #1 (at least {xp} XP) to unlock its avatar for good.": "اختم الشهر في المركز الأول (على الأقل {xp} نقطة XP) عشان تفتح أفاتار الشهر للأبد.",
    "Daily goal: {goal} XP = 100% productivity. A day counts for your streak from {n} XP.": "هدف اليوم: {goal} نقطة XP = إنتاجية 100%. اليوم بيتحسب في السلسلة من {n} نقاط.",
    "Monthly leaderboard": "ترتيب الشهر", "My avatars": "أفاتاراتي", "How XP works": "إزاي بتتحسب النقاط",
    "Read an explanation": "قراءة شرح", "Mark an explanation complete": "إنهاء شرح", "Rate an explanation": "تقييم شرح",
    "Write a comment": "كتابة تعليق", "Ask the AI tutor": "سؤال المدرّس الذكي", "Finish a quiz (+1 per correct answer)": "إنهاء اختبار (+1 لكل إجابة صح)",
    "Action": "الإجراء", "Daily limit": "الحد اليومي", "per day": "في اليوم",
    "Basic study tools": "أدوات المذاكرة الأساسية", "Ready": "جاهز", "Basic mode": "الوضع الأساسي",
    "The assistant is busy right now. Showing basic study tools instead. Try again in a minute.": "المساعد مشغول دلوقتي. هنعرض أدوات المذاكرة الأساسية بدلاً منه. جرّب بعد دقيقة.",
    "The smart assistant is not connected right now. Basic study tools are used instead.": "المساعد الذكي غير متصل دلوقتي. بنستخدم أدوات المذاكرة الأساسية بدلاً منه.",
    "Ask anything about the selected material, or tap a quick action.": "اسأل أي سؤال عن المادة المختارة، أو اضغط على إجراء سريع.",

    # ---- files & photos ----
    "Attach files, photos or any document": "أرفق ملفات أو صور أو أي مستند",
    "Up to {n} files, {mb} MB each.": "حتى {n} ملفات، كل ملف حتى {mb} ميجابايت.",
    "Join the group to view files.": "انضم للمجموعة عشان تشوف الملفات.",
    "Message cannot be empty.": "الرسالة فاضية.",
    "Join this group to participate.": "انضم للمجموعة عشان تشارك.",
    "File not found.": "الملف غير موجود.",
    "File is no longer available.": "الملف لم يعد متاحاً.",
    "Ask anything, or attach files (PDF, Word, PowerPoint, Excel, code, text, photos) with the paperclip.": "اسأل أي سؤال، أو أرفق ملفات (PDF، Word، PowerPoint، Excel، كود، نص، صور) بالمشبك.",
    "Ask a question, or attach a file...": "اكتب سؤالك، أو أرفق ملف...",
    "Please read the attached file(s) and give me a short summary, then tell me what I can ask you about them.": "اقرأ الملف المرفق ولخّصه لي باختصار، وبعدها قولّي أقدر أسألك عنه إيه.",
    "Files in this chat": "الملفات في المحادثة دي",
    "Remove files": "إزالة الملفات",
    "Long files: the assistant reads roughly the first {n} characters per request.": "الملفات الطويلة: المساعد بيقرأ تقريباً أول {n} حرف في كل طلب.",
    "Connect a free AI (Gemini, Groq or Ollama) to let the assistant look at images.": "وصّل ذكاء اصطناعي مجاني (Gemini أو Groq أو Ollama) عشان المساعد يقدر يشوف الصور.",
    "The current AI model cannot see images. Install a vision model in Ollama (ollama pull llava) or use Gemini (free).": "نموذج الذكاء الاصطناعي الحالي مش بيشوف الصور. نزّل نموذج رؤية في Ollama (ollama pull llava) أو استخدم Gemini (مجاني).",
    "The AI could not read the image. Try a smaller image, or ask the admin to enable an image-capable model.": "الذكاء الاصطناعي ماقدرش يقرأ الصورة. جرّب صورة أصغر، أو اطلب من الأدمن تفعيل نموذج يدعم الصور.",
    "Choose a material above, or attach a file in the chat, to make flashcards.": "اختار مادة من فوق، أو أرفق ملف في الشات، عشان تعمل بطاقات مراجعة.",
    "Choose a material above, or attach a file in the chat, to make a quiz.": "اختار مادة من فوق، أو أرفق ملف في الشات، عشان تعمل اختبار.",
    "This file is too large for the assistant (limit 15 MB).": "الملف كبير جداً على المساعد (الحد 15 ميجابايت).",
    "This PDF has no selectable text, so the assistant looks at its first pages as images (needs an AI that can see images).": "الـ PDF ده مفيهوش نص قابل للتحديد، فالمساعد هيشوف أول صفحاته كصور (محتاج ذكاء اصطناعي بيشوف الصور).",
    "This file is empty.": "الملف فاضي.",
    "This PDF has no selectable text (probably a scan). Attach its pages as photos instead.": "الـ PDF ده مفيهوش نص قابل للتحديد (غالباً ممسوح ضوئياً). أرفق صفحاته كصور بدلاً منه.",
    "This file is password protected, so it cannot be read.": "الملف محمي بكلمة سر فمش ممكن قراءته.",
    "Old Office formats (.doc, .ppt, .xls) are not supported. Save the file as .docx, .pptx or .xlsx.": "صيغ Office القديمة (.doc و.ppt و.xls) غير مدعومة. احفظ الملف بصيغة .docx أو .pptx أو .xlsx.",
    "The assistant cannot read this type of file. It only knows its name and size.": "المساعد مش بيقرأ النوع ده من الملفات. هو عارف اسمه وحجمه بس.",
    "Audio and video files cannot be read yet. Attach a transcript or screenshots instead.": "ملفات الصوت والفيديو لسه مش مدعومة. أرفق نص مكتوب أو لقطات شاشة بدلاً منها.",
    "This image could not be opened.": "ماقدرناش نفتح الصورة دي.",
    "This file could not be read (it may be damaged).": "ماقدرناش نقرأ الملف ده (ممكن يكون تالف).",
    "A reader library is missing on the server. Run: pip install -r requirements.txt": "مكتبة قراءة ناقصة على السيرفر. شغّل: pip install -r requirements.txt",
    # ---- group deletion confirmation ----
    "Deleting the group removes its chat, files, resources and sessions for everyone. This cannot be undone.": "حذف المجموعة بيمسح الشات والملفات والمصادر والجلسات عند الجميع، ومش ممكن التراجع عنه.",
    "I understand, delete this group": "فاهم، احذف المجموعة دي",
    "Group deleted.": "تم حذف المجموعة.",
}
# Long strings matched by prefix (they contain code or settings names).
# Added with the application/e-mail review (additive; keys are the English UI text).
AR.update({
    "Incorrect username/email or password. Please try again.": "اسم المستخدم/الإيميل أو كلمة المرور غير صحيحة. حاول مرة تانية.",
    "Email sending is not set up on this server yet. Please contact the administrator.": "إرسال الإيميل لسه مش مفعّل على السيرفر. كلّم المسؤول.",
    "PeerLearn cannot reach its database right now.": "PeerLearn مش قادر يوصل لقاعدة البيانات دلوقتي.",
    "Please wait a minute and press Try again. If it keeps happening, the administrator should check the database (for example a paused Supabase project) and the app logs.": "استنى دقيقة واضغط حاول تاني. لو المشكلة مستمرة، المسؤول لازم يراجع قاعدة البيانات (مثلاً مشروع Supabase موقوف) وسجل التطبيق.",
    "Try again": "حاول تاني",
    "The app settings (Secrets) could not be read.": "مش قادر أقرأ إعدادات التطبيق (Secrets).",
    "The Secrets text is not valid TOML. Every value needs quotes, for example: DATABASE_URL = \"postgresql://...\". The app was stopped on purpose so it does not run on a temporary database.": "نص الـ Secrets مش بصيغة TOML صحيحة. كل قيمة لازم تتكتب بين علامتي تنصيص، مثلاً: DATABASE_URL = \"postgresql://...\". التطبيق اتوقف عمداً عشان ما يشتغلش على قاعدة بيانات مؤقتة.",
    "This site is set to require PostgreSQL, but no working DATABASE_URL was found in the settings. The app was stopped on purpose so it does not run on a temporary database.": "الموقع ده مضبوط يشترط PostgreSQL، بس مفيش DATABASE_URL شغال في الإعدادات. التطبيق اتوقف عمداً عشان ما يشتغلش على قاعدة بيانات مؤقتة.",
})

AR_PREFIX = {
    "Ollama is selected but is not running.": "تم اختيار Ollama لكنه غير شغّال. شغّل تطبيق Ollama ونزّل النموذج المحدد في ملف `.env` (الافتراضي `llama3.2:3b`). هذا النموذج المجاني يعمل على جهازك ولا يرسل محتوى المذاكرة لأي خدمة خارجية.",
    "**Offline study toolkit**": "**أدوات المذاكرة بدون إنترنت** — لا يوجد مزوّد ذكاء اصطناعي متصل. لاستخدام ذكاء اصطناعي محلي مجاني ثبّت Ollama واضبط `AI_PROVIDER=ollama` في `.env`، أو اضبط مزوّداً ومفتاح API. المفاتيح تبقى على الخادم.",
}

_RTL_CSS = """
<style>
.stApp, [data-testid="stAppViewContainer"], section[data-testid="stSidebar"] { direction: rtl; }
.stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp [data-testid="stMarkdownContainer"], .stApp [data-testid="stCaptionContainer"] { text-align: right; }
.stApp input, .stApp textarea { direction: rtl; text-align: right; }
.stApp [data-testid="stMetric"] { text-align: right; }
.stApp code, .stApp pre { direction: ltr; text-align: left; }
.stApp [role="tablist"] { flex-direction: row-reverse; justify-content: flex-end; }
</style>
"""


def get_lang() -> str:
    lang = st.session_state.get(LANG_KEY, "en")
    return lang if lang in LANGUAGES else "en"


def is_rtl() -> bool:
    return get_lang() == "ar"


def t(text: str, **fmt) -> str:
    """Translate an English UI string (optionally `.format(**fmt)` afterwards)."""
    out = text
    if get_lang() == "ar":
        out = AR.get(text)
        if out is None:
            for prefix, ar in AR_PREFIX.items():
                if text.startswith(prefix):
                    out = ar
                    break
        if out is None:
            m = re.match(r"^(#{1,6}\s+)(.*)$", text)
            if m and m.group(2) in AR:
                out = m.group(1) + AR[m.group(2)]
        if out is None:
            out = text
    return out.format(**fmt) if fmt else out


def apply_direction() -> None:
    if is_rtl():
        st.markdown(_RTL_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Auto-translation of widget text for pages that still use plain English
# ---------------------------------------------------------------------------
_TEXT_FUNCS = (
    "markdown", "caption", "subheader", "header", "title", "info", "success",
    "warning", "error", "write", "button", "form_submit_button", "text_input",
    "text_area", "selectbox", "radio", "checkbox", "toggle", "expander",
    "metric", "multiselect", "slider", "number_input", "date_input",
    "time_input", "download_button",
)
_KW_TEXT = ("label", "placeholder", "help")
_FLAG = "_peerlearn_i18n_installed"


def _tr_arg(value):
    if isinstance(value, str) and "<" not in value:
        return t(value)
    return value


def _wrap(orig):
    def wrapper(self, *args, **kwargs):
        if get_lang() == "ar":
            if args:
                args = (_tr_arg(args[0]),) + args[1:]
            for k in _KW_TEXT:
                if k in kwargs:
                    kwargs[k] = _tr_arg(kwargs[k])
        return orig(self, *args, **kwargs)

    wrapper.__wrapped__ = orig
    return wrapper


def install_auto_translate() -> None:
    from streamlit.delta_generator import DeltaGenerator

    if getattr(DeltaGenerator, _FLAG, False):
        return
    for name in _TEXT_FUNCS:
        orig = getattr(DeltaGenerator, name, None)
        if orig is not None:
            setattr(DeltaGenerator, name, _wrap(orig))
            setattr(st, name, getattr(st._main, name))
    orig_tabs = DeltaGenerator.tabs

    def tabs(self, labels, *a, **k):
        if get_lang() == "ar":
            labels = [_tr_arg(x) for x in labels]
        return orig_tabs(self, labels, *a, **k)

    DeltaGenerator.tabs = tabs
    st.tabs = st._main.tabs
    setattr(DeltaGenerator, _FLAG, True)
