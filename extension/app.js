/* ClassPulse AI — Chrome extension UI (side panel and full page share this file).
 *
 * All rules and data live in the local Python helper (Chrome Native Messaging, host "edu.classpulse.host"), which
 * reuses the project's own modules and data folder. This file only displays results and sends the user's actions.
 * Local generation is requested through the helper; manual pasted replies remain available.
 * UI state is kept in chrome.storage.session (in memory, cleared when Chrome quits); only the language
 * preference is kept in chrome.storage.local. Official records are only ever written by the helper.
 */
"use strict";

const MODE = document.body.dataset.mode; // "panel" | "page"
const HOST = "edu.classpulse.host";
const VIEWS = ["student", "faculty", "manage"];
let LANG = "en";
const S = (key, vars) => window.ClassPulseI18n.t(LANG, key, vars);

// ------------------------------------------------------------------ DOM helpers (text only, never innerHTML)
function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "value") node.value = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false)
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  return node;
}
// append children, skipping null/undefined/false (conditional parts of a view)
function add(parent, ...kids) {
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) parent.append(kid);
  return parent;
}
const btn = (label, onclick, kind = "", extra = {}) =>
  el("button", { class: `btn ${kind}`.trim(), type: "button", onclick, ...extra }, label);
const note = (text, kind = "") => el("div", { class: `note ${kind}`.trim(), role: kind === "err" ? "alert" : null }, text);
const pill = (info) => el("span", { class: `pill ${info.status}` }, info.label);
const empty = (title, text) => el("div", { class: "empty" }, el("b", { text: title }), el("span", { class: "muted", text }));

function maskedBox(text, kind = "saved") {
  const box = el("div", { class: `textbox ${kind}` });
  for (const part of text.split(/(\[(?:NAME|PHONE|EMAIL)\])/)) {
    const m = part.match(/^\[(NAME|PHONE|EMAIL)\]$/);
    add(box, m ? el("span", { class: `tag ${m[1]}` }, part) : document.createTextNode(part));
  }
  return box;
}

// ------------------------------------------------------------------ state
const DEFAULT_STATE = {
  view: "student",
  student: { stage: "edit", topic: "T1", draft: "", preview: null, submitted: null, mine: [], error: "" },
  faculty: { set: null, mode: "overview", flash: null },
  manage: { set: null, copied: [], gotReply: [], reply: "", assistant: null, model: "", check: null, saved: null, error: "", batchSize: 5, localModel: "qwen3.5:35b-mlx", localRun: null, localState: "", localInfo: "" },
};
let state = structuredClone(DEFAULT_STATE);
let lastSaved = "";

async function loadState() {
  const { cp_state } = await chrome.storage.session.get("cp_state");
  if (cp_state) state = { ...structuredClone(DEFAULT_STATE), ...cp_state,
    student: { ...DEFAULT_STATE.student, ...cp_state.student },
    faculty: { ...DEFAULT_STATE.faculty, ...cp_state.faculty },
    manage: { ...DEFAULT_STATE.manage, ...cp_state.manage } };
  const { cp_lang, cp_last_root } = await chrome.storage.local.get(["cp_lang", "cp_last_root"]);
  LANG = cp_lang === "zh" ? "zh" : "en";
  conn.lastRoot = cp_last_root || "";
  const hash = new URLSearchParams(location.hash.slice(1));
  if (VIEWS.includes(hash.get("view"))) state.view = hash.get("view");
  if (hash.get("mode") === "review") state.faculty.mode = "review";
}
function saveState() {
  const json = JSON.stringify(state);
  if (json === lastSaved) return;
  lastSaved = json;
  chrome.storage.session.set({ cp_state: state });
}
chrome.storage.onChanged.addListener((changes, area) => {
  // The side panel and the full page share the task state; follow changes made in the other one.
  if (area === "session" && changes.cp_state && JSON.stringify(changes.cp_state.newValue) !== lastSaved) {
    state = changes.cp_state.newValue; lastSaved = JSON.stringify(state); render();
  }
  if (area === "local" && changes.cp_lang) { LANG = changes.cp_lang.newValue; cache.context = null; render(); }
});

// ------------------------------------------------------------------ connection to the local helper
const conn = { port: null, status: "connecting", error: "", hello: null, pending: new Map(), seq: 0, lastRoot: "" };

function classify(message) {
  const m = (message || "").toLowerCase();
  if (m.includes("not found")) return "not_installed";
  if (m.includes("forbidden")) return "forbidden";
  return "exited";
}

function connect() {
  conn.status = "connecting"; conn.error = "";
  try {
    conn.port = chrome.runtime.connectNative(HOST);
  } catch (e) {
    conn.port = null; conn.status = classify(e.message); conn.error = e.message; return;
  }
  conn.port.onMessage.addListener((msg) => {
    if (msg.type === "fatal") { // sent by the macOS launcher when it cannot start the helper
      conn.status = msg.code; conn.error = ""; conn.lastRoot = msg.project_root || conn.lastRoot; render(); return;
    }
    const p = conn.pending.get(msg.id);
    if (!p) return;
    conn.pending.delete(msg.id); clearTimeout(p.timer);
    msg.ok ? p.resolve(msg.result) : p.reject(Object.assign(new Error(msg.error.message), { code: msg.error.code }));
  });
  conn.port.onDisconnect.addListener(() => {
    const err = chrome.runtime.lastError ? chrome.runtime.lastError.message : "Disconnected";
    const known = ["no_folder_access", "no_python_env"].includes(conn.status); // keep the launcher's exact reason
    conn.port = null; conn.hello = null;
    if (!known) { conn.status = classify(err); conn.error = err; }
    for (const p of conn.pending.values()) { clearTimeout(p.timer); p.reject(Object.assign(new Error(err), { code: "disconnected" })); }
    conn.pending.clear(); render();
  });
}

function call(action, params = {}, timeoutMs = 60000) {
  if (!conn.port) connect();
  if (!conn.port) return Promise.reject(Object.assign(new Error(conn.error), { code: "disconnected" }));
  const id = `${Date.now()}-${++conn.seq}`;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      conn.pending.delete(id);
      reject(Object.assign(new Error(S("err_timeout")), { code: "timeout" }));
    }, timeoutMs);
    conn.pending.set(id, { resolve, reject, timer });
    conn.port.postMessage({ id, action, params: { ...params, lang: LANG } });
  });
}

async function hello() {
  try {
    conn.hello = await call("hello", {}, 20000);
    conn.status = "ok";
    chrome.storage.local.set({ cp_last_root: conn.hello.project_root });
    conn.lastRoot = conn.hello.project_root;
    if (conn.hello.masker.state === "loading" || conn.hello.masker.state === "not_started") pollMasker();
  } catch (e) {
    if (conn.status === "connecting") { conn.status = classify(e.message); conn.error = e.message; }
  }
  render();
}

async function pollMasker() {
  for (let i = 0; i < 240 && conn.port; i++) {
    await new Promise((r) => setTimeout(r, 1500));
    try {
      const m = await call("masker_status", {}, 10000);
      if (conn.hello) conn.hello.masker = m;
      if (m.state !== "loading" && m.state !== "not_started") { render(); return; }
    } catch { return; }
  }
}

