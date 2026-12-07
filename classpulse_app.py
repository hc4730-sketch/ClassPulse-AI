"""ClassPulse AI - semi-automatic MVP demo.

Three views: Student (submit a reflection), Faculty (class overview and human review) and Manage analysis
(prompts, imports, setup, records). Analysis is not automatic: an administrator pastes an exported prompt into
a chat assistant and imports the reply; the app itself calls no AI service. The local Piiranha model only masks
names, phone numbers and e-mail addresses. Interface: English (default) or Chinese (?lang=zh); prompts, stored
records and AI output stay in English. Data is stored on this computer only.
Look: shared theme in .streamlit/config.toml plus the small CSS in classpulse/ui.py.

Run:  .venv/bin/streamlit run classpulse_app.py   (or the launcher in launcher/)
"""
import html
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from classpulse import aggregate, export, i18n, importer, service, status, summary
from classpulse.context import load_context, topic_ids
from classpulse.dataset import SET_TITLES, SPLITS, reflection_set
from classpulse.privacy import MaskingUnavailable, TextTooLongError, mask_reflection, stored_record
from classpulse.schema import SIGNALS
from classpulse.store import SUMMARY_DECISIONS, Store, effective_status
from classpulse.ui import CSS, compare, empty_state, masked_box, note, pill, plain_box

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "classpulse"
PILOT = json.loads((DATA / "reflections_pilot.json").read_text(encoding="utf-8"))["reflections"]
EXAMPLES = json.loads((DATA / "student_examples.json").read_text(encoding="utf-8"))["examples"]
VIEWS = ("student", "faculty", "manage")
# Widget values kept when the user switches views (Streamlit forgets the state of widgets that are not shown).
PERSIST = ("draft", "draft_topic", "dash_set", "export_set", "sum_set", "reply", "assistant", "model_name")
ACCENT = "#0A64D6"


def md(text: str) -> str:
    """Show AI-written text literally (no Markdown formatting or links from the AI)."""
    return "".join("\\" + c if c in "\\`*_{}[]()#+-.!|<>~$" else c for c in text)


