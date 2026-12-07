"""ClassPulse operations as plain functions returning JSON-ready data.

Used by the Chrome extension's local helper (extension/native_host/classpulse_host.py) and, for the shared helpers
at the top, by the Streamlit app. All business rules stay in the existing modules (privacy, export, importer,
aggregate, summary, store, status); this module only calls them and shapes the results for display, so the
extension does not re-implement any checks in JavaScript.

Local analysis calls only the fixed loopback Ollama endpoint. Piiranha still only masks personal details.
Manual imports remain available; local replies use the same validators and explicit save/review workflow.
"""
import json
import os
import platform
import secrets
import sys
import threading
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import aggregate, export, i18n, importer, ollama, status, summary, evidence_review
from .context import load_context, sha256_text, topic_ids
from .dataset import SET_TITLES, SPLITS, load_order, load_split_items, reflection_set
from .privacy import MaskingUnavailable, TextTooLongError, mask_reflection, stored_record
from .schema import ASSISTANTS, SIGNALS
from .store import SUMMARY_DECISIONS, Store, StoreBusy, effective_status

API_VERSION = 1
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "classpulse"
MAX_PREVIEWS = 50


# ================================================================ shared helpers (also used by the Streamlit app)
def present_sets(store: Store) -> list[str]:
    return sorted({reflection_set(r) for r in store.reflections()}, key=list(SET_TITLES).index)


def duplicate_of(store: Store, topic_id: str, masked_text: str) -> str | None:
    """A form reflection identical to one already in the demo class (same topic and same masked text)."""
    return next((r["reflection_id"] for r in store.reflections() if reflection_set(r) == "demo"
                 and r["topic_id"] == topic_id and r["masked_text"] == masked_text), None)


def current_batch(store: Store, set_name: str) -> dict | None:
    """Latest exported batch of this set that still has reflections without an imported result."""
    results = store.results()
    for bid in reversed(store.export_ids()):
        man = store.get_export(bid)
        if man.get("reflection_set", "demo") == set_name and any(r["reflection_id"] not in results
                                                                 for r in man["reflections"]):
            return man
    return None


def pilot_items() -> list[dict]:
    return json.loads((DATA / "reflections_pilot.json").read_text(encoding="utf-8"))["reflections"]


def examples() -> list[dict]:
    return json.loads((DATA / "student_examples.json").read_text(encoding="utf-8"))["examples"]


def remaining(store: Store, which: str) -> list[dict]:
    """Items of the pilot set or a dataset split that are not stored yet (in load order)."""
    loaded = {r["source"] for r in store.reflections()}
    if which == "pilot":
        return [p for p in pilot_items() if f"pilot {p['pilot_id']}" not in loaded]
    return [it for it in load_order(load_split_items(which), which) if f"dataset {it['item_id']}" not in loaded]