function reconnect() {
  if (conn.port) { try { conn.port.disconnect(); } catch { /* already closed */ } conn.port = null; }
  connect(); render(); hello();
}

// ------------------------------------------------------------------ navigation between panel and full page
function openPage(view, extra = "") {
  saveState();
  chrome.tabs.create({ url: chrome.runtime.getURL(`page.html#view=${view}${extra}`) });
}
async function openPanel() {
  saveState();
  const win = await chrome.windows.getCurrent();
  await chrome.sidePanel.open({ windowId: win.id });
}
const toPage = (view, labelKey, extra = "") =>
  MODE === "panel" ? btn(S(labelKey), () => openPage(view, extra), "link", { "data-goto": view }) : null;

// ------------------------------------------------------------------ cached data
const cache = { context: null };
async function getContext() {
  if (!cache.context) cache.context = await call("context");
  return cache.context;
}

// ------------------------------------------------------------------ render
let renderSeq = 0;
function render() {
  saveState();
  const seq = ++renderSeq;
  const app = document.getElementById("app");
  document.documentElement.lang = LANG === "zh" ? "zh-CN" : "en";
  const body = el("main", { id: "view" });
  app.replaceChildren(header(), ...[connectionNotice()].filter(Boolean), nav(), body, about());
  if (conn.status !== "ok") return;
  const views = { student: viewStudent, faculty: viewFaculty, manage: viewManage };
  views[state.view](body).catch((e) => {
    if (seq !== renderSeq) return;
    body.replaceChildren(note(S("err_generic", { message: e.message }), "err"),
                         btn(S("retry"), reconnect));
  });
}
const stillCurrent = (seq) => seq === renderSeq;

function header() {
  const status = { ok: ["ok", S("conn_ok")], connecting: ["busy", S("conn_connecting")] }[conn.status]
    || ["bad", S("conn_bad")];
  const langSeg = el("div", { class: "seg small", role: "group", "aria-label": "Language / 语言" },
    ...[["en", "English"], ["zh", "中文"]].map(([code, label]) => btn(label, () => {
      LANG = code; cache.context = null; chrome.storage.local.set({ cp_lang: code }); render();
    }, "", { "aria-pressed": String(LANG === code) })));
  return el("header", {},
    el("div", { class: "top" },
      el("div", { class: "brand" }, el("span", { class: "dot" }), "ClassPulse AI"),
      el("span", { class: `conn ${status[0]}`, id: "conn-status" }, el("span", { class: "led" }), status[1]),
      langSeg,
      MODE === "panel" ? btn(S("open_full_page"), () => openPage(state.view), "link", { id: "open-page" })
                       : btn(S("open_side_panel"), openPanel, "link", { id: "open-panel" })),
    el("p", { class: "tagline" }, S("tagline")));
}

function connectionNotice() {
  if (conn.status === "ok") {
    // the masking model matters only where reflections are masked (Student, and loading data sets in Manage)
    const m = state.view !== "faculty" && conn.hello && conn.hello.masker;
    if (m && m.state === "failed") return el("div", {}, note(S("masker_failed", { error: m.error }), "err"),
      el("p", { class: "muted small" }, S("masker_failed_fix", { root: conn.lastRoot || S("project_folder") })),
      btn(S("retry"), reconnect));
    if (m && (m.state === "loading" || m.state === "not_started")) return note(S("masker_loading"));
    if (m && m.test_mode) return note(S("masker_test_mode"), "warn");
    return null;
  }
  if (conn.status === "connecting") return note(S("conn_connecting_long"));
  const root = conn.lastRoot || S("project_folder");
  const fix = { not_installed: S("fix_not_installed", { root }), forbidden: S("fix_forbidden", { root }),
                exited: S("fix_exited", { root }), no_folder_access: S("fix_no_folder_access", { root }),
                no_python_env: S("fix_no_python_env", { root }) }[conn.status];
  return el("div", { id: "conn-help" },
    note(S(`conn_${conn.status}`), "err"),
    el("p", { class: "small" }, fix),
    conn.error ? el("p", { class: "muted small" }, S("conn_detail", { detail: conn.error })) : null,
    btn(S("retry"), reconnect, "primary", { id: "retry" }));
}

function about() {
  return el("details", { class: "more", id: "about" }, el("summary", {}, S("about")),
    el("ul", { class: "plain small" }, ...["about_manual", "about_masking", "about_local", "about_accounts", "about_grading"]
      .map((k) => el("li", {}, S(k)))));
}

function nav() {
  return el("nav", { class: "seg", role: "group", "aria-label": S("view_label") },
    ...VIEWS.map((v) => btn(S(`view_${v}`), () => { state.view = v; render(); }, "",
      { "aria-pressed": String(state.view === v), "data-view": v })));
}

// ================================================================== Student
async function viewStudent(root) {
  const seq = renderSeq;
  const ctx = await getContext();
  if (!stillCurrent(seq)) return;
  const st = state.student;
  const masker = conn.hello ? conn.hello.masker.state : "loading";
  const topic = ctx.topics.find((t) => t.topic_id === st.topic) || ctx.topics[0];
  add(root, el("h1", {}, S("student_title")), el("p", { class: "muted" }, S("student_intro")));

  if (st.stage === "submitted" && st.submitted) {
    const statuses = await call("student_statuses", { ids: [st.submitted] });
    add(root, el("div", { class: "card", id: "submitted" },
      el("p", {}, el("b", {}, S("submitted_as", { rid: st.submitted })), " ",
        pill(statuses[st.submitted] || { status: "awaiting", label: S("status_awaiting") })),
      el("p", {}, S("next_steps")),
      btn(S("write_another"), () => { Object.assign(st, { stage: "edit", draft: "", preview: null, submitted: null }); render(); },
        "primary", { id: "write-another" })));
  } else {
    const sel = el("select", { id: "topic", disabled: st.stage === "preview", onchange: (e) => { st.topic = e.target.value; render(); } },
      ...ctx.topics.map((t) => el("option", { value: t.topic_id, selected: t.topic_id === topic.topic_id },
        `${t.topic_id} · ${t.title}`)));
    add(root, el("label", { class: "field", for: "topic" }, S("course_topic")), sel,
      el("ul", { class: "plain muted small" }, ...topic.objectives.map((o) => el("li", {}, o.text))),
      el("p", { class: "muted small" }, S("objectives_draft")));
  }

  if (st.stage === "edit") {
    const ta = el("textarea", { id: "draft", rows: 7, placeholder: S("draft_placeholder"),
      oninput: (e) => { st.draft = e.target.value; saveState(); } });
    ta.value = st.draft;
    const isExample = ctx.examples.some((x) => x.text === st.draft);
    add(root, el("label", { class: "field", for: "draft" }, S("your_reflection")), ta,
      isExample ? el("p", { class: "muted small", id: "example-note" }, S("example_note")) : null,
      st.error ? note(st.error, "err") : null,
      el("div", { class: "row" },
        btn(S("preview"), previewReflection, "primary", { id: "preview", disabled: masker !== "ready" }),
        btn(S("try_example"), () => {
          const ex = ctx.examples.find((x) => x.topic_id === st.topic) || ctx.examples[0];
          st.topic = ex.topic_id; st.draft = ex.text; st.error = ""; render();
        }, "link", { id: "example" })),
      masker !== "ready" && masker !== "failed" ? el("p", { class: "muted small" }, S("preview_waits_for_model")) : null);
  } else if (st.stage === "preview" && st.preview) {
    const p = st.preview;
    add(root, el("div", { class: "compare", id: "compare" },
      el("div", {}, el("h3", {}, S("your_original")), el("p", { class: "muted small" }, S("original_note")),
        maskedBox(st.draft, "original")),
      el("div", {}, el("h3", {}, S("text_to_save")), el("p", { class: "muted small" }, S("saved_note")),
        maskedBox(p.masked_text, "saved"))),
      p.out_of_scope.length ? note(S("out_of_scope", { items: p.out_of_scope.map((x) => `'${x.text}' (${x.tag})`).join(", ") }), "warn") : null,
      p.duplicate_of ? note(S("duplicate", { rid: p.duplicate_of })) : null,
      st.error ? note(st.error, "err") : null,
      el("div", { class: "row" },
        btn(S("submit"), submitReflection, "primary", { id: "submit", disabled: !!p.duplicate_of }),
        btn(S("back_to_edit"), () => { st.stage = "edit"; st.preview = null; st.error = ""; render(); }, "", { id: "back" })));
  }

  if (st.mine.length) {
    const statuses = await call("student_statuses", { ids: st.mine });
    if (!stillCurrent(seq)) return;
    add(root, el("h2", {}, S("my_submissions")),
      el("ul", { class: "plain", id: "mine" }, ...st.mine.map((rid) => el("li", {}, `${rid} `,
        pill(statuses[rid] || { status: "awaiting", label: S("status_awaiting") })))));
  }
}

