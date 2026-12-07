"""Class summary and teaching suggestions: export a fixed prompt, import the AI draft, check it.

The software computes the class data (counts, recurring issues, the valid reflections of every topic that
passes small-group suppression) and keeps a hash of it. The model only writes themes, suggestions and
points for faculty judgement, each tied to reflection IDs from the data; it may not add or restate numbers.
The draft is shown as "AI draft - faculty decides" and only while the class data is unchanged.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .aggregate import K_MIN_VALID, summarize
from .context import sha256_text
from .dataset import reflection_set
from .importer import extract_json
from .schema import ASSISTANTS, SIGNALS
from .store import Store, effective_status, now_iso, stamp

PROMPT_FILE = Path(__file__).resolve().parent / "prompts" / "class_summary.md"
PROMPT_VERSION = "summary-v0.1"
DRAFT_LABEL = "AI draft — faculty decides"
SECTIONS = {  # section -> (text fields that must be non-empty, max characters per field)
    "themes": (("theme", "explanation"), 400),
    "teaching_suggestions": (("suggestion", "for_theme"), 400),
    "faculty_judgement": (("question", "why"), 400),
}
MAX_PER_SECTION = 3
_ALLOWED_IDS = re.compile(r"\b(?:R\d{3,}|T\d+(?:-O\d+)?)\b")
_QUANTITY = re.compile(r"\b(?:most|majority|minority|half|several|few|many|percent|percentage)\b|%|"
                       r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+(?:students?|reflections?|"
                       r"learners?|responses?|people|respondents?)\b", re.I)


def class_data(store: Store, ctx: dict, reflection_sets: list[str], k: int = K_MIN_VALID) -> dict:
    """Software-computed input for the summary prompt. Suppressed topics are left out entirely."""
    summary = summarize(store, ctx, k=k, reflection_sets=reflection_sets)
    results = store.results()
    refl = store.reflection_map()
    topics = []
    for tp in summary["topics"]:
        if tp["suppressed"]:
            continue
        objectives = next(t["objectives"] for t in ctx["topics"] if t["topic_id"] == tp["topic_id"])
        items = sorted((r["result"] for rid, r in results.items()
                        if effective_status(r) == "official" and r["result"]["topic_id"] == tp["topic_id"]
                        and rid in refl and reflection_set(refl[rid]) in reflection_sets),
                       key=lambda i: i["reflection_id"])
        topics.append({
            "topic_id": tp["topic_id"], "title": tp["title"],
            "objectives": [{"objective_id": o["objective_id"], "text": o["text"]} for o in objectives],
            "valid_reflections": tp["valid_reflections"],
            "signal_counts": tp["signal_counts"],
            "recurring_issues": tp["recurring_issues"],
            "objective_counts": tp["objective_counts"],
            "reflections": [{"reflection_id": i["reflection_id"], "objective_ids": i["objective_ids"],
                             "signals": i["signals"], "paraphrase": i["paraphrase"]} for i in items],
        })
    return {"reflection_sets": reflection_sets, "k_min_valid_reflections": k,
            "suppressed_topics": [t["topic_id"] for t in summary["topics"] if t["suppressed"]],
            "topics": topics}


def masked_sources(store: Store, data: dict) -> list[dict]:
    """Only full masked text of valid records in shown topics; never reintroduce suppressed/held records."""
    records = store.reflection_map()
    sources = []
    for topic in data['topics']:
        for item in topic['reflections']:
            rid = item['reflection_id']
            if rid not in records:
                raise ValueError('A source reflection is missing.')
            text = records[rid]['masked_text']
            sources.append({'reflection_id': rid, 'topic_id': topic['topic_id'],
                            'masked_text': text, 'masked_sha256': sha256_text(text)})
    return sorted(sources, key=lambda r: r['reflection_id'])


def data_hash(data: dict) -> str:
    return sha256_text(json.dumps(data, sort_keys=True, ensure_ascii=False))


def create_summary_export(store: Store, ctx: dict, reflection_sets: list[str]) -> tuple[dict, str]:
    with store.locked():
        return _create_summary_export_locked(store, ctx, reflection_sets)


def _create_summary_export_locked(store: Store, ctx: dict, reflection_sets: list[str]) -> tuple[dict, str]:
    data = class_data(store, ctx, reflection_sets)
    if not data["topics"]:
        raise ValueError("No topic has enough valid reflections to summarise (small-group suppression).")
    summary_id = f"S{stamp()}"
    n = 1
    while store.get_summary_export(summary_id):
        n += 1
        summary_id = f"S{stamp()}-{n}"
    template = PROMPT_FILE.read_text(encoding="utf-8")
    values = {
        "<<PROMPT_VERSION>>": PROMPT_VERSION,
        "<<SUMMARY_ID>>": summary_id,
        "<<CONTEXT_VERSION>>": ctx["context_version"],
        "<<K>>": str(data["k_min_valid_reflections"]),
        "<<SIGNAL_DEFINITIONS>>": "\n".join(f"- {k}: {v}" for k, v in SIGNALS.items()),
        # Inserted last, so text inside the data is never treated as a placeholder.
        "<<CLASS_DATA>>": json.dumps({"topics": data["topics"]}, indent=2, ensure_ascii=False),
    }
    prompt = template
    for key, val in values.items():
        prompt = prompt.replace(key, val)
    manifest = {
        "summary_id": summary_id, "created_at": now_iso(),
        "prompt_version": PROMPT_VERSION, "prompt_template_sha256": sha256_text(template),
        "prompt_sha256": sha256_text(prompt),
        "context_version": ctx["context_version"], "context_sha256": ctx["_sha256"],
        "reflection_sets": reflection_sets, "class_data": data, "class_data_sha256": data_hash(data),
        "masked_sources": masked_sources(store, data),
    }
    store.save_summary_export(manifest, prompt)
    return manifest, prompt


@dataclass
class SummaryReport:
    errors: list[str] = field(default_factory=list)        # whole reply rejected
    summary_id: str = ""
    accepted: dict = field(default_factory=dict)           # topic_id -> {section: [elements]}
    rejected: list[dict] = field(default_factory=list)     # {"where":..., "reasons":[...]}
    missing_topics: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def can_save(self) -> bool:
        return not self.errors and bool(self.accepted)


def _check_text(value, limit) -> list[str]:
    if not isinstance(value, str) or not value.strip():
        return ["empty text"]
    problems = []
    if len(value) > limit:
        problems.append(f"longer than {limit} characters")
    if re.search(r"\d", _ALLOWED_IDS.sub("", value)):
        problems.append("contains a number (statistics come from the software only)")
    if _QUANTITY.search(value):
        problems.append(f"contains a quantity word ('{_QUANTITY.search(value).group(0)}'); "
                        "statistics come from the software only")
    return problems


def _check_element(el, section: str, topic: dict) -> list[str]:
    fields, limit = SECTIONS[section]
    expected = set(fields) | {"supporting_reflection_ids"} | ({"related_signals"} if section == "themes" else set())
    if not isinstance(el, dict):
        return ["not a JSON object"]
    problems = [f"missing field '{f}'" for f in sorted(expected - set(el))]
    if problems:
        return problems
    for f in fields:
        problems += [f"{f}: {p}" for p in _check_text(el[f], 80 if f in ("theme", "for_theme") else limit)]
    ids = el["supporting_reflection_ids"]
    topic_refl = {r["reflection_id"]: r for r in topic["reflections"]}
    if not isinstance(ids, list) or not ids:
        problems.append("supporting_reflection_ids must be a non-empty list")
        ids = []
    else:
        problems += [f"reflection '{i}' is not one of this topic's reflections" for i in ids
                     if not isinstance(i, str) or i not in topic_refl]
        if len(set(map(str, ids))) != len(ids):
            problems.append("a reflection ID is listed twice")
    if section == "themes":
        sig = el["related_signals"]
        if not isinstance(sig, list):
            problems.append("related_signals must be a list")
        else:
            cited = {s["label"] for i in ids if isinstance(i, str) and i in topic_refl
                     for s in topic_refl[i]["signals"]}
            for s in sig:
                if not isinstance(s, str) or s not in SIGNALS:
                    problems.append(f"unknown signal '{s}'")
                elif s not in cited:
                    problems.append(f"signal '{s}' is not carried by any of the supporting reflections")
    return problems


def validate_summary(store: Store, ctx: dict, text: str) -> SummaryReport:
    rep = SummaryReport()
    data, err = extract_json(text)
    if err:
        rep.errors.append(err)
        return rep
    if not isinstance(data, dict) or not isinstance(data.get("topics"), list):
        rep.errors.append("The JSON must be an object with a 'topics' list.")
        return rep
    rep.summary_id = data.get("summary_id", "")
    man = store.get_summary_export(rep.summary_id)
    if man is None:
        rep.errors.append(f"Unknown summary_id '{rep.summary_id}': no class-summary export with this ID exists.")
        return rep
    if any(i["summary_id"] == rep.summary_id for i in store.summary_imports()):
        rep.errors.append("A reply for this summary has already been imported; it is not imported again.")
    if data.get("context_version") != man["context_version"] or ctx["_sha256"] != man["context_sha256"]:
        rep.errors.append("The course context differs from the one used for this export. Export a new summary prompt.")
    if data.get("prompt_version") != man["prompt_version"] or man["prompt_version"] != PROMPT_VERSION:
        rep.errors.append("prompt_version does not match. Export a new summary prompt.")
    if man.get('masked_sources') is not None and masked_sources(store, man['class_data']) != man['masked_sources']:
        rep.errors.append('Masked source text changed after the summary export. Export a new summary prompt.')
    if data_hash(class_data(store, ctx, man["reflection_sets"])) != man["class_data_sha256"]:
        rep.errors.append("The class data changed after this summary prompt was exported (new results or "
                          "review decisions). Export a new summary prompt.")
    if rep.errors:
        return rep

    exported = {t["topic_id"]: t for t in man["class_data"]["topics"]}
    tids = [t.get("topic_id") if isinstance(t, dict) else None for t in data["topics"]]
    for t, tid in zip(data["topics"], tids):
        if not isinstance(tid, str) or tid not in exported:
            rep.rejected.append({"where": f"topic {tid}", "reasons": ["topic is not in the exported class data "
                                                                     "(unknown or suppressed)"]})
            continue
        if tids.count(tid) > 1:
            rep.rejected.append({"where": f"topic {tid}", "reasons": ["topic appears more than once"]})
            continue
        kept = {}
        for section in SECTIONS:
            elements = t.get(section)
            if not isinstance(elements, list):
                rep.rejected.append({"where": f"{tid} {section}", "reasons": ["missing or not a list"]})
                elements = []
            if len(elements) > MAX_PER_SECTION:
                rep.warnings.append(f"{tid} {section}: only the first {MAX_PER_SECTION} entries are kept")
            good = []
            for n, el in enumerate(elements[:MAX_PER_SECTION], 1):
                problems = _check_element(el, section, exported[tid])
                if problems:
                    rep.rejected.append({"where": f"{tid} {section} #{n}", "reasons": problems})
                else:
                    good.append(el)
            kept[section] = good
        titles = {th["theme"] for th in kept["themes"]}
        for s in kept["teaching_suggestions"]:
            if s["for_theme"] not in titles:
                rep.warnings.append(f"{tid}: suggestion '{s['suggestion'][:40]}…' names a theme that is not among "
                                    "the accepted themes")
        if kept["themes"]:
            rep.accepted[tid] = kept
        else:
            rep.rejected.append({"where": f"topic {tid}", "reasons": ["no valid theme; topic not imported"]})
    rep.missing_topics = [tid for tid in exported if tid not in tids]
    return rep


def save_summary_import(store: Store, ctx: dict, text: str, assistant: str, model_name: str, *, local_execution: dict | None = None) -> SummaryReport:
    if assistant not in ASSISTANTS:
        raise ValueError(f"Choose the chat assistant ({', '.join(ASSISTANTS)}).")
    if not model_name.strip():
        raise ValueError("Enter the model name shown in the chat.")
    with store.locked():
        return _save_summary_locked(store, ctx, text, assistant, model_name, local_execution)


def _save_summary_locked(store: Store, ctx: dict, text: str, assistant: str, model_name: str, local_execution=None) -> SummaryReport:
    rep = validate_summary(store, ctx, text)
    if not rep.can_save:
        return rep
    man = store.get_summary_export(rep.summary_id)
    import_id = f"SI{stamp()}"
    while any(i.get("import_id") == import_id for i in store.summary_imports()):
        import_id += "x"
    store.save_summary_import({
        "import_id": import_id, "summary_id": rep.summary_id, "imported_at": now_iso(),
        "label": DRAFT_LABEL,
        "assistant": assistant, "model_name_entered_by_user": model_name,
        "local_execution": local_execution,
        "provenance_note": ("Generated via local Ollama by ClassPulse; model tag returned by the local service. "
                            "Format and evidence checks do not establish analysis correctness."
                            if local_execution else "Manually copied from a chat assistant; assistant and model name were entered by "
                            "the user and are not verified by this software. Not a live API call."),
        "prompt_version": man["prompt_version"], "context_version": man["context_version"],
        "reflection_sets": man["reflection_sets"], "class_data_sha256": man["class_data_sha256"],
        "raw_response": text,
        "accepted": rep.accepted,
        "report": {"rejected": rep.rejected, "missing_topics": rep.missing_topics, "warnings": rep.warnings},
    })
    return rep


def current_draft(store: Store, ctx: dict, reflection_sets: list[str]) -> tuple[dict | None, bool]:
    """Latest imported draft for these sets, and whether it still matches the current class data."""
    drafts = [i for i in store.summary_imports() if i.get("reflection_sets") == reflection_sets]
    if not drafts:
        return None, False
    latest = max(drafts, key=lambda i: i["imported_at"])
    return latest, latest["class_data_sha256"] == data_hash(class_data(store, ctx, reflection_sets))
