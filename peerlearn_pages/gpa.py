"""GPA calculator following the faculty bylaw (articles 21-25): CGPA, warnings, retakes, planner."""
import html

import streamlit as st

from services import gpa_service, subject_service
from ui.i18n import get_lang, t
from utils.helpers import current_user

ROWS_KEY = "gpa_rows"
GRADES = list(gpa_service.GRADE_POINTS) + list(gpa_service.NO_POINTS)
GRADE_LABELS = {"I": "I (incomplete)", "W": "W (withdrawn)"}


def _fmt(x):
    return "—" if x is None else f"{x:.2f}"


def _ar() -> bool:
    return get_lang() == "ar"


def render():
    user = current_user()
    db = None
    st.markdown(t("## GPA calculator"))
    st.caption(t("Based on the faculty bylaw (articles 21-25): 4.0 scale, passed courses only, retakes capped at B."))

    summary = gpa_service.get_summary(db, user["id"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(t("Cumulative GPA"), _fmt(summary["cumulative_gpa"]))
    grade = summary["overall_grade_ar"] if _ar() else summary["overall_grade"]
    c2.metric(t("Overall grade"), grade or "—")
    c3.metric(t("Passed hours"), f"{summary['credits']:g}")
    level = summary["level_name_ar"] if _ar() else f"{t('Level')} {summary['level']}"
    c4.metric(t("Level (by passed hours)"), level if summary["credits"] else "—")

    _status_banner(summary)
    _planner(summary)
    st.divider()
    _add_semester(db, user)
    st.divider()
    _saved_terms(db, user, summary)


def _status_banner(summary):
    if summary["cumulative_gpa"] is None:
        return
    status, ar = summary["status"], _ar()
    consecutive, total = summary["consecutive_warnings"], summary["warning_count"]
    cmax, tmax = gpa_service.MAX_CONSECUTIVE_WARNINGS, gpa_service.MAX_TOTAL_WARNINGS
    counts_en = f"Consecutive warnings: {consecutive} of {cmax} · Total: {total} of {tmax}."
    counts_ar = f"الإنذارات المتتالية: {consecutive} من {cmax} · الإجمالي: {total} من {tmax}."
    if status == "ok":
        st.markdown(f'<div class="pl-ok">{t("Your cumulative GPA is 2.0 or above. Keep it up!")}</div>', unsafe_allow_html=True)
        return
    if status == "dismissal":
        msg = ("You have reached the dismissal limit (4 consecutive or 6 separate academic warnings). "
               "Contact student affairs now: the bylaw allows a final chance only with the faculty and university council approval. ")
        msg_ar = ("وصلت لحد الفصل من الكلية (4 إنذارات متتالية أو 6 متفرقة). تواصل مع شؤون الطلاب فوراً: "
                  "اللائحة تتيح فرصة أخيرة فقط بموافقة مجلس الكلية ومجلس الجامعة. ")
    elif status == "final":
        msg = ("Last warning before dismissal. One more academic warning leads to dismissal under the faculty bylaw. "
               "Use the planner below. ")
        msg_ar = ("آخر إنذار قبل الفصل. إنذار أكاديمي واحد إضافي يؤدي للفصل حسب لائحة الكلية. استخدم المخطط بالأسفل. ")
    elif summary["below_pass"] and total == 0:
        msg = ("Your cumulative GPA is below 2.0. The first semester of admission carries no warning, but you must "
               "raise it before the next semester ends. ")
        msg_ar = "معدلك التراكمي أقل من 2.0. الفصل الأول للالتحاق بدون إنذار، لكن لازم ترفعه قبل نهاية الفصل القادم. "
    else:
        msg = "Your cumulative GPA is below 2.0, so you are under academic observation. Use the planner below. "
        msg_ar = "معدلك التراكمي أقل من 2.0 فأنت تحت المراقبة الأكاديمية. استخدم المخطط بالأسفل. "
    body = (msg_ar + counts_ar) if ar else (msg + counts_en)
    st.markdown(f'<div class="pl-warn"><b>⚠ {html.escape(t("Academic warning"))}</b><br>{html.escape(body)}</div>',
                unsafe_allow_html=True)


def _planner(summary):
    if summary["credits"] <= 0:
        return
    st.subheader(t("Next semester planner"))
    nxt = st.number_input(t("Planned credit hours next semester"), min_value=1.0,
                          max_value=24.0, value=18.0, step=1.0, key="gpa_next_credits")
    res = gpa_service.required_next_gpa(summary["points"], summary["credits"], nxt)
    ar = _ar()
    if not summary["below_pass"]:
        low = res["needed"]
        st.info(f"للحفاظ على معدل 2.0 أو أعلى تحتاج ترم لا يقل عن {low:.2f}." if ar
                else f"To stay at 2.0 or above, you need at least {low:.2f} next semester.")
        return
    if res["reachable"]:
        st.success(f"لتصل إلى 2.0 تحتاج معدل ترم قدره {res['needed']:.2f} على الأقل في {nxt:g} ساعة (مع النجاح في كل المقررات)." if ar
                   else f"To reach a cumulative 2.0 you need a semester GPA of at least "
                        f"{res['needed']:.2f} over {nxt:g} credit hours (passing every course).")
    else:
        st.error(f"لا يمكن الوصول إلى 2.0 في ترم واحد (المطلوب {res['needed']:.2f} وهو أعلى من 4.0). "
                 f"تحتاج حوالي {res['terms_at_max']} ترمات بمعدل 4.0. فكّر في إعادة مقررات نجحت فيها بنقاط أقل من 2." if ar
                 else f"2.0 can't be reached in one semester (it would need {res['needed']:.2f}, above 4.0). "
                      f"You would need about {res['terms_at_max']} semesters at 4.0. Consider retaking courses you passed "
                      "with less than 2 points.")


def _grade_scale():
    rows = list(gpa_service.GRADE_POINTS.items())
    st.table({t("Grade"): [g for g, _ in rows],
              t("Mark %"): [gpa_service.PERCENT_RANGES[g] for g, _ in rows],
              t("Points"): [f"{p:.1f}" for _, p in rows]})
    st.caption(t("A course is passed from 50%. Minimum cumulative GPA: 2.0 out of 4. "
                 "I (incomplete) and W (withdrawn) carry no points and their hours are not counted."))
    st.markdown(f"**{t('Overall grade')}**")
    st.table({t("Cumulative GPA"): ["3.5+", "3.0 – <3.5", "2.5 – <3.0", "2.0 – <2.5", "1.0 – <2.0", "< 1.0"],
              t("Overall grade"): [(ar if _ar() else en) for _, en, ar in gpa_service.OVERALL_GRADES]})


def _add_semester(db, user):
    st.subheader(t("Add a semester"))
    if st.session_state.pop("gpa_reset", False):
        for k in [k for k in st.session_state
                  if k == ROWS_KEY or k == "gpa_term_name" or k.startswith(("gpa_name_", "gpa_cr_", "gpa_gr_", "gpa_rt_"))]:
            del st.session_state[k]
    if ROWS_KEY not in st.session_state:
        st.session_state[ROWS_KEY] = 5
    names = [s.name for s in subject_service.list_subjects(db)]

    term_name = st.text_input(t("Semester name"), placeholder="Fall 2026", key="gpa_term_name")
    head = st.columns([4, 1.4, 1.6, 1.1])
    head[0].caption(t("Course")); head[1].caption(t("Hours")); head[2].caption(t("Grade")); head[3].caption(t("Retake"))
    courses = []
    for i in range(st.session_state[ROWS_KEY]):
        cols = st.columns([4, 1.4, 1.6, 1.1])
        name = cols[0].selectbox(t("Course"), names, index=None, accept_new_options=True,
                                 placeholder=t("Pick from your subjects"),
                                 key=f"gpa_name_{i}", label_visibility="collapsed")
        credits = cols[1].number_input(t("Hours"), min_value=0.0, max_value=12.0, value=3.0,
                                       step=0.5, key=f"gpa_cr_{i}", label_visibility="collapsed")
        grade = cols[2].selectbox(t("Grade"), GRADES, index=GRADES.index("B"), format_func=lambda g: GRADE_LABELS.get(g, g),
                                  key=f"gpa_gr_{i}", label_visibility="collapsed")
        retake = cols[3].checkbox(t("Retake"), key=f"gpa_rt_{i}", label_visibility="collapsed",
                                  help=t("Tick if you are repeating this course. A retake grade counts at most as B, "
                                         "and the course hours count once. Repeating a course name you already saved is detected automatically."))
        courses.append({"name": name or "", "credits": credits, "grade": grade, "retake": retake})

    b1, b2, b3 = st.columns([1, 1, 2])
    if b1.button(t("Add course"), key="gpa_add_row"):
        st.session_state[ROWS_KEY] += 1
        st.rerun()
    if b2.button(t("Remove last"), key="gpa_rm_row") and st.session_state[ROWS_KEY] > 1:
        st.session_state[ROWS_KEY] -= 1
        st.rerun()

    clean, error = gpa_service.validate_courses(courses)
    if clean:
        pts, cr = gpa_service.semester_totals(clean)
        shown = gpa_service.gpa_of(pts, cr)
        st.caption(f"{t('Semester GPA')}: **{_fmt(shown)}**  ·  {t('Credit hours')}: {cr:g}")

    if b3.button(t("Save semester"), type="primary", key="gpa_save"):
        _, err = gpa_service.add_term(db, user["id"], term_name, courses)
        if err:
            st.error(t(err))
        else:
            st.session_state["gpa_reset"] = True  # cleared before widgets are drawn next run
            st.toast(t("Semester saved."))
            st.rerun()
    with st.expander(t("Convert a mark (%) to a grade")):
        pc1, pc2 = st.columns(2)
        mark = pc1.number_input(t("Course mark (out of 100)"), min_value=0.0, max_value=100.0, value=75.0, step=0.5, key="gpa_pct")
        letter = gpa_service.grade_from_percent(mark)
        pc2.metric(t("Grade"), f"{letter}  ({gpa_service.GRADE_POINTS[letter]:.1f})")
    with st.expander(t("Grade scale used")):
        _grade_scale()


def _saved_terms(db, user, summary):
    st.subheader(t("Saved semesters"))
    if not summary["terms"]:
        st.info(t("No semesters saved yet."))
        return
    st.caption(t("Failed courses (F) do not enter the cumulative GPA until you pass them in a retake. "
                 "Every course counts once with the best grade of its attempts."))
    for term in reversed(summary["terms"]):
        flag = f"  ⚠ #{term['warning_number']}" if term["warning_number"] else ""
        label = (f"{term['name']} — {t('Semester GPA')} {_fmt(term['term_gpa'])} · "
                 f"{t('Cumulative GPA')} {_fmt(term['cumulative_gpa'])}{flag}")
        with st.expander(label):
            st.table({t("Course"): [c["name"] + (" ↻" if c["retake"] else "") for c in term["courses"]],
                      t("Hours"): [f"{c['credits']:g}" for c in term["courses"]],
                      t("Grade"): [c["grade"] for c in term["courses"]],
                      t("Points"): [("—" if c["points"] is None else f"{c['points']:.1f}") for c in term["courses"]]})
            if st.button(t("Delete semester"), key=f"gpa_del_{term['id']}"):
                err = _delete_term(db, user["id"], term["id"])
                if err:
                    st.error(err)
                else:
                    st.toast(t("Semester deleted."))
                    st.rerun()


def _delete_term(db, user_id, term_id):
    return gpa_service.delete_term(db, user_id, term_id)