async function previewReflection() {
  const st = state.student;
  st.error = "";
  if (!st.draft.trim()) { st.error = S("write_first"); render(); return; }
  try {
    st.preview = await call("student_preview", { topic_id: st.topic, text: st.draft }, 300000);
    st.stage = "preview";
  } catch (e) { st.error = e.message; }
  render();
}

async function submitReflection(ev) {
  ev.target.disabled = true; // a second click cannot submit twice; the helper also refuses duplicates
  const st = state.student;
  try {
    const r = await call("student_submit", { token: st.preview.token });
    Object.assign(st, { stage: "submitted", submitted: r.reflection_id, preview: null, draft: "", error: "" });
    st.mine = [...st.mine, r.reflection_id];
  } catch (e) {
    st.error = e.message;
    if (e.code === "preview_expired") { st.stage = "edit"; st.preview = null; }
  }
  render();
}

// ================================================================== Faculty
async function viewFaculty(root) {
  return state.faculty.mode === "review" ? viewReview(root) : viewOverview(root);
}

function kpi(label, value, help) {
  return el("div", { class: "kpi", title: help || null }, el("div", { class: "label" }, label),
    el("div", { class: "value" }, value === null || value === undefined ? "—" : String(value)));
}

async function viewOverview(root) {
  const seq = renderSeq;
  const f = state.faculty;
  const ov = await call("faculty_overview", { set: f.set });
  if (!stillCurrent(seq)) return;
  add(root, el("h1", {}, S("overview_title")), el("p", { class: "muted" }, S("overview_intro")));
  if (!ov.set) { add(root, empty(S("no_reflections"), S("no_reflections_hint"))); return; }
  f.set = ov.set;
  add(root, el("label", { class: "field", for: "set" }, S("class_or_set")),
    el("select", { id: "set", onchange: (e) => { f.set = e.target.value; render(); } },
      ...ov.sets.map((s) => el("option", { value: s.id, selected: s.id === ov.set }, s.title))));
  if (ov.demo_sources.length) add(root, note(S("demo_note", {
    source: ov.demo_sources.map((d) => S(d.local ? "local_source_line" : "source_line", d)).join("; ") })));
  const t = ov.totals;
  add(root, el("div", { class: "grid4", id: "kpis" },
    kpi(S("kpi_submitted"), t.submitted, S("kpi_submitted_help", { k: ov.k })),
    kpi(S("kpi_awaiting"), t.awaiting_analysis),
    kpi(S("kpi_review"), t.needs_review),
    kpi(S("kpi_shown"), t.included_in_shown_topics, S("kpi_shown_help", { k: ov.k }))),
    t.withheld_note ? el("p", { class: "muted small", id: "withheld" }, t.withheld_note) : null);

  // needs attention
  const att = el("div", { class: "card", id: "attention" });
  const draftPending = ov.draft && ov.draft.fresh && !ov.draft.review;
  if (t.needs_review) add(att, el("div", { class: "row" }, el("span", {}, S("att_review", { n: t.needs_review })),
    btn(S("review_pending", { n: t.needs_review }), () => { f.mode = "review"; render(); }, "primary", { id: "go-review" })));
  if (t.awaiting_rerun) add(att, el("p", {}, S("att_rerun", { n: t.awaiting_rerun })));
  if (draftPending) add(att, el("p", {}, S("att_draft")));
  if (!t.needs_review && !t.awaiting_rerun && !draftPending) add(att, el("p", {}, S("att_none")));
  const waiting = t.awaiting_analysis - t.awaiting_rerun;
  if (waiting) add(att, el("p", { class: "muted small" }, S("att_waiting", { n: waiting })));
  add(root, el("h2", {}, S("needs_attention")), att);

  // main learning issues
  add(root, el("h2", {}, S("main_issues")));
  if (!ov.topics.length) {
    const neverAnalysed = t.submitted !== null && t.submitted === t.awaiting_analysis && !t.needs_review;
    add(root, neverAnalysed ? empty(S("waiting_title"), S("waiting_text")) : empty(S("not_enough_title"), S("not_enough_text", { k: ov.k })));
  }
  for (const tp of ov.topics) add(root, topicCard(tp));
  if (ov.hidden_topics.length) add(root, el("p", { class: "muted small", id: "hidden-topics" },
    S("not_shown", { k: ov.k, topics: ov.hidden_topics.map((h) => `${h.topic_id} · ${h.title}`).join(", ") })));
  if (ov.topics.length) add(root, toPage("faculty", "charts_full_page"));

  // class summary draft
  add(root, el("h2", {}, S("summary_draft")), summaryCard(ov));

  if (MODE === "page") await overviewRecords(root, ov);
  else add(root, el("p", {}, toPage("faculty", "records_full_page", "&section=records")));
}