def load_items(store: Store, detector, which: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Mask and add the remaining items of a set. Returns (added ids, [(item id, error message)])."""
    added, errors = [], []
    for it in remaining(store, which):
        try:
            m = mask_reflection(it["text"], detector)
        except (TextTooLongError, MaskingUnavailable) as exc:
            errors.append((it.get("pilot_id") or it.get("item_id"), str(exc)))
            continue
        if which == "pilot":
            added.append(store.add_reflection(stored_record(it["topic_id"], f"pilot {it['pilot_id']}", m)))
        else:
            added.append(store.add_reflection(stored_record(it["topic_id"], f"dataset {it['item_id']}", m, which)))
    return added, errors


def demo_imports(store: Store) -> list[tuple[dict, dict]]:
    return [(i, store.import_metadata(i)) for i in store.imports()
            if (store.get_export(i["batch_id"]) or {}).get("reflection_set", "demo") == "demo"]


def fresh_summary_prompt(store: Store, ctx: dict, set_name: str) -> str | None:
    """A class-summary prompt for the current data of this set that has not been answered yet."""
    current = summary.data_hash(summary.class_data(store, ctx, [set_name]))
    fresh = [sid for sid in store.summary_export_ids()
             if (m := store.get_summary_export(sid))["reflection_sets"] == [set_name]
             and m["class_data_sha256"] == current
             and not any(i["summary_id"] == sid for i in store.summary_imports())]
    return fresh[-1] if fresh else None


# ================================================================ masking model (loaded once, in the background)
class Masker:
    """The local Piiranha detector, loaded in a background thread so the helper can answer right away.

    CLASSPULSE_MASKER is for automated checks only: "unavailable" simulates a failed model load, and
    "rules-only-test" uses the fixed rules without the model (never use it for real reflections).
    """

    def __init__(self):
        self.mode = os.environ.get("CLASSPULSE_MASKER", "piiranha")
        self._detector, self._error, self._state = None, "", "not_started"
        self._done = threading.Event()
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self._state != "not_started":
                return
            self._state = "loading"
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            if self.mode == "unavailable":
                raise RuntimeError("Simulated model load failure (CLASSPULSE_MASKER=unavailable, test only)")
            if self.mode == "rules-only-test":
                self._detector = _RulesOnlyTestDetector()
            else:
                from pii.ai_model import PiiranhaDetector
                self._detector = PiiranhaDetector()
            self._state = "ready"
        except Exception as exc:  # reported to the extension with a recovery hint
            self._error = f"{type(exc).__name__}: {exc}"
            self._state = "failed"
            print(traceback.format_exc(), file=sys.stderr)
        finally:
            self._done.set()

    def status(self) -> dict:
        return {"state": self._state, "error": self._error, "test_mode": self.mode != "piiranha"}

    def get(self, timeout: float = 180):
        self.start()
        self._done.wait(timeout)
        if self._detector is None:
            raise MaskingUnavailable(f"The masking model could not be loaded. {self._error}".strip())
        return self._detector


class _RulesOnlyTestDetector:
    """Test-only stand-in for Piiranha (fixed rules only); selected with CLASSPULSE_MASKER=rules-only-test."""

    def check_length(self, text):
        return len(text.split())

    def detect(self, text):
        return [], []


# ================================================================ API for the extension's local helper
class ApiError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class Api:
    """One instance per helper process. handle() takes {"id", "action", "params"} and never raises."""

    def __init__(self, store: Store | None = None, masker: Masker | None = None):
        self.store = store or Store()
        self.masker = masker or Masker()
        self.previews: dict[str, dict] = {}
        self.local_lock = threading.Lock()
        self.local_active = None

    # ------------------------------------------------------------ plumbing
    def handle(self, request: dict) -> dict:
        rid = request.get("id") if isinstance(request, dict) else None
        try:
            if not isinstance(request, dict) or not isinstance(request.get("action"), str):
                raise ApiError("invalid", "Malformed request.")
            fn = ACTIONS.get(request["action"])
            if fn is None:
                raise ApiError("unknown_action", f"Unknown action '{request['action']}'.")
            params = request.get("params") or {}
            if not isinstance(params, dict):
                raise ApiError("invalid", "params must be an object.")
            self.lang = "zh" if params.get("lang") == "zh" else "en"
            self.ctx = load_context()
            return {"id": rid, "ok": True, "result": fn(self, params)}
        except ApiError as exc:
            return {"id": rid, "ok": False, "error": {"code": exc.code, "message": self.M(exc.message)}}
        except TextTooLongError as exc:
            return {"id": rid, "ok": False, "error": {"code": "too_long", "message": self.M(str(exc))}}
        except MaskingUnavailable as exc:
            return {"id": rid, "ok": False, "error": {"code": "masking_unavailable", "message": self.M(str(exc))}}
        except StoreBusy as exc:
            return {"id": rid, "ok": False, "error": {"code": "busy", "message": str(exc)}}
        except ValueError as exc:
            return {"id": rid, "ok": False, "error": {"code": "invalid", "message": self.M(str(exc))}}
        except Exception as exc:  # logged; the extension shows the log location
            print(traceback.format_exc(), file=sys.stderr)
            return {"id": rid, "ok": False, "error": {"code": "internal", "message": f"{type(exc).__name__}: {exc}"}}

    lang = "en"

    def M(self, message: str) -> str:
        out = i18n.msg(self.lang, message)
        return i18n.tr(self.lang, out) if out == message else out

    def set_title(self, s: str) -> str:
        return i18n.SET_TITLES_ZH[s] if self.lang == "zh" else SET_TITLES[s]

    def topic_title(self, tid: str) -> str:
        return i18n.topic_text(self.lang, self.ctx, tid, "title")

    def status_info(self, s: str) -> dict:
        return {"status": s, "label": i18n.tr(self.lang, status.LABELS[s])}

    def _set(self, params: dict, allowed: list[str]) -> str:
        s = params.get("set")
        if s not in allowed:
            raise ApiError("invalid", "Unknown reflection set.")
        return s

    def _text(self, params: dict, key: str, limit: int = 200_000) -> str:
        v = params.get(key, "")
        if not isinstance(v, str) or len(v) > limit:
            raise ApiError("invalid", f"'{key}' must be text.")
        return v

    # ------------------------------------------------------------ connection
    def hello(self, params):
        self.masker.start()
        return {"api_version": API_VERSION, "app": "ClassPulse AI", "data_dir": str(self.store.root),
                "project_root": str(ROOT), "python": platform.python_version(), "platform": platform.system(),
                "masker": self.masker.status(), "reflections": len(self.store.reflections())}

    def masker_status(self, params):
        return self.masker.status()

    # ------------------------------------------------------------ course context
    def context(self, params):
        ctx, lang = self.ctx, self.lang
        return {
            "course": ctx["course"], "context_version": ctx["context_version"], "context_hash": ctx["_sha256"][:12],
            "note": i18n.context_note(lang, ctx),
            "topics": [{"topic_id": t["topic_id"], "title": self.topic_title(t["topic_id"]),
                        "description": i18n.topic_text(lang, ctx, t["topic_id"], "description"),
                        "status": i18n.tr(lang, t["status"]),
                        "quotes": [{"text": q["text"], "where": q["where"],
                                    "translation": i18n.QUOTES_ZH[q["text"]] if lang == "zh" else ""}
                                   for q in t["source_quotes"]],
                        "objectives": [{"objective_id": o["objective_id"], "text": i18n.objective_text(lang, o)}
                                       for o in t["objectives"]]} for t in ctx["topics"]],
            "signals": [{"label": k, "title": i18n.signal_title(lang, k),
                         "definition": i18n.signal_definition(lang, k)} for k in SIGNALS],
            "examples": examples(),
            "sets": [{"id": s, "title": self.set_title(s)} for s in present_sets(self.store)],
            "assistants": list(ASSISTANTS),
        }

    # ------------------------------------------------------------ student
    def student_preview(self, params):
        topic = params.get("topic_id")
        if topic not in topic_ids(self.ctx):
            raise ApiError("invalid", "Unknown topic.")
        text = self._text(params, "text", 20_000)
        if not text.strip():
            raise ApiError("empty", "Please write a reflection first.")
        m = mask_reflection(text, self.masker.get())
        example = next((e for e in examples() if e["text"] == text), None)
        token = secrets.token_urlsafe(12)
        # Only the masked result is kept (in memory, for this helper process); the original text is not.
        self.previews[token] = {"topic_id": topic, "mask": m, "example_id": example["example_id"] if example else None}
        while len(self.previews) > MAX_PREVIEWS:
            self.previews.pop(next(iter(self.previews)))
        return {"token": token, "masked_text": m.masked_text, "counts": m.counts, "model_tokens": m.tokens,
                "out_of_scope": [{"text": t, "tag": tag} for t, tag in m.ignored],
                "duplicate_of": duplicate_of(self.store, topic, m.masked_text),
                "is_example": bool(example)}

    def student_submit(self, params):
        p = self.previews.get(params.get("token"))
        if p is None:
            raise ApiError("preview_expired", "This preview is no longer available (it was already submitted, or the "
                                              "local helper was restarted). Please preview the reflection again.")
        with self.store.locked():
            dup = duplicate_of(self.store, p["topic_id"], p["mask"].masked_text)
            if dup:
                raise ApiError("duplicate", f"This exact reflection has already been submitted ({dup}).")
            source = f"form (fictional example {p['example_id']})" if p["example_id"] else "form (fictional)"
            rid = self.store.add_reflection(stored_record(p["topic_id"], source, p["mask"]))
        self.previews.pop(params.get("token"), None)
        return {"reflection_id": rid, **self.status_info(status.record_statuses(self.store).get(rid, "awaiting"))}

    def student_statuses(self, params):
        ids = params.get("ids") or []
        st = status.record_statuses(self.store)
        return {rid: self.status_info(st[rid]) for rid in ids if isinstance(rid, str) and rid in st}

    # ------------------------------------------------------------ faculty
    def faculty_overview(self, params):
        sets = present_sets(self.store)
        if not sets:
            return {"sets": [], "set": None}
        chosen = params.get("set") if params.get("set") in sets else ("demo" if "demo" in sets else sets[0])
        ov = aggregate.summarize(self.store, self.ctx, reflection_sets=[chosen])
        t, k = ov["totals"], ov["k_min_valid_reflections"]
        draft, fresh = summary.current_draft(self.store, self.ctx, [chosen])
        review = next((r for r in self.store.summary_reviews() if draft and r["import_id"] == draft["import_id"]), None)
        tr = lambda x: i18n.tr(self.lang, x)  # noqa: E731
        topics = []
        for tp in ov["topics"]:
            if tp["suppressed"]:
                continue
            part = draft["accepted"].get(tp["topic_id"]) if draft and fresh else None
            topics.append({
                "topic_id": tp["topic_id"], "title": self.topic_title(tp["topic_id"]),
                "valid": tp["valid_reflections"], "accepted_after_review": tp["human_accepted"],
                "signals": [{"label": s, "title": i18n.signal_title(self.lang, s), "n": tp["signal_counts"][s]}
                            for s in SIGNALS],
                "recurring": [{"title": i18n.signal_title(self.lang, s), "n": tp["signal_counts"][s]}
                              for s in tp["recurring_issues"]],
                "objectives": tp["objective_counts"],
                "paraphrases": tp["paraphrases"],
                "evidence": [{**e, "title": i18n.signal_title(self.lang, e["label"])} for e in tp["evidence"]],
                "draft": None if not part else {
                    "themes": [{**th, "signal_titles": [i18n.signal_title(self.lang, x) for x in th["related_signals"]]}
                               for th in part["themes"]],
                    "suggestions": part["teaching_suggestions"], "judgement": part["faculty_judgement"]},
            })
        return {
            "sets": [{"id": s, "title": self.set_title(s)} for s in sets], "set": chosen, "k": k,
            "totals": {**t, "withheld_note": self.M(t["withheld_note"]) if t["withheld_note"] else None},
            "demo_sources": [{"assistant": tr(m["assistant"]), "model": m["model_name_entered_by_user"],
                              "imported": i["imported_at"][:10], "local": bool(i.get("local_execution"))} for i, m in demo_imports(self.store)]
            if chosen == "demo" else [],
            "topics": topics,
            "hidden_topics": [{"topic_id": tp["topic_id"], "title": self.topic_title(tp["topic_id"])}
                              for tp in ov["topics"] if tp["suppressed"]],
            "draft": None if draft is None else {
                "import_id": draft["import_id"], "fresh": fresh, "imported_at": draft["imported_at"],
                "assistant": tr(draft["assistant"]), "model": draft["model_name_entered_by_user"],
                "local": bool(draft.get("local_execution")),
                "prompt_version": draft["prompt_version"], "rejected_parts": len(draft["report"]["rejected"]),
                "review": None if not review else {**review, "decision_label": tr(review["decision"])},
                "evidence_review": evidence_review.latest(self.store, self.ctx, draft["summary_id"], draft["accepted"], draft["raw_response"])},
            "summary_decisions": [{"id": d, "label": tr(d)} for d in SUMMARY_DECISIONS],
        }

    def review_queue(self, params):
        refl = self.store.reflection_map()
        out = []
        for r in self.store.results().values():
            if effective_status(r) != "held":
                continue
            item, rid = r["result"], r["result"]["reflection_id"]
            masked_norm = " ".join(refl[rid]["masked_text"].split())
            out.append({"reflection_id": rid, "set": self.set_title(reflection_set(refl[rid])),
                        "masked_text": refl[rid]["masked_text"],
                        "reasons": [self.M(x) for x in r["hold_reasons"]],
                        "ai": {"topic_id": item["topic_id"], "selected_topic_id": refl[rid]["topic_id"],
                               "objective_ids": item["objective_ids"], "paraphrase": item["paraphrase"],
                               "review_reason": item["review_reason"],
                               "signals": [{"title": i18n.signal_title(self.lang, s["label"]), "evidence": s["evidence"],
                                            "found": " ".join(s["evidence"].split()) in masked_norm}
                                           for s in item["signals"]]}})
        return {"items": out}

    def review_decide(self, params):
        rid, decision = params.get("reflection_id"), params.get("decision")
        if rid not in self.store.results():
            raise ApiError("invalid", "Unknown reflection.")
        self.store.set_review(rid, decision, self._text(params, "note", 5_000))
        return {"reflection_id": rid, "decision": decision}

    def review_log(self, params):
        return {"items": [{"reflection_id": r["result"]["reflection_id"], "decision": r["review"]["decision"],
                           "decision_label": i18n.tr(self.lang, r["review"]["decision"]), "note": r["review"]["note"],
                           "at": r["review"]["at"], "held_because": [self.M(x) for x in r["hold_reasons"]],
                           "ai_output": r["result"]}
                          for r in self.store.results().values() if r.get("review")]}

    def summary_decide(self, params):
        with self.store.locked():
            draft = next((d for d in self.store.summary_imports() if d['import_id'] == params.get('import_id')), None)
            audit = evidence_review.latest(self.store, self.ctx, draft['summary_id'], draft['accepted'], draft['raw_response']) if draft else None
            if params.get('decision') == 'use as a starting point' and (not audit or audit['state'] != 'completed'):
                raise ApiError('invalid', 'Complete a current evidence review before adopting this draft.')
            return self.store.add_summary_review(params.get('import_id'), params.get('decision') or '',
                                                  self._text(params, 'note', 5_000),
                                                  evidence_review_id=audit['review_id'] if audit else None)

    def export_summary(self, params):
        chosen = self._set(params, present_sets(self.store))
        return aggregate.export_summary(self.store, self.ctx, reflection_sets=[chosen])

    # ------------------------------------------------------------ manage analysis
    def manage_state(self, params):
        pending_all = export.pending_reflections(self.store)
        sets = sorted({reflection_set(r) for r in pending_all}, key=list(SET_TITLES).index)
        chosen = params.get("set") if params.get("set") in sets else (sets[0] if sets else None)
        batch = current_batch(self.store, chosen) if chosen else None
        pending = [r for r in pending_all if reflection_set(r) == chosen]
        results = self.store.results()
        return {
            "pending_sets": [{"id": s, "title": self.set_title(s), "n": sum(reflection_set(r) == s for r in pending_all)}
                             for s in sets],
            "set": chosen, "next_batch_size": min(len(pending), export.MAX_BATCH), "pending": len(pending),
            "max_batch": export.MAX_BATCH, "frozen_prompt": export.PROMPT_VERSION,
            "batch": None if not batch else {
                "batch_id": batch["batch_id"], "created_at": batch["created_at"], "n": len(batch["reflections"]),
                "waiting": sum(r["reflection_id"] not in results for r in batch["reflections"]),
                "reflection_ids": [r["reflection_id"] for r in batch["reflections"]],
                "prompt_version": batch["prompt_version"], "context_version": batch["context_version"],
                "prompt_hash": batch["prompt_sha256"][:12], "prompt": self.store.get_prompt(batch["batch_id"])},
            "assistants": [{"id": a, "label": i18n.tr(self.lang, a)} for a in ASSISTANTS],
        }

    def manage_create_batch(self, params):
        pending_all = export.pending_reflections(self.store)
        chosen = self._set(params, sorted({reflection_set(r) for r in pending_all}))
        size = params.get('batch_size', export.MAX_BATCH)
        if type(size) is not int or not 1 <= size <= export.MAX_BATCH:
            raise ApiError('invalid', 'Batch size must be an integer from 1 to 25.')
        batch = [r for r in pending_all if reflection_set(r) == chosen][:size]
        man, _ = export.create_batch(self.store, self.ctx, batch)
        return {"batch_id": man["batch_id"]}

    def _report(self, kind: str, rep) -> dict:
        base = {"kind": kind, "errors": [self.M(e) for e in rep.errors], "warnings": [self.M(w) for w in rep.warnings],
                "can_save": rep.can_save}
        if kind == "summary":
            return {**base, "summary_id": rep.summary_id,
                    "counts": {"topics": len(rep.accepted), "rejected_parts": len(rep.rejected),
                               "missing_topics": len(rep.missing_topics)},
                    "rows": [{"where": r["where"], "reasons": [self.M(x) for x in r["reasons"]]} for r in rep.rejected]}
        man = self.store.get_export(rep.batch_id) or {}
        return {**base, "batch_id": rep.batch_id,
                "set": self.set_title(man.get("reflection_set", "demo")) if man else "",
                "counts": {"passed": len(rep.official), "review": len(rep.held), "rejected": len(rep.rejected),
                           "missing": len(rep.missing)},
                "missing": rep.missing,
                "rows": [{"id": h["item"]["reflection_id"], "result": "review", "reasons": [self.M(x) for x in h["reasons"]]}
                         for h in rep.held]
                + [{"id": r["reflection_id"], "result": "rejected", "reasons": [self.M(x) for x in r["reasons"]]}
                   for r in rep.rejected]}

    def manage_check(self, params):
        reply = self._text(params, "reply")
        parsed, _ = importer.extract_json(reply)
        if isinstance(parsed, dict) and "summary_id" in parsed:
            return self._report("summary", summary.validate_summary(self.store, self.ctx, reply))
        return self._report("analysis", importer.validate(self.store, self.ctx, reply))

    def manage_save(self, params):
        reply = self._text(params, "reply")
        assistant, model = params.get("assistant"), self._text(params, "model_name", 300).strip()
        parsed, _ = importer.extract_json(reply)
        if isinstance(parsed, dict) and "summary_id" in parsed:
            rep = summary.save_summary_import(self.store, self.ctx, reply, assistant, model)
            out = self._report("summary", rep)
        else:
            rep = importer.save_import(self.store, self.ctx, reply, assistant, model)
            out = self._report("analysis", rep)
        if not rep.can_save:
            raise ApiError("not_saved", "Nothing in this reply can be imported.")
        return {**out, "saved": True}

    def summary_prompt(self, params):
        sets = present_sets(self.store)
        chosen = params.get("set") if params.get("set") in sets else (sets[0] if sets else None)
        if chosen is None:
            return {"sets": [], "set": None}
        cdata = summary.class_data(self.store, self.ctx, [chosen])
        if params.get("create") and not fresh_summary_prompt(self.store, self.ctx, chosen):
            summary.create_summary_export(self.store, self.ctx, [chosen])
        sid = fresh_summary_prompt(self.store, self.ctx, chosen)
        return {"sets": [{"id": s, "title": self.set_title(s)} for s in sets], "set": chosen,
                "included": [t["topic_id"] for t in cdata["topics"]], "suppressed": cdata["suppressed_topics"],
                "k": cdata["k_min_valid_reflections"], "summary_id": sid,
                "prompt": self.store.get_summary_prompt(sid) if sid else None}

    # ------------------------------------------------------------ local Ollama (no data lock during inference)
    def local_models(self, params):
        return ollama.status()

    def _run_path(self, run_id):
        if not isinstance(run_id, str) or len(run_id) != 32 or any(c not in '0123456789abcdef' for c in run_id):
            raise ApiError('invalid', 'Unknown local run.')
        return self.store.root / 'local_runs' / (run_id + '.json')

    def _read_run(self, run_id):
        path = self._run_path(run_id)
        if not path.exists():
            raise ApiError('invalid', 'Unknown local run.')
        return json.loads(path.read_text(encoding='utf-8'))

    def _write_run(self, run):
        path = self._run_path(run['run_id'])
        with self.store.locked():
            path.parent.mkdir(exist_ok=True)
            self.store._write(path, run)

    def local_start(self, params):
        kind = params.get('kind')
        model = params.get('model', ollama.DEFAULT_MODEL)
        if kind not in ('analysis', 'summary') or model not in ollama.MODELS:
            raise ApiError('invalid', 'Choose a supported local model and task.')
        ident = params.get('export_id')
        man = self.store.get_export(ident) if kind == 'analysis' else self.store.get_summary_export(ident)
        if not man:
            raise ApiError('invalid', 'Create a prompt before running local analysis.')
        if man['context_sha256'] != self.ctx['_sha256']:
            raise ApiError('invalid', 'The course context changed. Create a new prompt.')
        if kind == 'analysis':
            records = self.store.reflection_map()
            if any(r['reflection_id'] not in records or sha256_text(records[r['reflection_id']]['masked_text']) != r['masked_sha256']
                   for r in man['reflections']):
                raise ApiError('invalid', 'The reflections changed. Create a new prompt.')
            if all(r['reflection_id'] in self.store.results() for r in man['reflections']):
                raise ApiError('invalid', 'This batch has already been imported.')
            prompt = self.store.get_prompt(ident)
            size = len(man['reflections'])
        else:
            if summary.data_hash(summary.class_data(self.store, self.ctx, man['reflection_sets'])) != man['class_data_sha256']:
                raise ApiError('invalid', 'The class data changed. Create a new summary prompt.')
            if any(i['summary_id'] == ident for i in self.store.summary_imports()):
                raise ApiError('invalid', 'This summary has already been imported.')
            prompt = self.store.get_summary_prompt(ident)
            size = len(man['class_data']['topics'])
        if sha256_text(prompt) != man['prompt_sha256']:
            raise ApiError('invalid', 'The saved prompt changed. Create a new prompt.')
        with self.local_lock:
            if self.local_active:
                raise ApiError('busy', 'A local generation is already running in this helper. Wait for it to finish.')
            run = {'run_id': uuid.uuid4().hex, 'kind': kind, 'export_id': ident, 'state': 'running',
                   'model': model, 'started_at': datetime.now(timezone.utc).isoformat(), 'helper_pid': os.getpid(),
                   'prompt_sha256': man['prompt_sha256'], 'context_sha256': man['context_sha256'],
                   'schema': ollama.output_schema(kind, man, self.ctx)}
            self._write_run(run)
            self.local_active = run['run_id']
        threading.Thread(target=self._local_worker, args=(run, prompt, size), daemon=True).start()
        return {'run_id': run['run_id'], 'state': 'running'}

    def _local_worker(self, run, prompt, size):
        try:
            execution = ollama.generate(run['model'], prompt, run['schema'], size)
            run['execution'] = execution
            self._write_run(run)  # retain exact envelope even when generation/checking fails
            response = execution['response']
            reply = response.get('message', {}).get('content', '')
            if not isinstance(reply, str) or len(reply) > 200_000:
                raise ValueError('Local model reply is missing or exceeds the import limit.')
            run['reply'] = reply
            if response.get('done') is not True or response.get('done_reason') != 'stop':
                raise ValueError('Local generation did not finish normally (possibly token limit). Nothing can be saved.')
            if response.get('model') != run['model']:
                raise ValueError('Ollama returned a different model tag. Nothing can be saved.')
            try:
                parsed = json.loads(reply)
            except ValueError as exc:
                raise ValueError('Local model did not return a single bare JSON object. Raw reply was retained.') from exc
            run['schema_errors'] = ollama.schema_errors(parsed, run['schema'])
            if run['kind'] == 'summary' and not run['schema_errors']:
                rep = summary.validate_summary(self.store, self.ctx, reply)
                if rep.can_save:
                    snapshot = evidence_review.prepare(self.store, self.ctx, run['export_id'], rep.accepted, reply)
                    audit = evidence_review.create(self.store, snapshot)
                    run['evidence_review_id'] = audit['review_id']
                    run['state'] = 'reviewing'
                    self._write_run(run)
                    # Review failure is retained as an incomplete audit, never promoted to a pass.
                    evidence_review.execute(self.store, self.ctx, audit)
            run['state'] = 'completed'
        except Exception as exc:
            run['state'], run['error'] = 'failed', str(exc)
        finally:
            run['finished_at'] = datetime.now(timezone.utc).isoformat()
            try:
                self._write_run(run)
            finally:
                with self.local_lock:
                    self.local_active = None

    def local_status(self, params):
        run = self._read_run(params.get('run_id'))
        if run['state'] in ('running', 'reviewing') and run.get('helper_pid') != os.getpid():
            # A restarted helper cannot recover an interrupted request. Never start it again silently.
            try:
                os.kill(run['helper_pid'], 0)
            except (OSError, KeyError):
                run['state'], run['error'] = 'failed', 'The helper stopped during generation. Start a new run explicitly.'
                self._write_run(run)
        out = {k: run[k] for k in ('run_id', 'state', 'kind', 'model', 'export_id', 'error', 'reply') if k in run}
        if run['state'] == 'reviewing':
            out['state'], out['phase'] = 'running', 'evidence_review'
        if 'error' in out:
            out['error'] = self.M(out['error'])
        if run['state'] == 'completed':
            rep = (importer.validate if run['kind'] == 'analysis' else summary.validate_summary)(self.store, self.ctx, run['reply'])
            report = self._report(run['kind'], rep)
            report['errors'] += run.get('schema_errors', [])
            report['can_save'] = report['can_save'] and not report['errors']
            if run.get('evidence_review_id'):
                report['evidence_review'] = evidence_review.status(self.store, self.ctx, run['evidence_review_id'], rep.accepted, run['reply'])
            out['report'] = report
            out['elapsed_seconds'] = run['execution']['elapsed_seconds']
        return out

    def local_save(self, params):
        run = self._read_run(params.get('run_id'))
        if run['state'] != 'completed' or run.get('schema_errors'):
            raise ApiError('not_saved', 'This local run did not pass structural checks. Nothing was saved.')
        execution = run['execution']
        provenance = {'run_id': run['run_id'], 'endpoint': execution['endpoint'],
                      'model_requested': run['model'], 'model_returned': execution['response']['model'],
                      'model_digest_before_request': execution['model_info']['digest'],
                      'server_version': execution['server_version'], 'options': execution['request']['options'],
                      'think': False, 'prompt_sha256': run['prompt_sha256'],
                      'elapsed_seconds': execution['elapsed_seconds'], 'evidence_review_id': run.get('evidence_review_id')}
        # Revalidate under the importer's lock, exactly like manual saves. Never accept held items here.
        fn = importer.save_import if run['kind'] == 'analysis' else summary.save_summary_import
        rep = fn(self.store, self.ctx, run['reply'], 'Ollama (local)', run['model'], local_execution=provenance)
        if not rep.can_save:
            raise ApiError('not_saved', 'Nothing in this reply can be imported.')
        return {**self._report(run['kind'], rep), 'saved': True}

    def evidence_review_start(self, params):
        draft = next((d for d in self.store.summary_imports() if d['import_id'] == params.get('import_id')), None)
        if not draft:
            raise ApiError('invalid', 'Unknown summary draft.')
        # Historical decisions remain immutable. This adds a separate advisory report only.
        with self.local_lock:
            with self.store.locked():
                existing = evidence_review.latest(self.store, self.ctx, draft['summary_id'], draft['accepted'], draft['raw_response'])
                if existing and existing['state'] in ('running', 'completed') and not params.get('rerun'):
                    return existing
                if self.local_active:
                    raise ApiError('busy', 'A local generation is already running in this helper. Wait for it to finish.')
                snapshot = evidence_review.prepare(self.store, self.ctx, draft['summary_id'], draft['accepted'], draft['raw_response'])
                review = evidence_review.create(self.store, snapshot)
                review['summary_import_id'] = draft['import_id']
                evidence_review.write(self.store, review)
                self.local_active = review['review_id']
        def worker():
            try:
                evidence_review.execute(self.store, self.ctx, review)
            finally:
                with self.local_lock:
                    self.local_active = None
        threading.Thread(target=worker, daemon=True).start()
        return evidence_review.status(self.store, self.ctx, review['review_id'])

    def evidence_review_status(self, params):
        return evidence_review.status(self.store, self.ctx, params.get('review_id'))

    # ------------------------------------------------------------ setup, corrections, records
    def setup_status(self, params):
        out = {}
        for which in ("pilot", *SPLITS):
            try:
                out[which] = {"remaining": len(remaining(self.store, which)),
                              "title": self.set_title("demo" if which == "pilot" else which)}
            except ValueError as exc:
                out[which] = {"error": self.M(str(exc))}
        return out

    def setup_load(self, params):
        which = params.get("which")
        if which not in ("pilot", *SPLITS):
            raise ApiError("invalid", "Unknown data set.")
        if which == "eval" and params.get("frozen_prompt_ack") is not True:
            raise ApiError("invalid", "Confirm that the prompt is frozen before loading the final evaluation set.")
        added, errors = load_items(self.store, self.masker.get(), which)
        return {"added": len(added), "errors": [f"{item}: {self.M(e)}" for item, e in errors]}

    def corrections(self, params):
        imps = self.store.imports()
        return {"imports": [{"import_id": i["import_id"], "batch_id": i["batch_id"], **self.store.import_metadata(i)}
                            for i in imps]}

    def correction_add(self, params):
        return self.store.add_import_correction(params.get("import_id"), params.get("field"),
                                                self._text(params, "value", 300), self._text(params, "reason", 2_000),
                                                "Chrome extension (Manage analysis)")

    def records(self, params):
        st = status.record_statuses(self.store)
        exported = status.exported_ids(self.store)
        return {
            "reflections": [{"reflection_id": r["reflection_id"], "set": self.set_title(reflection_set(r)),
                             "topic_id": r["topic_id"], "source": r["source"], **self.status_info(st[r["reflection_id"]]),
                             "exported": r["reflection_id"] in exported, "masked_text": r["masked_text"]}
                            for r in self.store.reflections()],
            "exports": [{"batch_id": b, "created_at": (m := self.store.get_export(b))["created_at"],
                         "n": len(m["reflections"]), "set": self.set_title(m.get("reflection_set", "demo")),
                         "prompt_version": m["prompt_version"], "prompt_hash": m["prompt_sha256"][:12]}
                        for b in self.store.export_ids()],
            "imports": [{"import_id": i["import_id"], "batch_id": i["batch_id"], "imported_at": i["imported_at"],
                         **{k: v for k, v in self.store.import_metadata(i).items() if k != "corrections"},
                         "corrections": len(self.store.import_metadata(i)["corrections"]),
                         "passed": len(i["report"]["official"]), "held": len(i["report"]["held"])}
                        for i in self.store.imports()],
            "summary_imports": [{"import_id": i["import_id"], "summary_id": i["summary_id"],
                                 "imported_at": i["imported_at"], "assistant": i["assistant"],
                                 "model": i["model_name_entered_by_user"], "topics": list(i["accepted"])}
                                for i in self.store.summary_imports()],
        }

    def prompt_text(self, params):
        bid = params.get("batch_id")
        if not self.store.get_export(bid):
            raise ApiError("invalid", "Unknown batch.")
        return {"batch_id": bid, "prompt": self.store.get_prompt(bid)}


ACTIONS = {name: getattr(Api, name) for name in (
    "hello", "masker_status", "context", "student_preview", "student_submit", "student_statuses",
    "faculty_overview", "review_queue", "review_decide", "review_log", "summary_decide", "export_summary",
    "manage_state", "manage_create_batch", "manage_check", "manage_save", "summary_prompt",
    "setup_status", "setup_load", "corrections", "correction_add", "records", "prompt_text",
    "local_models", "local_start", "local_status", "local_save", "evidence_review_start", "evidence_review_status")}