st.set_page_config(page_title="ClassPulse AI", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

if "lang" not in st.session_state:
    st.session_state.lang = "zh" if st.query_params.get("lang") == "zh" else "en"
if "view" not in st.session_state:
    st.session_state.view = st.query_params.get("view") if st.query_params.get("view") in VIEWS else "student"
for _k in PERSIST:
    if _k not in st.session_state and f"_keep_{_k}" in st.session_state:
        st.session_state[_k] = st.session_state[f"_keep_{_k}"]
LANG = st.session_state.lang


def T(text: str, /, **values) -> str:
    return i18n.tr(LANG, text, **values)


def M(message: str) -> str:
    """A message produced by the checks (stored and shown in English; translated for display only)."""
    return i18n.msg(LANG, message)


def set_title(s: str) -> str:
    return i18n.SET_TITLES_ZH[s] if LANG == "zh" else SET_TITLES[s]


def signal_title(s: str) -> str:
    return i18n.signal_title(LANG, s)


def topic_name(tid: str) -> str:
    return i18n.topic_text(LANG, ctx, tid, "title")


def status_pill(s: str) -> str:
    return pill(s, T(status.LABELS[s]))


DRAFT = summary.DRAFT_LABEL if LANG == "en" else f"{summary.DRAFT_LABEL}（AI 草稿，由教师决定）"


@st.cache_resource(show_spinner="Loading the local masking model / 正在加载本地脱敏模型 …")
def load_detector():
    try:
        from pii.ai_model import PiiranhaDetector
        return PiiranhaDetector(), ""
    except Exception as exc:  # shown in the UI; masking is then refused
        return None, f"{type(exc).__name__}: {exc}"


store = Store()
ctx = load_context()
detector, load_error = load_detector()


def go(view: str, faculty_mode: str = "overview", dash_set: str | None = None):
    st.session_state.view = view
    st.session_state.faculty_mode = faculty_mode
    if dash_set:
        st.session_state.dash_set = dash_set


def present_sets() -> list[str]:
    return service.present_sets(store)


def html_md(text: str):
    st.markdown(text, unsafe_allow_html=True)


def h1(text: str):
    st.title(text, anchor=False)


def h2(text: str):
    st.header(text, anchor=False)


def h3(text: str):
    st.subheader(text, anchor=False)


# ================================================================ header
brand, controls = st.columns([3, 2], vertical_alignment="center")
brand.markdown('<div class="cp-brand"><span class="cp-dot"></span>ClassPulse AI</div><div class="cp-tagline">'
               + html.escape(T("Student reflections → masked on this computer → analysed by an administrator with "
                               "ChatGPT or Claude → reviewed and summarised for faculty. Analysis is not automatic."))
               + "</div>", unsafe_allow_html=True)
with controls:
    c_lang, c_about = st.columns([3, 2], vertical_alignment="center")
    c_lang.segmented_control("Language / 语言", list(i18n.LANGS), key="lang", required=True,
                             format_func=i18n.LANGS.get, label_visibility="collapsed")
    with c_about.popover(T("About"), width="stretch"):
        st.markdown(T("- **AI analysis is done by hand.** The app exports a fixed prompt; an administrator pastes it into "
                      "a chat assistant (ChatGPT or Claude) and imports the JSON reply. Results are **manually imported "
                      "real AI outputs, not live API calls**.\n"
                      "- **Masking only.** Before anything is stored, a local model (Piiranha) and fixed rules replace "
                      "names, phone numbers and e-mail addresses. Masking can miss things. The local model does not "
                      "analyse or understand the reflections.\n"
                      "- **This computer only.** Data is saved in this project folder on this computer. Students and "
                      "faculty on other computers do not share it.\n"
                      "- **No accounts.** The three views are for convenience; there is no login or access control.\n"
                      "- **Not for grading.** ClassPulse does not grade, rank or monitor students; faculty make every "
                      "decision. All reflections in this demo are fictional."))
nav, demo = st.columns([3, 1.2], vertical_alignment="center")
nav.segmented_control(T("View"), VIEWS, key="view", required=True, label_visibility="collapsed",
                      format_func=lambda v: T({"student": "Student", "faculty": "Faculty",
                                               "manage": "Manage analysis"}[v]))
demo.button(T("View saved demo results"), key="demo_results", type="tertiary", on_click=go,
            args=("faculty", "overview", "demo"), disabled="demo" not in present_sets(), width="stretch")
st.query_params["lang"] = LANG
st.query_params["view"] = st.session_state.view
if detector is None:
    st.error(T("The local masking model failed to load, so new reflections cannot be masked or added. Details: "
               "{details}", details=load_error))
st.divider()


# ================================================================ Student
def start_preview():
    text = st.session_state.get("draft", "")
    st.session_state.pop("student_error", None)
    if not text.strip():
        st.session_state.student_error = T("Please write a reflection first.")
        return
    try:
        m = mask_reflection(text, detector)
    except TextTooLongError as exc:
        st.session_state.student_error = M(str(exc)) + " " + T("The limit comes from the local masking model; "
                                                                   "please write a shorter reflection.")
        return
    except MaskingUnavailable as exc:
        st.session_state.student_error = M(str(exc))
        return
    example = next((e for e in EXAMPLES if e["text"] == text), None)
    st.session_state.preview = {"text": text, "topic_id": st.session_state.draft_topic, "mask": m,
                                "example_id": example["example_id"] if example else None}
    st.session_state.student_stage = "preview"


def back_to_edit():
    p = st.session_state.get("preview")
    if p:
        st.session_state.draft = p["text"]
    st.session_state.student_stage = "edit"


def duplicate_of(p) -> str | None:
    return service.duplicate_of(store, p["topic_id"], p["mask"].masked_text)


def submit_reflection():
    p = st.session_state.get("preview")
    if st.session_state.get("student_stage") != "preview" or not p or duplicate_of(p):
        return  # a second click, or already stored: nothing is added
    source = f"form (fictional example {p['example_id']})" if p["example_id"] else "form (fictional)"
    rid = store.add_reflection(stored_record(p["topic_id"], source, p["mask"]))
    st.session_state.setdefault("my_submissions", []).append(rid)
    st.session_state.submitted_rid = rid
    st.session_state.student_stage = "submitted"
    st.session_state.pop("preview", None)


def new_reflection():
    st.session_state.student_stage = "edit"
    st.session_state.draft = ""
    st.session_state.pop("preview", None)


def load_example():
    ex = next((e for e in EXAMPLES if e["topic_id"] == st.session_state.draft_topic), EXAMPLES[0])
    st.session_state.draft_topic = ex["topic_id"]
    st.session_state.draft = ex["text"]


def render_student():
    stage = st.session_state.get("student_stage", "edit")
    with st.container(key="student_wide" if stage == "preview" else "student_form"):
        h1(T("Submit a reflection"))
        st.caption(T("Write a few sentences about this week's topic: what you understood, what confused you, where it "
                     "was hard to apply. Your text is masked on this computer before it is stored, and analysed later."))
        if stage == "submitted":
            rid = st.session_state.submitted_rid
            with st.container(border=True, key="card_submitted"):
                html_md(T("**Submitted** as {rid}", rid=rid) + " &nbsp; "
                        + status_pill(status.record_statuses(store).get(rid, "awaiting")))
                st.markdown(T("**What happens next:** an administrator will include your reflection in the next "
                              "analysis (done with ChatGPT or Claude and imported here). Until then it is not part of "
                              "any class summary. Only the masked text was stored."))
                st.button(T("Write another reflection"), key="new_reflection", type="primary", on_click=new_reflection)
        else:
            st.selectbox(T("Course topic"), topic_ids(ctx), key="draft_topic", disabled=stage == "preview",
                         format_func=lambda t: f"{t} · {topic_name(t)}")
            topic = next(t for t in ctx["topics"] if t["topic_id"] == st.session_state.draft_topic)
            st.caption(T("Learning objectives (team draft):") + " "
                       + " · ".join(i18n.objective_text(LANG, o) for o in topic["objectives"]))

        if stage == "edit":
            st.text_area(T("Your reflection (English)"), key="draft", height=180,
                         placeholder=T("For example: I understood ..., but I am not sure how to ..."))
            if st.session_state.get("draft") and any(e["text"] == st.session_state.draft for e in EXAMPLES):
                st.caption(T("This is a fictional example. You can edit it or submit it as it is."))
            if st.session_state.get("student_error"):
                st.error(st.session_state.pop("student_error"))
            c1, c2, _ = st.columns([1.4, 1.6, 2])
            c1.button(T("Preview submission"), key="preview_btn", type="primary", on_click=start_preview,
                      disabled=detector is None, width="stretch")
            c2.button(T("Try a fictional example"), key="example_btn", type="tertiary", on_click=load_example)

        elif stage == "preview":
            p = st.session_state.preview
            html_md(compare(
                (T("Your original text"), T("Only the text you confirm in this preview is saved; your original input is not stored separately. Automatic masking may miss things."),
                 plain_box(p["text"], "cp-original")),
                (T("Text that will be saved"), T("ClassPulse tried to hide names, phone numbers and e-mail addresses. "
                                                 "Some may still be missed; check before submitting."),
                 masked_box(p["mask"].masked_text, "cp-saved"))))
            if p["mask"].ignored:
                st.warning(T("The masking model also tagged these as possibly personal but they are **not** masked "
                             "(out of scope): {items}. Edit the text if needed.",
                             items=", ".join(f"'{t}' ({tag})" for t, tag in p["mask"].ignored)))
            dup = duplicate_of(p)
            if dup:
                st.info(T("This exact reflection has already been submitted ({rid}), so it will not be added again.",
                          rid=dup))
            c1, c2, _ = st.columns([1.4, 1.2, 3])
            c1.button(T("Submit this text"), key="submit_btn", type="primary", on_click=submit_reflection,
                      disabled=bool(dup), width="stretch")
            c2.button(T("Back to edit"), key="back_btn", on_click=back_to_edit, width="stretch")

        mine = st.session_state.get("my_submissions", [])
        if mine:
            h3(T("Your submissions in this browser session"))
            statuses = status.record_statuses(store)
            html_md("<br>".join(f"{rid} &nbsp; {status_pill(statuses.get(rid, 'awaiting'))}" for rid in mine))


# ================================================================ Faculty
def faculty_set() -> str | None:
    sets = present_sets()
    if not sets:
        return None
    if st.session_state.get("dash_set") not in sets:
        st.session_state.dash_set = "demo" if "demo" in sets else sets[0]
    return st.selectbox(T("Class or data set"), sets, key="dash_set", format_func=set_title)


def demo_source_note():
    demo_imports = service.demo_imports(store)
    if demo_imports:
        src = "; ".join(T("{assistant} (model: {model}, imported {date})", assistant=T(m["assistant"]),
                          model=m["model_name_entered_by_user"], date=i["imported_at"][:10]) for i, m in demo_imports)
        html_md(note(T("Saved demo results: these are previously imported analyses of fictional reflections, not a live "
                       "analysis. Source: {source}.", source=src)))


def signal_chart(tp: dict):
    df = pd.DataFrame({"signal": [signal_title(s) for s in SIGNALS], "n": [tp["signal_counts"][s] for s in SIGNALS]})
    top = max(df["n"].max(), 1)
    base = alt.Chart(df).encode(
        y=alt.Y("signal:N", sort=None, title=None, axis=alt.Axis(labelLimit=240, labelFontSize=13, ticks=False)),
        x=alt.X("n:Q", title=T("Reflections with this signal"), scale=alt.Scale(domain=[0, top + 1]),
                axis=alt.Axis(tickMinStep=1, format="d", grid=False)))
    chart = (base.mark_bar(color=ACCENT, cornerRadiusEnd=3, height=16)
             + base.mark_text(align="left", dx=4, fontSize=13, color="#1D1D1F").encode(text="n:Q"))
    st.altair_chart(chart.properties(height=36 * len(SIGNALS)).configure_view(stroke=None), width="stretch")


def render_topic(tp: dict, draft: dict | None, draft_fresh: bool):
    with st.container(border=True, key=f"card_topic_{tp['topic_id']}"):
        h3(f"{tp['topic_id']} · {topic_name(tp['topic_id'])}")
        st.caption(T("{n} valid reflections ({accepted} accepted after human review). Counts are AI-assigned labels, "
                     "not verified correct labels.", n=tp["valid_reflections"], accepted=tp["human_accepted"]))
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.markdown(T("**Recurring issues** (draft rule: ≥ 2 reflections)"))
            if tp["recurring_issues"]:
                for s in tp["recurring_issues"]:
                    st.markdown(T("- {signal}: {n} of {total}", signal=signal_title(s), n=tp["signal_counts"][s],
                                  total=tp["valid_reflections"]))
            else:
                st.write(T("None under the current rule."))
            st.markdown(T("**Objectives referenced**"))
            st.write(", ".join(f"{o}: {n}" for o, n in tp["objective_counts"].items()) or T("none"))
        with right:
            signal_chart(tp)
        part = draft["accepted"].get(tp["topic_id"]) if draft and draft_fresh else None
        if part:
            with st.container(border=True, key=f"card_draft_{tp['topic_id']}"):
                st.markdown(f"**{DRAFT}**")
                st.markdown(T("**Main themes**"))
                for th in part["themes"]:
                    st.markdown(f"- **{md(th['theme'])}**: {md(th['explanation'])}  \n  "
                                + T("Signals: {signals} · Based on: {ids}",
                                    signals=", ".join(signal_title(x) for x in th["related_signals"]) or T("none"),
                                    ids=", ".join(th["supporting_reflection_ids"])))
                st.markdown(T("**Teaching suggestions**"))
                for sg in part["teaching_suggestions"]:
                    st.markdown(f"- {md(sg['suggestion'])}  \n  " + T("For theme: {theme} · Based on: {ids}",
                                theme=md(sg["for_theme"]), ids=", ".join(sg["supporting_reflection_ids"])))
                st.markdown(T("**For the instructor to judge**"))
                for fj in part["faculty_judgement"]:
                    st.markdown(f"- {md(fj['question'])}  \n  " + T("Why: {why} · Based on: {ids}", why=md(fj["why"]),
                                ids=", ".join(fj["supporting_reflection_ids"])))
        with st.expander(T("Evidence: masked quotes behind each signal")):
            st.dataframe(pd.DataFrame([{T("ID"): e["reflection_id"], T("Signal"): signal_title(e["label"]),
                                        T("Quote"): e["quote"]} for e in tp["evidence"]]),
                         hide_index=True, width="stretch")
        with st.expander(T("AI paraphrases (one per reflection)")):
            for ph in tp["paraphrases"]:
                st.markdown(f"- `{ph['reflection_id']}` {md(ph['text'])}")


def render_faculty_overview():
    h1(T("Class overview"))
    st.caption(T("What the class is struggling with, what needs your decision, and what can inform the next class."))
    sel, info = st.columns([1.6, 3], vertical_alignment="bottom")
    with sel:
        chosen = faculty_set()
    if chosen is None:
        html_md(empty_state(T("No reflections yet"), T("Students submit them in the Student view; demo and test sets "
                                                         "can be added in Manage analysis → Course and data setup.")))
        return
    with info:
        if chosen == "demo":
            demo_source_note()
    overview = aggregate.summarize(store, ctx, reflection_sets=[chosen])
    t = overview["totals"]
    k = overview["k_min_valid_reflections"]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(T("Submitted"), "—" if t["submitted"] is None else t["submitted"], border=True,
              help=T("Total withheld (—) when it would reveal the size of a topic below the minimum of {k}.", k=k))
    m2.metric(T("Awaiting analysis"), t["awaiting_analysis"], border=True)
    m3.metric(T("Needs review"), t["needs_review"], border=True)
    m4.metric(T("Shown in summary"), t["included_in_shown_topics"], border=True,
              help=T("Accepted records in topics that are shown (at least {k} valid reflections). Records in topics "
                     "below the minimum are not counted here.", k=k))
    if t["withheld_note"]:
        st.caption(M(t["withheld_note"]))

    draft, draft_fresh = summary.current_draft(store, ctx, [chosen])
    review = next((r for r in store.summary_reviews() if draft and r["import_id"] == draft["import_id"]), None)

    h2(T("Needs your attention"))
    rows = []
    if t["needs_review"]:
        rows.append(("review", T("{n} AI result(s) need your review before they can count in the summary.",
                                 n=t["needs_review"])))
    if t["awaiting_rerun"]:
        rows.append(("rerun", T("{n} reflection(s) must be analysed again because the last AI reply for them failed "
                                "the checks (administrator: Manage analysis).", n=t["awaiting_rerun"])))
    if draft and draft_fresh and not review:
        rows.append(("draft", T("A class-summary draft is waiting for your decision (see below).")))
    waiting = t["awaiting_analysis"] - t["awaiting_rerun"]
    with st.container(border=True, key="card_attention"):
        if not rows:
            st.markdown(T("Nothing needs your decision right now."))
        for kind, text_ in rows:
            c1, c2 = st.columns([4, 1.4], vertical_alignment="center")
            c1.markdown(text_)
            if kind == "review":
                c2.button(T("Review pending items ({n})", n=t["needs_review"]), key="go_review", type="primary",
                          on_click=go, args=("faculty", "review"), width="stretch")
        if waiting:
            st.caption(T("{n} reflection(s) are waiting for analysis. They are not part of the summary yet "
                         "(administrator: Manage analysis).", n=waiting))

    h2(T("Main learning issues"))
    shown = [tp for tp in overview["topics"] if not tp["suppressed"]]
    hidden = [tp for tp in overview["topics"] if tp["suppressed"]]
    if not shown:
        if t["awaiting_analysis"] and not t["needs_review"] and not t["included_in_shown_topics"] and \
                t["submitted"] == t["awaiting_analysis"]:
            html_md(empty_state(T("Waiting for analysis"), T("Nothing in this set has been analysed yet.")))
        else:
            html_md(empty_state(T("Not enough analysed reflections"),
                                T("A topic is shown once it has at least {k} valid reflections.", k=k)))
    for tp in shown:
        render_topic(tp, draft, draft_fresh)
    if hidden:
        st.caption(T("Not shown (fewer than {k} valid reflections, including none): {topics}", k=k,
                     topics=", ".join(f"{tp['topic_id']} · {topic_name(tp['topic_id'])}" for tp in hidden)))

    h2(T("Class summary draft"))
    with st.container(border=True, key="card_summary"):
        st.caption(DRAFT)
        if draft is None:
            st.markdown(T("No class-summary draft has been imported for this set yet. The administrator can create one "
                          "in Manage analysis → Class summary prompt."))
        elif not draft_fresh:
            st.warning(T("The latest class-summary draft ({id}) was made from earlier class data. It is not shown, "
                         "because the numbers and reflections have changed since. Create a new class summary prompt.",
                         id=draft["import_id"]))
        else:
            st.markdown(T("Imported {at} from {assistant} (model as entered: {model}); prompt `{prompt}`. Manually "
                          "imported, not a live API call. The themes are shown in each topic above; every number comes "
                          "from the software, not from the AI.", at=draft["imported_at"],
                          assistant=T(draft["assistant"]), model=draft["model_name_entered_by_user"],
                          prompt=draft["prompt_version"]))
            if review:
                st.markdown(T("Faculty decision ({at}): **{decision}** — {note}", at=review["at"],
                              decision=T(review["decision"]), note=md(review["note"])))
            else:
                st.radio(T("Your decision on this draft"), list(SUMMARY_DECISIONS), key="sum_decision", index=None,
                         format_func=T, horizontal=True)
                st.text_input(T("Note (required)"), key="sum_note")
                if st.button(T("Record decision"), key="record_decision", type="primary"):
                    try:
                        store.add_summary_review(draft["import_id"], st.session_state.sum_decision or "",
                                                 st.session_state.sum_note)
                        st.rerun()
                    except ValueError as exc:
                        st.error(M(str(exc)))
            if draft["report"]["rejected"]:
                st.caption(T("{n} part(s) of the AI reply were rejected at import and are not shown; the full raw "
                             "reply is kept in the import record.", n=len(draft["report"]["rejected"])))

    with st.expander(T("Full records and sources")):
        imports = store.imports()
        if imports:
            metas = [store.import_metadata(i) for i in imports]
            st.dataframe(pd.DataFrame([{T("Batch"): i["batch_id"],
                                        T("Set"): set_title((store.get_export(i["batch_id"]) or {}).get("reflection_set", "demo")),
                                        T("Imported at"): i["imported_at"], T("Assistant"): T(m["assistant"]),
                                        T("Model (entered by user, not verified)"): m["model_name_entered_by_user"],
                                        T("Metadata corrections"): len(m["corrections"])}
                                       for i, m in zip(imports, metas)]), hide_index=True, width="stretch")
        render_review_log()
        st.download_button(T("Download summary (JSON, same suppression applied)"),
                           json.dumps(aggregate.export_summary(store, ctx, reflection_sets=[chosen]), indent=2,
                                      ensure_ascii=False),
                           file_name="classpulse_summary.json", mime="application/json", key="dl_summary")
        st.caption(T("Topics with fewer than {k} valid reflections are suppressed everywhere: counts, paraphrases, "
                     "quotes and the download (the download is in English). Valid = passed all checks, or accepted by "
                     "a human reviewer. Teaching decisions stay with faculty.", k=k))


def render_review_log():
    done = [r for r in store.results().values() if r.get("review")]
    if done:
        st.markdown(T("**Review decisions**"))
        st.dataframe(pd.DataFrame([{T("ID"): r["result"]["reflection_id"], T("Decision"): T(r["review"]["decision"]),
                                    T("Reviewer's reason"): r["review"]["note"], T("At"): r["review"]["at"],
                                    T("Held because"): "; ".join(M(x) for x in r["hold_reasons"])}
                                   for r in done]), hide_index=True, width="stretch")
        for r in done:
            with st.expander(T("Original AI output for {id} (unchanged)", id=r["result"]["reflection_id"])):
                st.json(r["result"])


def decide(rid: str, decision: str):
    note_text = st.session_state.get(f"note_{rid}", "")
    if not note_text.strip():
        st.session_state.review_flash = ("error", T("Please write the reviewer's reason first."))
        return
    store.set_review(rid, decision, note_text)
    msg = ("{rid} accepted: it now counts in the summary." if decision == "accepted"
           else "{rid} excluded: it stays out of the summary.")
    st.session_state.review_flash = ("success", T(msg, rid=rid))


def render_review():
    st.button(T("← Back to class overview"), key="back_overview", type="tertiary", on_click=go,
              args=("faculty", "overview"))
    h1(T("Review pending items"))
    st.caption(T("Compare the AI judgement with the reflection and its evidence. Accepting keeps the AI labels exactly "
                 "as they are; excluding keeps the record out of the summary. Both need a reason and are final."))
    flash = st.session_state.pop("review_flash", None)
    if flash:
        (st.success if flash[0] == "success" else st.error)(flash[1])
    refl = store.reflection_map()
    held = [r for r in store.results().values() if effective_status(r) == "held"]
    if not held:
        html_md(empty_state(T("No items are waiting for review."), T("New items appear here after an AI reply is "
                                                                     "imported in Manage analysis.")))
        return
    r = held[0]
    item, rid = r["result"], r["result"]["reflection_id"]
    with st.container(border=True, key="card_review"):
        h3(T("Item 1 of {n} · {rid} · {set}", n=len(held), rid=rid, set=set_title(reflection_set(refl[rid]))))
        st.markdown(T("**Why it needs review**"))
        for reason in r["hold_reasons"]:
            st.markdown(f"- {md(M(reason))}")
        judgement = (f"<p>{html.escape(T('Topic: {ai} (student selected {selected})', ai=item['topic_id'], selected=refl[rid]['topic_id']))}</p>"
                     f"<p>{html.escape(T('Objectives: {objectives}', objectives=', '.join(item['objective_ids']) or T('none')))}</p>"
                     f"<p>{html.escape(T('Paraphrase: {text}', text=item['paraphrase']))}</p>"
                     + (f"<p>{html.escape(T('AI note: {text}', text=item['review_reason']))}</p>" if item["review_reason"] else ""))
        html_md(compare((T("Reflection"), T("Masked, as the AI saw it."), masked_box(refl[rid]["masked_text"])),
                        (T("AI judgement"), T("Imported from the chat assistant; not changed."),
                         f'<div class="textbox">{judgement}</div>')))
        masked_norm = " ".join(refl[rid]["masked_text"].split())
        st.dataframe(pd.DataFrame([{T("Signal"): signal_title(s["label"]), T("Evidence given by the AI"): s["evidence"],
                                    T("Found word-for-word in the reflection"): "✓ " + T("yes")
                                    if " ".join(s["evidence"].split()) in masked_norm else "✗ " + T("no")}
                                   for s in item["signals"]] or [{T("Signal"): T("(none)")}]),
                     hide_index=True, width="stretch")
        st.text_input(T("Reviewer's reason (required; saved with the decision)"), key=f"note_{rid}")
        c1, c2, _ = st.columns([1.5, 1.5, 3])
        c1.button(T("Accept and include"), key=f"acc_{rid}", type="primary", on_click=decide, args=(rid, "accepted"),
                  width="stretch")
        c2.button(T("Exclude from summary"), key=f"exc_{rid}", on_click=decide, args=(rid, "excluded"), width="stretch")
    with st.expander(T("Earlier review decisions")):
        render_review_log()


def render_faculty():
    if st.session_state.get("faculty_mode") == "review":
        render_review()
    else:
        render_faculty_overview()


# ================================================================ Manage analysis
def current_batch(set_name: str) -> dict | None:
    return service.current_batch(store, set_name)


def render_check_report(chk: dict):
    rep = chk["report"]
    for e in rep.errors:
        st.error(M(e))
    if rep.errors:
        st.caption(T("Nothing can be saved. Your pasted text is kept: fix the problem (for example paste the complete "
                     "reply) and check again."))
        return
    if chk["kind"] == "summary":
        st.markdown(T("**Class-summary reply** for {id} · {label}", id=rep.summary_id, label=DRAFT))
        m1, m2, m3 = st.columns(3)
        m1.metric(T("Topics accepted"), len(rep.accepted), border=True)
        m2.metric(T("Parts rejected"), len(rep.rejected), border=True)
        m3.metric(T("Topics missing from reply"), len(rep.missing_topics), border=True)
        rows = [{T("Where"): r["where"], T("Reasons"): "; ".join(M(x) for x in r["reasons"])} for r in rep.rejected]
    else:
        man = store.get_export(rep.batch_id) or {}
        st.markdown(T("**Reflection analysis** for batch {id} ({set})", id=rep.batch_id,
                      set=set_title(man.get("reflection_set", "demo"))))
        m1, m2, m3, m4 = st.columns(4)
        m1.metric(T("Format and evidence checks passed"), len(rep.official), border=True)
        m2.metric(T("Needs review"), len(rep.held), border=True)
        m3.metric(T("Rejected"), len(rep.rejected), border=True)
        m4.metric(T("Missing from reply"), len(rep.missing), border=True)
        rows = ([{T("ID"): h["item"]["reflection_id"], T("Result"): T("Needs review"),
                  T("Reasons"): "; ".join(M(x) for x in h["reasons"])} for h in rep.held]
                + [{T("ID"): r["reflection_id"], T("Result"): T("Rejected (not saved)"),
                    T("Reasons"): "; ".join(M(x) for x in r["reasons"])} for r in rep.rejected])
        if rep.missing:
            st.caption(T("Missing from the reply (stay unanalysed): {ids}", ids=", ".join(rep.missing)))
    for w in rep.warnings:
        st.warning(M(w))
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if not rep.can_save:
        st.caption(T("Nothing in this reply can be imported."))


def check_reply():
    reply = st.session_state.get("reply", "")
    st.session_state.pop("saved", None)
    parsed, _ = importer.extract_json(reply)
    if isinstance(parsed, dict) and "summary_id" in parsed:
        st.session_state.check = {"text": reply, "kind": "summary", "report": summary.validate_summary(store, ctx, reply)}
    else:
        st.session_state.check = {"text": reply, "kind": "analysis", "report": importer.validate(store, ctx, reply)}


def save_reply():
    chk = st.session_state.get("check")
    reply, assistant, model = st.session_state.reply, st.session_state.assistant, st.session_state.model_name.strip()
    if not chk or chk["text"] != reply or not assistant or not model:
        return
    if chk["kind"] == "summary":
        rep = summary.save_summary_import(store, ctx, reply, assistant, model)
        st.session_state.saved = {"kind": "summary", "id": rep.summary_id, "n": len(rep.accepted), "held": 0}
    else:
        rep = importer.save_import(store, ctx, reply, assistant, model)
        st.session_state.saved = {"kind": "analysis", "id": rep.batch_id, "n": len(rep.official), "held": len(rep.held)}
    st.session_state.pop("check", None)
    st.session_state.reply = ""


def create_prompt(batch: list[dict]):
    man, _ = export.create_batch(store, ctx, batch)
    st.session_state.prompt_batch = man["batch_id"]
    st.session_state.pop("saved", None)


def mark(flag: str, batch_id: str):
    st.session_state.setdefault(flag, [])
    if batch_id not in st.session_state[flag]:
        st.session_state[flag].append(batch_id)


def step(n: int, title: str, current: int, summary_text: str = "", reopen: str = ""):
    """A collapsible step: done steps show a one-line summary, the current step is open, later steps are compact.
    reopen: keep a finished step open with this note (used to fix the pasted reply after a failed check)."""
    if reopen:
        return st.expander(f"{n} · {title} · {reopen}", expanded=True, icon=":material/edit:")
    if n < current:
        return st.expander(f"{n} · {title} — {summary_text}" if summary_text else f"{n} · {title}",
                           icon=":material/check_circle:")
    if n == current:
        return st.expander(f"{n} · {title} · {T('current step')}", expanded=True, icon=":material/arrow_forward:")
    return st.expander(f"{n} · {title}", icon=":material/radio_button_unchecked:")


def render_manage():
    h1(T("Manage analysis"))
    st.caption(T("For the person who runs the analysis: create a prompt, get the reply from ChatGPT or Claude, check it "
                 "and save it. This area is not protected by a login; anyone using this computer can open it."))

    saved = st.session_state.get("saved")
    if saved:
        with st.container(border=True, key="card_saved"):
            if saved["kind"] == "summary":
                st.success(T("Class-summary draft saved for {id} ({n} topic(s)). Faculty can now see it in the class "
                             "overview.", id=saved["id"], n=saved["n"]))
            else:
                st.success(T("Saved batch {id}: {n} result(s) passed the format and evidence checks, {held} need human review. The full raw reply and its source were kept.", n=saved["n"], held=saved["held"], id=saved["id"]))
            c1, c2, _ = st.columns([1.6, 1.4, 3])
            if saved["held"]:
                c1.button(T("Review pending items ({n})", n=saved["held"]), key="go_review_m", type="primary",
                          on_click=go, args=("faculty", "review"), width="stretch")
            c2.button(T("Open class overview"), key="go_overview_a", on_click=go, args=("faculty", "overview"),
                      width="stretch")

    pending_all = export.pending_reflections(store)
    sets_pending = sorted({reflection_set(r) for r in pending_all}, key=list(SET_TITLES).index)
    chosen = None
    if sets_pending and st.session_state.get("export_set") not in sets_pending:
        st.session_state.export_set = sets_pending[0]
    if sets_pending:
        chosen = st.session_state.export_set
    batch_man = current_batch(chosen) if chosen else None
    if st.session_state.get("prompt_batch") and chosen:
        pb = store.get_export(st.session_state.prompt_batch)
        if pb and pb.get("reflection_set", "demo") == chosen and any(r["reflection_id"] not in store.results()
                                                                     for r in pb["reflections"]):
            batch_man = pb
    bid = batch_man["batch_id"] if batch_man else None
    reply = st.session_state.get("reply", "")
    has_reply = bool(reply.strip())
    ready = bool(st.session_state.get("assistant")) and bool(st.session_state.get("model_name", "").strip())
    chk = st.session_state.get("check")
    chk_ok = bool(chk and chk["text"] == reply and not chk["report"].errors)
    done = [bool(batch_man) or has_reply,
            has_reply or (bid in st.session_state.get("copied", [])),
            has_reply or (bid in st.session_state.get("got_reply", [])),
            has_reply and ready,
            chk_ok,
            False]
    current = next(i + 1 for i, d in enumerate(done) if not d)

    # ---- 1
    with step(1, T("Choose the records to analyse"), current,
              T("batch {id} · {n} reflections", id=bid, n=len(batch_man["reflections"])) if batch_man
              else T("not needed for the pasted reply")):
        if not sets_pending:
            st.markdown(T("Nothing is waiting for analysis. New reflections come from the Student view; demo and test "
                          "sets can be added under Course and data setup below."))
        else:
            st.selectbox(T("Reflection set (a batch never mixes sets)"), sets_pending, key="export_set",
                         format_func=lambda s: T("{set}: {n} waiting", set=set_title(s),
                                                 n=sum(reflection_set(r) == s for r in pending_all)))
            if chosen == "eval":
                st.warning(T("Final evaluation set: export it only with the frozen prompt (`{version}`), and do not "
                             "change the prompt or rules because of these results.", version=export.PROMPT_VERSION))
            pending = [r for r in pending_all if reflection_set(r) == chosen]
            batch = pending[:export.MAX_BATCH]
            if batch_man:
                waiting = [r["reflection_id"] for r in batch_man["reflections"] if r["reflection_id"] not in store.results()]
                st.markdown(T("A prompt for this set already exists (batch {id}, {n} reflection(s) still waiting for a "
                              "reply). Continue with step 2.", id=bid, n=len(waiting)))
                st.button(T("Create a new prompt instead (only if that chat failed)"), key="new_prompt",
                          on_click=create_prompt, args=(batch,))
            else:
                st.caption(T("The next prompt will contain {n} of the {total} waiting reflection(s) (at most {max} per "
                             "prompt).", n=len(batch), total=len(pending), max=export.MAX_BATCH))
                st.button(T("Create analysis prompt ({n} reflections)", n=len(batch)), key="create_batch",
                          type="primary", on_click=create_prompt, args=(batch,))

    # ---- 2
    with step(2, T("Copy the prompt"), current, T("copied")):
        if batch_man:
            prompt = store.get_prompt(bid)
            st.caption(T("Batch {id} · {n} reflections · prompt `{prompt}` (always in English). Use the copy icon at "
                         "the top right of the box, or download it.", id=bid, n=len(batch_man["reflections"]),
                         prompt=batch_man["prompt_version"]))
            st.code(prompt, language=None, wrap_lines=True, height=240)
            c1, c2, _ = st.columns([1.4, 1.6, 2])
            c1.download_button(T("Download prompt (.txt)"), prompt, file_name=f"{bid}_prompt.txt", mime="text/plain",
                               key="dl_prompt", on_click=mark, args=("copied", bid))
            c2.button(T("I have copied the prompt"), key="copied_btn", type="primary", on_click=mark,
                      args=("copied", bid))
            with st.expander(T("Technical details")):
                st.markdown(T("Created {created} · reflections {ids} · context `{context}` · prompt hash `{hash}` "
                              "(computed by this app)", created=batch_man["created_at"],
                              ids=", ".join(r["reflection_id"] for r in batch_man["reflections"]),
                              context=batch_man["context_version"], hash=batch_man["prompt_sha256"][:12]))
        else:
            st.caption(T("Create a prompt in step 1 first."))

    # ---- 3
    with step(3, T("Get the reply from ChatGPT or Claude"), current, T("reply received")):
        st.markdown(T("Open a **new chat**, paste the whole prompt, and copy the whole reply (the JSON block). Before "
                      "pasting, check the chat assistant's privacy settings (for example, whether conversations may be "
                      "used for training). Only masked text is in the prompt."))
        if bid:
            st.button(T("I have the reply"), key="got_reply_btn", type="primary", on_click=mark, args=("got_reply", bid))

    # ---- 4
    source = T("{assistant}, model as entered: {model}", assistant=T(st.session_state.get("assistant") or "?"),
               model=st.session_state.get("model_name", "").strip() or "?")
    failed = bool(chk and chk["text"] == reply and chk["report"].errors)
    with step(4, T("Paste the reply and say where it came from"), current, source,
              reopen=T("fix the reply here") if failed else ""):
        c1, c2 = st.columns([1, 2])
        c1.radio(T("Chat assistant used"), importer.ASSISTANTS, key="assistant", horizontal=True, format_func=T,
                 **({} if "assistant" in st.session_state else {"index": None}))
        c2.text_input(T("Model name shown in the chat (as entered by you)"), key="model_name")
        st.text_area(T("AI reply (the whole message, or just the JSON)"), key="reply", height=200)
        st.caption(T("A reflection-analysis reply has a batch_id; a class-summary reply has a summary_id. The app "
                     "recognises which one it is."))

    # ---- 5
    with step(5, T("Check the reply"), current, T("checked")):
        st.button(T("Check reply"), key="check_reply", type="primary" if current == 5 else "secondary",
                  on_click=check_reply, disabled=not has_reply)
        if chk and chk["text"] != reply:
            st.caption(T("The reply changed after the check. Click **Check reply** again."))
        elif chk:
            render_check_report(chk)

    # ---- 6
    with step(6, T("Save"), current):
        if chk_ok and chk["report"].can_save:
            rep = chk["report"]
            if chk["kind"] == "summary":
                label = T("Save class-summary draft ({n} topic(s))", n=len(rep.accepted))
                st.markdown(T("Will save: {n} topic(s) of the class-summary draft · source: {source}. Rejected parts are "
                              "not saved; the full raw reply is kept.", n=len(rep.accepted), source=source))
            else:
                label = T("Save {n} result(s)", n=len(rep.official) + len(rep.held))
                st.markdown(T("Will save: {official} result(s) that passed the format and evidence checks and {held} for human review · not saved: {rejected} rejected, {missing} missing · source: {source}. The full raw reply is kept.",
                              official=len(rep.official), held=len(rep.held), rejected=len(rep.rejected),
                              missing=len(rep.missing), source=source))
            if not ready:
                st.caption(T("Choose the chat assistant and enter the model name before saving."))
            st.button(label, key="save_import", type="primary", on_click=save_reply, disabled=not ready)
        else:
            st.caption(T("Check a reply first; saving becomes available when there is something valid to save."))

    # ---- class summary prompt, setup and records
    h2(T("More"))
    with st.expander(T("Class summary prompt") + f" ({DRAFT})"):
        render_summary_prompt()
    with st.expander(T("Course and data setup")):
        render_setup()
    with st.expander(T("Correct the source of a saved import (appends a correction; nothing is overwritten)")):
        render_corrections()
    with st.expander(T("Run records")):
        render_records()


def render_summary_prompt():
    st.caption(T("The software computes all numbers and includes only topics that pass small-group suppression. The AI "
                 "writes themes, teaching suggestions and points for faculty judgement, each citing reflection IDs, and "
                 "may not add or restate numbers. Paste its reply in step 4."))
    sum_sets = present_sets()
    if not sum_sets:
        st.caption(T("No reflections yet."))
        return
    if st.session_state.get("sum_set") not in sum_sets:
        st.session_state.sum_set = sum_sets[0]
    sum_set = st.selectbox(T("Reflection set to summarise"), sum_sets, format_func=set_title, key="sum_set")
    cdata = summary.class_data(store, ctx, [sum_set])
    st.caption(T("Topics included: {included} · suppressed (fewer than {k} valid reflections): {suppressed}",
                 included=", ".join(t["topic_id"] for t in cdata["topics"]) or T("none"),
                 k=cdata["k_min_valid_reflections"], suppressed=", ".join(cdata["suppressed_topics"]) or T("none")))
    fresh = [sid] if (sid := service.fresh_summary_prompt(store, ctx, sum_set)) else []
    if fresh:
        sid = fresh[-1]
        st.markdown(T("A class summary prompt for the current data exists ({id}); copy it below and paste the reply in "
                      "step 4.", id=sid))
        sprompt = store.get_summary_prompt(sid)
        st.code(sprompt, language=None, wrap_lines=True, height=240)
        st.download_button(T("Download class summary prompt (.txt)"), sprompt, file_name=f"{sid}_prompt.txt",
                           mime="text/plain", key="dl_summary_prompt")
    elif st.button(T("Create class summary prompt"), key="create_summary", type="primary", disabled=not cdata["topics"]):
        summary.create_summary_export(store, ctx, [sum_set])
        st.rerun()


def render_setup():
    st.markdown(T("**{code} {title}** · {term} · context version `{version}` · file hash `{hash}`",
                  code=ctx["course"]["code"], title=ctx["course"]["title"], term=ctx["course"]["term"],
                  version=ctx["context_version"], hash=ctx["_sha256"][:12]))
    st.caption(i18n.context_note(LANG, ctx))
    for t in ctx["topics"]:
        st.markdown(f"**{t['topic_id']} · {topic_name(t['topic_id'])}** — {i18n.topic_text(LANG, ctx, t['topic_id'], 'description')}")
        st.caption(T("{status} (title, description and objectives)", status=T(t["status"])))
        for q in t["source_quotes"]:
            st.markdown(f"> {q['text']}\n>\n> — *{q['where']}*")
            if LANG == "zh":
                st.caption(T("Reference translation (not the original): {text}", text=i18n.QUOTES_ZH[q["text"]]))
        for o in t["objectives"]:
            st.markdown(f"- `{o['objective_id']}` {i18n.objective_text(LANG, o)}")
    st.markdown(T("**Learning signals** (draft definitions - pending team confirmation; the AI prompt always uses the "
                  "English definitions)"))
    st.dataframe(pd.DataFrame([{T("Label"): k, T("Name"): signal_title(k), T("Definition"): i18n.signal_definition(LANG, k)}
                               for k in SIGNALS]), hide_index=True, width="stretch")

    st.markdown(T("**Data sets**"))
    todo = service.remaining(store, "pilot")
    st.caption(T("Demo class: {n} fictional pilot reflections about T1, plus reflections submitted in the Student view.",
                 n=len(PILOT)))
    if st.button(T("Mask and add the {n} remaining pilot reflections", n=len(todo)) if todo
                 else T("Pilot reflections already added"), key="load_pilot", disabled=not todo or detector is None):
        _, errors = service.load_items(store, detector, "pilot")
        for item, e in errors:
            st.error(f"{item}: {M(e)}")
        st.rerun()
    st.caption(T("Dataset v1: 120 fictional reflections drafted by an AI assistant for testing, split once (frozen) into "
                 "a development set and a final evaluation set of 60 each. Development: used to check and adjust the "
                 "prompt. Final evaluation: analysed only with a frozen prompt and never used to adjust it. Both are "
                 "kept apart from the demo class."))
    for split in SPLITS:
        try:
            todo_ds = service.remaining(store, split)
        except ValueError as exc:
            st.error(M(str(exc)))
            break
        ok = True
        if split == "eval" and todo_ds:
            ok = st.checkbox(T("The prompt is frozen for final evaluation: I will not change the prompt or the rules "
                               "after seeing these results."), key="eval_ack")
        label = (T("Mask and add the {n} reflections of the {set}", n=len(todo_ds), set=set_title(split)) if todo_ds
                 else T("{set} already added", set=set_title(split)))
        if st.button(label, key=f"load_{split}", disabled=not todo_ds or detector is None or not ok):
            with st.spinner(T("Masking {n} reflections on this computer...", n=len(todo_ds))):
                _, errors = service.load_items(store, detector, split)
            for item, e in errors:
                st.error(f"{item}: {M(e)}")
            st.rerun()


def render_corrections():
    saved_imports = store.imports()
    if not saved_imports:
        st.caption(T("No imports yet."))
        return
    st.caption(T("Only the chat assistant or the model name can be corrected. The original import record, the analysis "
                 "results and the review decisions stay unchanged."))
    imp = st.selectbox(T("Import"), [i["import_id"] for i in saved_imports], key="corr_import",
                       format_func=lambda x: T("{id} (batch {batch})", id=x, batch=next(
                           i["batch_id"] for i in saved_imports if i["import_id"] == x)))
    current = store.import_metadata(next(i for i in saved_imports if i["import_id"] == imp))
    st.caption(T("Current values: assistant **{assistant}**, model name **{model}** ({n} correction(s) so far).",
                 assistant=current["assistant"], model=current["model_name_entered_by_user"],
                 n=len(current["corrections"])))
    field = st.radio(T("Field"), ["model_name_entered_by_user", "assistant"], key="corr_field", horizontal=True,
                     format_func=lambda f: T({"model_name_entered_by_user": "Model name", "assistant": "Chat assistant"}[f]))
    new_value = st.text_input(T("Corrected value"), key="corr_value",
                              help=T("Use 'Not recorded' if the real model name is unknown."))
    reason = st.text_input(T("Reason for the correction (required)"), key="corr_reason")
    if st.button(T("Append correction"), key="append_correction"):
        try:
            c = store.add_import_correction(imp, field, new_value, reason, "app (Manage analysis)")
            st.success(T("Correction {id} appended: {field} '{old}' -> '{new}'.", id=c["correction_id"],
                         field=c["field"], old=c["old_value"], new=c["new_value"]))
        except ValueError as exc:
            st.error(M(str(exc)))
    corr = [c for i in saved_imports for c in store.import_metadata(i)["corrections"]]
    if corr:
        st.dataframe(pd.DataFrame([{T("ID"): c["correction_id"], T("Import"): c["import_id"], T("Field"): c["field"],
                                    T("Original / previous value"): c["old_value"], T("Corrected to"): c["new_value"],
                                    T("Reason"): c["reason"], T("Recorded at"): c["recorded_at"],
                                    T("Recorded via"): c["recorded_via"]} for c in corr]),
                     hide_index=True, width="stretch")


def render_records():
    st.caption(T("Administration records: every stored reflection with its status, and every prompt and import. "
                 "Small-group suppression applies to the Faculty view and the downloads, not to this list."))
    statuses = status.record_statuses(store)
    exported = status.exported_ids(store)
    rows = [{T("ID"): r["reflection_id"], T("Set"): set_title(reflection_set(r)), T("Topic"): r["topic_id"],
             T("Source"): r["source"], T("Status"): T(status.LABELS[statuses[r["reflection_id"]]]),
             T("In an exported prompt"): T("yes") if r["reflection_id"] in exported else T("no"),
             T("Masked text"): r["masked_text"]} for r in store.reflections()]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    ids = store.export_ids()
    if ids:
        pick = st.selectbox(T("Exported prompts"), ids, index=len(ids) - 1, key="records_pick")
        man = store.get_export(pick)
        st.caption(T("Created {created} · {n} reflections ({ids}) · prompt `{prompt}` · context `{context}` · prompt "
                     "hash `{hash}` (computed by this app)", created=man["created_at"], n=len(man["reflections"]),
                     ids=", ".join(r["reflection_id"] for r in man["reflections"]), prompt=man["prompt_version"],
                     context=man["context_version"], hash=man["prompt_sha256"][:12]))
        st.code(store.get_prompt(pick), language=None, wrap_lines=True, height=200)
    simp = store.summary_imports()
    if simp:
        st.dataframe(pd.DataFrame([{T("Class summary"): i["summary_id"], T("Imported at"): i["imported_at"],
                                    T("Assistant"): T(i["assistant"]),
                                    T("Model (entered by user, not verified)"): i["model_name_entered_by_user"],
                                    T("Topics"): ", ".join(i["accepted"])} for i in simp]),
                     hide_index=True, width="stretch")


# ================================================================ page
{"student": render_student, "faculty": render_faculty, "manage": render_manage}[st.session_state.view]()

for _k in PERSIST:
    if st.session_state.get(_k) is not None:
        st.session_state[f"_keep_{_k}"] = st.session_state[_k]