function topicCard(tp) {
  const card = el("div", { class: "card topic", "data-topic": tp.topic_id },
    el("h3", {}, `${tp.topic_id} · ${tp.title}`),
    el("p", { class: "muted small" }, S("topic_caption", { n: tp.valid, accepted: tp.accepted_after_review })),
    el("b", {}, S("recurring")),
    tp.recurring.length ? el("ul", { class: "plain" }, ...tp.recurring.map((r) => el("li", {}, S("recurring_item", { signal: r.title, n: r.n, total: tp.valid }))))
      : el("p", {}, S("none_rule")));
  if (MODE === "page") {
    const max = Math.max(1, ...tp.signals.map((s) => s.n));
    add(card, el("b", {}, S("signal_counts")),
      ...tp.signals.map((s) => el("div", { class: "bar-row" }, el("span", {}, s.title),
        el("div", { class: "bar-track" }, el("div", { class: "bar", style: `width:${(100 * s.n) / max}%` })),
        el("span", {}, String(s.n)))),
      el("p", { class: "muted small" }, S("objectives_referenced", {
        list: Object.entries(tp.objectives).map(([o, n]) => `${o}: ${n}`).join(", ") || S("none") })));
  }
  if (tp.draft) {
    const d = tp.draft;
    add(card, el("details", { class: "more", open: MODE === "page" },
      el("summary", {}, S("ai_draft_label")),
      el("b", {}, S("main_themes")),
      el("ul", { class: "plain" }, ...d.themes.map((th) => el("li", {}, el("b", {}, th.theme), `: ${th.explanation}`,
        el("div", { class: "muted small" }, S("based_on", { signals: th.signal_titles.join(", ") || S("none"), ids: th.supporting_reflection_ids.join(", ") }))))),
      el("b", {}, S("teaching_suggestions")),
      el("ul", { class: "plain" }, ...d.suggestions.map((sg) => el("li", {}, sg.suggestion,
        el("div", { class: "muted small" }, S("for_theme", { theme: sg.for_theme, ids: sg.supporting_reflection_ids.join(", ") }))))),
      el("b", {}, S("faculty_judgement")),
      el("ul", { class: "plain" }, ...d.judgement.map((fj) => el("li", {}, fj.question,
        el("div", { class: "muted small" }, S("why", { why: fj.why, ids: fj.supporting_reflection_ids.join(", ") })))))));
  }
  if (MODE === "page") {
    add(card, el("details", { class: "more" }, el("summary", {}, S("evidence")),
      tableOf([S("col_id"), S("col_signal"), S("col_quote")], tp.evidence.map((e) => [e.reflection_id, e.title, e.quote]))),
      el("details", { class: "more" }, el("summary", {}, S("paraphrases")),
        el("ul", { class: "plain" }, ...tp.paraphrases.map((p) => el("li", {}, `${p.reflection_id} ${p.text}`)))));
  }
  return card;
}

function summaryCard(ov) {
  const card = el("div", { class: "card", id: "summary-card" }, el("p", { class: "muted small" }, S("ai_draft_label")));
  const d = ov.draft;
  if (!d) { add(card, el("p", {}, S("no_draft"))); return card; }
  if (!d.fresh) { add(card, note(S("stale_draft", { id: d.import_id }), "warn")); return card; }
  add(card, el("p", {}, S(d.local ? "local_draft_source" : "draft_source", { at: d.imported_at, assistant: d.assistant, model: d.model, prompt: d.prompt_version })));
  if (d.rejected_parts) add(card, el("p", { class: "muted small" }, S("draft_rejected_parts", { n: d.rejected_parts })));
  add(card, evidenceCard(d.evidence_review, d.import_id));
  if (d.review) { add(card, el("p", {}, S("draft_decision", { at: d.review.at, decision: d.review.decision_label, note: d.review.note }))); return card; }
  const radios = el("div", { class: "radio-row" }, ...ov.summary_decisions.map((x) =>
    el("label", {}, el("input", { type: "radio", name: "sum-decision", value: x.id,
      checked: state.faculty.summaryDraftId === d.import_id && state.faculty.summaryDecision === x.id,
      disabled: x.id === "use as a starting point" && d.evidence_review?.state !== "completed",
      onchange: () => { state.faculty.summaryDraftId = d.import_id; state.faculty.summaryDecision = x.id; saveState(); } }), x.label)));
  const noteInput = el("input", { type: "text", id: "sum-note",
    value: state.faculty.summaryDraftId === d.import_id ? state.faculty.summaryNote || "" : "",
    oninput: (e) => { state.faculty.summaryDraftId = d.import_id; state.faculty.summaryNote = e.target.value; saveState(); } });
  const msg = el("div", {});
  add(card, el("b", {}, S("your_decision")), radios, el("label", { class: "field", for: "sum-note" }, S("note_required")), noteInput, msg,
    btn(S("record_decision"), async () => {
      const chosen = radios.querySelector("input:checked");
      try {
        await call("summary_decide", { import_id: d.import_id, decision: chosen ? chosen.value : "", note: noteInput.value });
        render();
      } catch (e) { msg.replaceChildren(note(e.message, "err")); }
    }, "primary", { id: "record-decision" }));
  return card;
}

let evidencePollTimer = null;
function scheduleEvidencePoll(id) {
  clearTimeout(evidencePollTimer);
  evidencePollTimer = setTimeout(async () => {
    try {
      const r = await call("evidence_review_status", { review_id: id });
      if (state.view === "faculty") render();
      else if (r.state === "running") scheduleEvidencePoll(id);
    } catch (e) { console.warn(e.message); }
  }, 2000);
}
function evidenceCard(r, importId = null) {
  const card = el("div", { class: "card", id: "evidence-review" }, el("h3", {}, S("audit_title")),
    el("p", { class: "muted small" }, S("audit_limit")));
  const status = r ? r.state : "not_run";
  add(card, note(S("audit_state_" + status), status === "completed" ? "" : "warn"));
  if (r) {
    add(card, el("p", { class: "muted small" }, S("audit_progress", { done: r.completed_items, total: r.total_items, model: r.model })));
    if (r.snapshot_origin === "current_sources_for_legacy_export") add(card, el("p", { class: "muted small" }, S("audit_legacy")));
    if (r.error) add(card, note(r.error, "err"));
    if (status === "completed") {
      add(card, el("p", { id: "audit-recommendation" }, S(r.recommendation === "do not use" ? "audit_recommend_no" : "audit_recommend_start")),
        el("p", { class: "muted small" }, S("audit_time", { seconds: r.elapsed_seconds, id: r.review_id })));
      for (const it of r.findings) {
        const issue = it.verdict !== "supported" || it.source_checks.some((c) => c.relation !== "supports");
        add(card, el("details", { class: "more", open: issue },
          el("summary", {}, `${it.item_id} · ${S("audit_verdict_" + it.verdict)}`),
          el("p", {}, Object.values(it.text).join(" — ")), el("p", {}, it.reason),
          ...it.source_checks.map((c) => el("div", { class: "textbox small" },
            el("b", {}, `${c.reflection_id} · ${S("audit_relation_" + c.relation)}`),
            el("p", {}, `“${c.quote}”`), el("p", {}, c.reason)))));
      }
    }
    if (status === "running" && importId) scheduleEvidencePoll(r.review_id);
  }
  if (importId && status !== "running") {
    const message = el("div", {});
    add(card, btn(S(r ? "audit_rerun" : "audit_start"), async () => {
      try {
        const job = await call("evidence_review_start", { import_id: importId, rerun: !!r });
        if (job.state === "running") scheduleEvidencePoll(job.review_id);
        render();
      } catch (e) { message.replaceChildren(note(e.message, "err")); }
    }, "", { id: "start-evidence-review" }), message);
  }
  return card;
}

function tableOf(headers, rows) {
  return el("div", { class: "table-wrap" }, el("table", {},
    el("thead", {}, el("tr", {}, ...headers.map((h) => el("th", {}, h)))),
    el("tbody", {}, ...rows.map((r) => el("tr", {}, ...r.map((c) => el("td", {}, c)))))));
}

async function overviewRecords(root, ov) {
  const [rec, log] = await Promise.all([call("records"), call("review_log")]);
  add(root, el("h2", { id: "records" }, S("records_title")),
    tableOf([S("col_batch"), S("col_imported"), S("col_assistant"), S("col_model"), S("col_corrections")],
      rec.imports.map((i) => [i.batch_id, i.imported_at, i.assistant, i.model_name_entered_by_user, String(i.corrections)])),
    el("h2", {}, S("review_decisions")),
    log.items.length ? el("div", {}, ...log.items.map((x) => el("details", { class: "more" },
      el("summary", {}, `${x.reflection_id} · ${x.decision_label} · ${x.at}`),
      el("p", {}, S("reviewer_reason", { note: x.note })),
      el("p", { class: "muted small" }, S("held_because", { reasons: x.held_because.join("; ") })),
      el("pre", { class: "textbox small" }, JSON.stringify(x.ai_output, null, 2))))) : el("p", { class: "muted" }, S("none")),
    btn(S("download_summary"), async () => {
      const data = await call("export_summary", { set: ov.set });
      const a = el("a", { href: URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" })),
                          download: "classpulse_summary.json" });
      a.click(); URL.revokeObjectURL(a.href);
    }, "", { id: "download-summary" }),
    el("p", { class: "muted small" }, S("suppression_footer", { k: ov.k })));
  if (new URLSearchParams(location.hash.slice(1)).get("section") === "records")
    document.getElementById("records").scrollIntoView();
}

async function viewReview(root) {
  const seq = renderSeq;
  const f = state.faculty;
  const q = await call("review_queue");
  if (!stillCurrent(seq)) return;
  add(root, btn(S("back_overview"), () => { f.mode = "overview"; f.flash = null; render(); }, "link", { id: "back-overview" }),
    el("h1", {}, S("review_title")), el("p", { class: "muted" }, S("review_intro")));
  if (f.flash) add(root, note(f.flash.text, f.flash.kind));
  if (!q.items.length) { add(root, empty(S("review_empty"), S("review_empty_hint"))); return; }
  const it = q.items[0];
  const reason = el("input", { type: "text", id: "review-note" });
  const decide = (decision) => async () => {
    try {
      await call("review_decide", { reflection_id: it.reflection_id, decision, note: reason.value });
      f.flash = { kind: "ok", text: S(decision === "accepted" ? "accepted_msg" : "excluded_msg", { rid: it.reflection_id }) };
    } catch (e) { f.flash = { kind: "err", text: e.message }; }
    render();
  };
  const signals = MODE === "page"
    ? tableOf([S("col_signal"), S("col_evidence"), S("col_found")], it.ai.signals.map((s) => [s.title, s.evidence, s.found ? `✓ ${S("yes")}` : `✗ ${S("no")}`]))
    : el("ul", { class: "plain" }, ...it.ai.signals.map((s) => el("li", {}, el("b", {}, s.title), `: “${s.evidence}” — `,
        s.found ? `✓ ${S("found")}` : `✗ ${S("not_found")}`)));
  add(root, el("div", { class: "card", id: "review-card" },
    el("h3", {}, S("item_of", { n: q.items.length, rid: it.reflection_id, set: it.set })),
    el("b", {}, S("why_review")), el("ul", { class: "plain" }, ...it.reasons.map((r) => el("li", {}, r))),
    el("div", { class: "compare" },
      el("div", {}, el("h3", {}, S("reflection")), el("p", { class: "muted small" }, S("reflection_note")), maskedBox(it.masked_text)),
      el("div", {}, el("h3", {}, S("ai_judgement")), el("p", { class: "muted small" }, S("ai_judgement_note")),
        el("div", { class: "textbox" },
          el("p", {}, S("ai_topic", { ai: it.ai.topic_id, selected: it.ai.selected_topic_id })),
          el("p", {}, S("ai_objectives", { list: it.ai.objective_ids.join(", ") || S("none") })),
          el("p", {}, S("ai_paraphrase", { text: it.ai.paraphrase })),
          it.ai.review_reason ? el("p", {}, S("ai_note", { text: it.ai.review_reason })) : null))),
    el("b", {}, S("signals_evidence")), signals,
    el("label", { class: "field", for: "review-note" }, S("reviewer_reason_label")), reason,
    el("div", { class: "row" }, btn(S("accept"), decide("accepted"), "primary", { id: "accept" }),
      btn(S("exclude"), decide("excluded"), "", { id: "exclude" }))));
  add(root, toPage("faculty", "history_full_page", "&section=records"));
}

// ================================================================== Manage analysis
async function viewManage(root) {
  const seq = renderSeq;
  const m = state.manage;
  const ms = await call("manage_state", { set: m.set });
  if (!stillCurrent(seq)) return;
  m.set = ms.set;
  add(root, el("h1", {}, S("manage_title")), el("p", { class: "muted" }, S("manage_intro")));
  add(root, localCard(ms.batch));
  if (m.saved) add(root, savedCard(m.saved));
  if (m.error) add(root, note(m.error, "err"));

  const b = ms.batch;
  const hasReply = !!m.reply.trim();
  const ready = !!m.assistant && !!m.model.trim();
  const checkOk = !!(m.check && m.check.text === m.reply && !m.check.report.errors.length);
  const checkFailed = !!(m.check && m.check.text === m.reply && m.check.report.errors.length);
  const done = [!!b || hasReply, hasReply || (b && m.copied.includes(b.batch_id)),
                hasReply || (b && m.gotReply.includes(b.batch_id)), hasReply && ready, checkOk, false];
  const current = done.indexOf(false) + 1;
  // keepOpen: a finished step that stays open (the check report, so problems are visible before saving)
  const step = (n, title, summary, body, reopen = false, keepOpen = false) => {
    const isDone = n < current && !reopen, isCur = n === current || reopen;
    return el("details", { class: `step ${isCur ? "current" : ""}`, open: isCur || keepOpen, "data-step": n },
      el("summary", {}, el("span", { class: "mark", "aria-hidden": "true" }, isDone ? "✓" : isCur ? "→" : "○"),
        el("span", {}, `${n} · ${title}`),
        el("span", { class: "muted small" }, isDone && summary ? `— ${summary}` : isCur ? `· ${reopen ? S("fix_here") : S("current_step")}` : "")),
      el("div", { class: "body" }, ...body));
  };

  // 1
  const nextSize = Math.min(ms.next_batch_size, m.batchSize || 5);
  const body1 = [];
  if (!ms.pending_sets.length) body1.push(el("p", {}, S("nothing_waiting")));
  else {
    body1.push(el("label", { class: "field", for: "batch-size" }, S("batch_size")),
      el("select", { id: "batch-size", onchange: (e) => { m.batchSize = Number(e.target.value); saveState(); render(); } },
        ...[1, 2, 5, 10, 25].map((n) => el("option", { value: n, selected: n === (m.batchSize || 5) }, String(n)))));
    body1.push(el("label", { class: "field", for: "export-set" }, S("reflection_set")),
      el("select", { id: "export-set", onchange: (e) => { m.set = e.target.value; render(); } },
        ...ms.pending_sets.map((s) => el("option", { value: s.id, selected: s.id === ms.set }, S("set_waiting", { set: s.title, n: s.n })))));
    if (ms.set === "eval") body1.push(note(S("eval_warning", { version: ms.frozen_prompt }), "warn"));
    if (b) body1.push(el("p", {}, S("batch_exists", { id: b.batch_id, n: b.waiting })),
      btn(S("new_prompt_instead"), createBatch, "", { id: "new-prompt" }));
    else body1.push(el("p", { class: "muted small" }, S("next_prompt", { n: nextSize, total: ms.pending, max: ms.max_batch })),
      btn(S("create_prompt", { n: nextSize }), createBatch, "primary", { id: "create-prompt" }));
  }
  add(root, step(1, S("step1"), b ? S("step1_done", { id: b.batch_id, n: b.n }) : S("step1_not_needed"), body1));

  // 2
  const body2 = [];
  if (b) {
    const ta = el("textarea", { class: "code", readonly: true, id: "prompt-text", rows: 8 }); ta.value = b.prompt;
    body2.push(el("p", { class: "muted small" }, S("prompt_caption", { id: b.batch_id, n: b.n, prompt: b.prompt_version })), ta,
      el("div", { class: "row" },
        btn(S("copy_prompt"), async (ev) => { await copyText(b.prompt, ta); ev.target.textContent = S("copied_ok"); mark("copied", b.batch_id); },
          "primary", { id: "copy-prompt" }),
        btn(S("i_copied"), () => { mark("copied", b.batch_id); render(); }, "", { id: "i-copied" })),
      el("details", { class: "more" }, el("summary", {}, S("technical_details")),
        el("p", { class: "muted small" }, S("tech_line", { created: b.created_at, ids: b.reflection_ids.join(", "), context: b.context_version, hash: b.prompt_hash }))));
  } else body2.push(el("p", { class: "muted" }, S("create_first")));
  add(root, step(2, S("step2"), S("copied"), body2));

  // 3
  add(root, step(3, S("step3"), S("reply_received"), [el("p", {}, S("step3_text")),
    b ? btn(S("i_have_reply"), () => { mark("gotReply", b.batch_id); render(); }, "primary", { id: "have-reply" }) : null]));

  // 4
  const replyTa = el("textarea", { id: "reply", rows: 7, disabled: m.localState === "running", oninput: (e) => { m.reply = e.target.value; m.localRun = null; m.localState = ""; saveState(); } });
  replyTa.value = m.reply;
  const radios = el("div", { class: "radio-row", id: "assistant" }, ...ms.assistants.map((a) => el("label", {},
    el("input", { type: "radio", name: "assistant", value: a.id, disabled: m.localState === "running", checked: m.assistant === a.id,
                  onchange: () => { m.assistant = a.id; m.localRun = null; saveState(); } }), a.label)));
  const model = el("input", { type: "text", id: "model", disabled: m.localState === "running", value: m.model, oninput: (e) => { m.model = e.target.value; m.localRun = null; saveState(); } });
  add(root, step(4, S("step4"), m.assistant ? `${m.assistant}, ${m.model || "?"}` : "", [
    el("label", { class: "field" }, S("assistant_used")), radios,
    el("label", { class: "field", for: "model" }, S("model_name")), model,
    el("p", { class: "muted small" }, S(m.localRun ? "local_source_note" : "model_unverified")),
    el("label", { class: "field", for: "reply" }, S("ai_reply")), replyTa,
    el("p", { class: "muted small" }, S("reply_kinds")),
    btn(S("continue_to_check"), () => render(), "", { id: "continue-check" })], checkFailed));

  // 5
  const body5 = [btn(S("check_reply"), checkReply, current === 5 ? "primary" : "", { id: "check" })];
  if (m.check && m.check.text !== m.reply) body5.push(el("p", { class: "muted small" }, S("reply_changed")));
  else if (m.check) body5.push(checkReport(m.check.report));
  add(root, step(5, S("step5"), S("checked"), body5, false, checkOk));

  // 6
  const body6 = [];
  if (checkOk && m.check.report.can_save) {
    const r = m.check.report;
    const source = m.localRun ? `Ollama (local), ${m.model}`
      : `${m.assistant || "?"}, ${S("model_as_entered", { model: m.model.trim() || "?" })}`;
    body6.push(el("p", { id: "will-save" }, r.kind === "summary"
      ? S("will_save_summary", { n: r.counts.topics, source })
      : S("will_save", { passed: r.counts.passed, review: r.counts.review, rejected: r.counts.rejected, missing: r.counts.missing, source })),
      ready ? null : el("p", { class: "muted small" }, S("need_source")),
      btn(r.kind === "summary" ? S("save_summary", { n: r.counts.topics }) : S("save_n", { n: r.counts.passed + r.counts.review }),
        saveReply, "primary", { id: "save" }));
  } else body6.push(el("p", { class: "muted small" }, S("check_first")));
  add(root, step(6, S("step6"), "", body6));

  // more
  add(root, el("h2", {}, S("more")), await summaryPromptCard());
  if (MODE === "page") { await setupSection(root); await correctionsSection(root); await recordsSection(root); }
  else add(root, el("div", { class: "card" },
    el("p", { class: "muted small" }, S("more_full_page")),
    toPage("manage", "setup_full_page", "&section=setup"), el("br"),
    toPage("manage", "corrections_full_page", "&section=corrections"), el("br"),
    toPage("manage", "records_full_page", "&section=records")));
  const section = new URLSearchParams(location.hash.slice(1)).get("section");
  if (MODE === "page" && section && document.getElementById(section)) document.getElementById(section).scrollIntoView();
}

let localPollTimer = null;
function localCard(batch) {
  const m = state.manage;
  const models = ["qwen3.5:35b-mlx", "muse-glimmer:30b-mlx", "qwen3:30b", "deepseek-r1:32b"];
  return el("div", { class: "card", id: "local-card" }, el("h3", {}, S("local_title")),
    el("p", { class: "muted small" }, S("local_intro")),
    el("label", { class: "field", for: "local-model" }, S("local_model")),
    el("select", { id: "local-model", disabled: m.localState === "running", onchange: (e) => { m.localModel = e.target.value; saveState(); } },
      ...models.map((x) => el("option", { value: x, selected: x === m.localModel }, x))),
    el("div", { class: "row" },
      btn(S("local_connect"), async () => {
        try {
          const info = await call("local_models");
          m.localInfo = { key: "local_connected", vars: { version: info.version, models: info.models.map((x) => x.name).join(", ") } };
        } catch (e) { m.localInfo = e.message; }
        render();
      }, "", { id: "local-connect" }),
      btn(S("local_analyze"), () => startLocal("analysis", batch.batch_id), "primary",
        { id: "local-analyze", disabled: !batch || m.localState === "running" })),
    m.localInfo ? note(typeof m.localInfo === "object" ? S(m.localInfo.key, m.localInfo.vars) : m.localInfo) : null,
    m.localState === "running" ? note(S(m.localPhase === "evidence_review" ? "audit_auto_running" : "local_running")) : null,
    m.localRun && m.localState === "running" ? btn(S("local_resume"), pollLocal, "", { id: "local-resume" }) : null,
    m.localRun && m.localState === "completed" ? note(S("local_generated")) : null);
}
async function startLocal(kind, exportId) {
  const m = state.manage;
  m.error = "";
  try {
    const job = await call("local_start", { kind, export_id: exportId, model: m.localModel });
    m.localRun = job.run_id; m.localState = "running"; m.localPhase = "generation"; m.saved = null;
    saveState(); render();
    clearTimeout(localPollTimer); localPollTimer = setTimeout(pollLocal, 1500);
  } catch (e) { m.error = e.message; render(); }
}
async function pollLocal() {
  const m = state.manage, id = m.localRun;
  if (!id || m.localState !== "running") return;
  clearTimeout(localPollTimer);
  try {
    const job = await call("local_status", { run_id: id });
    if (m.localRun !== id) return;
    if (job.state === "running") {
      if (m.localPhase !== job.phase) { m.localPhase = job.phase; saveState(); render(); }
      localPollTimer = setTimeout(pollLocal, 1500); return;
    }
    m.localState = job.state;
    if (job.state === "completed") {
      m.reply = job.reply; m.assistant = "Ollama (local)"; m.model = job.model;
      m.check = { text: job.reply, report: job.report };
      m.localInfo = job.report.evidence_review
        ? { key: "local_summary_timing", vars: { generation: job.elapsed_seconds, review: job.report.evidence_review.elapsed_seconds || 0 } }
        : { key: "local_timing", vars: { seconds: job.elapsed_seconds, model: job.model } };
    } else { m.error = job.error; }
    saveState(); render();
  } catch (e) { m.error = e.message; saveState(); render(); }
}

function mark(list, id) { if (!state.manage[list].includes(id)) state.manage[list] = [...state.manage[list], id]; saveState(); }

async function copyText(text, ta) {
  try { await navigator.clipboard.writeText(text); }
  catch { ta.focus(); ta.select(); document.execCommand("copy"); }
}

async function createBatch() {
  state.manage.error = "";
  try { await call("manage_create_batch", { set: state.manage.set, batch_size: state.manage.batchSize || 5 }); state.manage.saved = null; }
  catch (e) { state.manage.error = e.message; }
  render();
}

async function checkReply() {
  const m = state.manage;
  m.saved = null;
  if (!m.reply.trim()) { m.check = { text: m.reply, report: { errors: [S("paste_first")], warnings: [], rows: [], counts: {}, can_save: false } }; render(); return; }
  try { m.check = { text: m.reply, report: m.localRun
    ? (await call("local_status", { run_id: m.localRun })).report
    : await call("manage_check", { reply: m.reply }) }; }
  catch (e) { m.check = { text: m.reply, report: { errors: [e.message], warnings: [], rows: [], counts: {}, can_save: false } }; }
  render();
}

async function saveReply() {
  const m = state.manage;
  if (!m.assistant || !m.model.trim()) { m.error = S("need_source"); render(); return; }
  m.error = "";
  try {
    const r = m.localRun
      ? await call("local_save", { run_id: m.localRun })
      : await call("manage_save", { reply: m.reply, assistant: m.assistant, model_name: m.model });
    m.saved = { kind: r.kind, id: r.batch_id || r.summary_id, passed: r.counts.passed || 0, review: r.counts.review || 0,
                topics: r.counts.topics || 0 };
    m.reply = ""; m.check = null; m.localRun = null; m.localState = "";
  } catch (e) { m.check = { ...m.check, report: { ...m.check.report, errors: [e.message], can_save: false } }; }
  render();
}

function checkReport(r) {
  const box = el("div", { id: "check-report" });
  for (const e of r.errors) add(box, note(e, "err"));
  if (r.errors.length) { add(box, el("p", { class: "muted small" }, S("kept_text"))); return box; }
  if (r.kind === "summary") {
    add(box, el("p", {}, S("summary_reply", { id: r.summary_id })), el("div", { class: "grid4" },
      kpi(S("topics_accepted"), r.counts.topics), kpi(S("parts_rejected"), r.counts.rejected_parts),
      kpi(S("topics_missing"), r.counts.missing_topics)));
    if (r.rows.length) add(box, el("ul", { class: "plain small" }, ...r.rows.map((x) => el("li", {}, `${x.where}: ${x.reasons.join("; ")}`))));
    if (r.evidence_review) add(box, evidenceCard(r.evidence_review));
  } else {
    add(box, el("p", {}, S("analysis_reply", { id: r.batch_id, set: r.set })), el("div", { class: "grid4" },
      kpi(S("checks_passed"), r.counts.passed), kpi(S("kpi_review"), r.counts.review),
      kpi(S("rejected"), r.counts.rejected), kpi(S("missing"), r.counts.missing)));
    if (r.rows.length) add(box, el("ul", { class: "plain small" }, ...r.rows.map((x) =>
      el("li", {}, el("b", {}, `${x.id} · ${S(x.result === "review" ? "kpi_review" : "rejected_not_saved")}`), `: ${x.reasons.join("; ")}`))));
    if (r.missing.length) add(box, el("p", { class: "muted small" }, S("missing_list", { ids: r.missing.join(", ") })));
  }
  for (const w of r.warnings) add(box, note(w, "warn"));
  if (!r.can_save) add(box, el("p", { class: "muted small" }, S("nothing_importable")));
  return box;
}

function savedCard(s) {
  return el("div", { class: "card", id: "saved-card" },
    note(s.kind === "summary" ? S("saved_summary", { id: s.id, n: s.topics }) : S("saved_batch", { id: s.id, n: s.passed, review: s.review }), "ok"),
    el("div", { class: "row" },
      s.review ? btn(S("review_pending", { n: s.review }), () => { Object.assign(state, { view: "faculty" }); state.faculty.mode = "review"; render(); }, "primary", { id: "saved-review" }) : null,
      btn(S("open_overview"), () => { state.view = "faculty"; state.faculty.mode = "overview"; render(); }, "", { id: "saved-overview" })));
}

async function summaryPromptCard() {
  const card = el("div", { class: "card", id: "summary-prompt" }, el("h3", {}, S("summary_prompt_title")),
    el("p", { class: "muted small" }, S("summary_prompt_intro")));
  const sp = await call("summary_prompt", { set: state.faculty.set });
  if (!sp.set) { add(card, el("p", {}, S("no_reflections"))); return card; }
  add(card, el("select", { id: "summary-set", onchange: (e) => { state.faculty.set = e.target.value; render(); } },
    ...sp.sets.map((s) => el("option", { value: s.id, selected: s.id === sp.set }, s.title))),
    el("p", { class: "muted small" }, S("summary_topics", { included: sp.included.join(", ") || S("none"), k: sp.k, suppressed: sp.suppressed.join(", ") || S("none") })));
  add(card, btn(S("local_summary"), async () => {
    try {
      const fresh = await call("summary_prompt", { set: sp.set, create: true });
      await startLocal("summary", fresh.summary_id);
    } catch (e) { state.manage.error = e.message; render(); }
  }, "primary", { id: "local-summary", disabled: !sp.included.length || state.manage.localState === "running" }));
  if (sp.prompt) {
    const ta = el("textarea", { class: "code", readonly: true, rows: 6 }); ta.value = sp.prompt;
    add(card, el("p", {}, S("summary_prompt_exists", { id: sp.summary_id })), ta,
      btn(S("copy_prompt"), async (ev) => { await copyText(sp.prompt, ta); ev.target.textContent = S("copied_ok"); }, "", { id: "copy-summary" }));
  } else add(card, btn(S("create_summary_prompt"), async () => { await call("summary_prompt", { set: sp.set, create: true }); render(); },
    "primary", { id: "create-summary", disabled: !sp.included.length }));
  return card;
}

async function setupSection(root) {
  const [ctx, ss] = await Promise.all([getContext(), call("setup_status")]);
  const sec = el("section", { id: "setup" }, el("h2", {}, S("setup_title")),
    el("p", { class: "muted small" }, `${ctx.course.code} ${ctx.course.title} · ${ctx.course.term} · ${S("context_version", { v: ctx.context_version, hash: ctx.context_hash })}`),
    el("p", { class: "muted small" }, ctx.note));
  for (const t of ctx.topics) add(sec, el("div", { class: "card" }, el("h3", {}, `${t.topic_id} · ${t.title}`),
    el("p", {}, t.description), el("p", { class: "muted small" }, t.status),
    ...t.quotes.map((q) => el("blockquote", {}, `“${q.text}” — ${q.where}`, q.translation ? el("div", { class: "muted small" }, S("reference_translation", { text: q.translation })) : null)),
    el("ul", { class: "plain" }, ...t.objectives.map((o) => el("li", {}, `${o.objective_id} ${o.text}`)))));
  add(sec, el("h3", {}, S("signals_title")),
    tableOf([S("col_label"), S("col_name"), S("col_definition")], ctx.signals.map((s) => [s.label, s.title, s.definition])));
  const ack = el("input", { type: "checkbox", id: "eval-ack" });
  const msg = el("div", {});
  const load = (which) => async () => {
    msg.replaceChildren(note(S("masking_wait")));
    try {
      const r = await call("setup_load", { which, frozen_prompt_ack: which === "eval" ? ack.checked : undefined }, 600000);
      msg.replaceChildren(note(S("loaded_n", { n: r.added }), "ok"), ...r.errors.map((e) => note(e, "err")));
      setTimeout(render, 800);
    } catch (e) { msg.replaceChildren(note(e.message, "err")); }
  };
  add(sec, el("h3", {}, S("data_sets")), el("p", { class: "muted small" }, S("data_sets_intro")));
  for (const which of ["pilot", "dev", "eval"]) {
    const s = ss[which];
    if (s.error) { add(sec, note(s.error, "err")); continue; }
    if (which === "eval" && s.remaining) add(sec, el("label", {}, ack, " ", S("eval_ack")));
    add(sec, el("div", { class: "row" }, btn(s.remaining ? S("load_set", { n: s.remaining, set: s.title }) : S("set_loaded", { set: s.title }),
      load(which), "", { id: `load-${which}`, disabled: !s.remaining })));
  }
  add(sec, msg);
  add(root, sec);
}

async function correctionsSection(root) {
  const c = await call("corrections");
  const sec = el("section", { id: "corrections" }, el("h2", {}, S("corrections_title")), el("p", { class: "muted small" }, S("corrections_intro")));
  if (!c.imports.length) { add(sec, el("p", { class: "muted" }, S("no_imports"))); add(root, sec); return; }
  const imp = el("select", { id: "corr-import" }, ...c.imports.map((i) => el("option", { value: i.import_id },
    S("import_line", { id: i.import_id, batch: i.batch_id, assistant: i.assistant, model: i.model_name_entered_by_user }))));
  const field = el("select", { id: "corr-field" }, el("option", { value: "model_name_entered_by_user" }, S("field_model")),
    el("option", { value: "assistant" }, S("field_assistant")));
  const value = el("input", { type: "text", id: "corr-value", placeholder: "Not recorded" });
  const reason = el("input", { type: "text", id: "corr-reason" });
  const msg = el("div", {});
  add(sec, el("label", { class: "field" }, S("import")), imp, el("label", { class: "field" }, S("field")), field,
    el("label", { class: "field" }, S("corrected_value")), value, el("label", { class: "field" }, S("correction_reason")), reason, msg,
    btn(S("append_correction"), async () => {
      try {
        const r = await call("correction_add", { import_id: imp.value, field: field.value, value: value.value, reason: reason.value });
        msg.replaceChildren(note(S("correction_added", { id: r.correction_id, old: r.old_value, new: r.new_value }), "ok"));
      } catch (e) { msg.replaceChildren(note(e.message, "err")); }
    }, "primary", { id: "append-correction" }));
  const all = c.imports.flatMap((i) => i.corrections);
  if (all.length) add(sec, tableOf([S("col_id"), S("col_import"), S("col_field"), S("col_old"), S("col_new"), S("col_reason"), S("col_at")],
    all.map((x) => [x.correction_id, x.import_id, x.field, x.old_value, x.new_value, x.reason, x.recorded_at])));
  add(root, sec);
}

async function recordsSection(root) {
  const r = await call("records");
  add(root, el("section", { id: "records" }, el("h2", {}, S("run_records")),
    el("p", { class: "muted small" }, S("records_intro")),
    tableOf([S("col_id"), S("col_set"), S("col_topic"), S("col_source"), S("col_status"), S("col_masked")],
      r.reflections.map((x) => [x.reflection_id, x.set, x.topic_id, x.source, x.label, x.masked_text])),
    el("h3", {}, S("exported_prompts")),
    tableOf([S("col_batch"), S("col_created"), S("col_set"), S("col_n"), S("col_prompt")],
      r.exports.map((x) => [x.batch_id, x.created_at, x.set, String(x.n), `${x.prompt_version} · ${x.prompt_hash}`])),
    el("h3", {}, S("imports_title")),
    tableOf([S("col_batch"), S("col_imported"), S("col_assistant"), S("col_model"), S("col_passed"), S("col_held")],
      r.imports.map((x) => [x.batch_id, x.imported_at, x.assistant, x.model_name_entered_by_user, String(x.passed), String(x.held)]))));
}

// ------------------------------------------------------------------ start
(async () => {
  await loadState();
  connect();
  render();
  hello();
  if (state.manage.localState === "running") localPollTimer = setTimeout(pollLocal, 1500);
})();
