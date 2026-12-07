"""Import a pasted AI reply: extract the JSON, check it against the batch manifest, save it.

The importer only receives reply text, however it was obtained (today: copied by hand from a
chat assistant; a future API client would hand over the same text). Nothing is auto-corrected.

Batch-level problems reject the whole import. Item-level problems reject that item only.
Items that are structurally valid but need a human look are saved as "held" and stay out of the
faculty summary until a reviewer accepts them.
"""
import json
import re
from dataclasses import dataclass, field

from .context import objective_ids, sha256_text, topic_ids
from .export import PROMPT_VERSION
from .schema import ASSISTANTS, MAX_PARAPHRASE_CHARS, RESULT_FIELDS, SIGNALS
from .store import Store, now_iso, stamp

_FENCE_RE = re.compile(r"```[ \t]*(?:json|JSON)?[ \t]*\n(.*?)```", re.S)


@dataclass
class ImportReport:
    errors: list[str] = field(default_factory=list)      # batch-level: nothing can be imported
    batch_id: str = ""
    official: list[dict] = field(default_factory=list)   # result items ready for the summary
    held: list[dict] = field(default_factory=list)       # {"item":..., "reasons":[...]}
    rejected: list[dict] = field(default_factory=list)   # {"reflection_id":..., "reasons":[...]}
    missing: list[str] = field(default_factory=list)     # exported but not in the reply
    warnings: list[str] = field(default_factory=list)

    @property
    def can_save(self) -> bool:
        return not self.errors and bool(self.official or self.held)


def extract_json(text: str):
    """Return (object, error). Accepts one fenced code block, or a bare JSON object."""
    blocks = _FENCE_RE.findall(text)
    if len(blocks) > 1:
        return None, f"The reply contains {len(blocks)} code blocks; expected exactly one."
    candidate = blocks[0] if blocks else text[text.find("{"): text.rfind("}") + 1]
    if not candidate.strip():
        return None, "No JSON object was found in the reply."
    try:
        return json.loads(candidate), None
    except json.JSONDecodeError as exc:
        return None, f"The JSON could not be parsed: {exc}"


def _norm(s: str) -> str:
    # Only whitespace is normalised (runs of spaces/line breaks -> one space); nothing else.
    return " ".join(s.split())


def _check_item(item, ctx: dict) -> list[str]:
    if not isinstance(item, dict):
        return ["result item is not a JSON object"]
    problems = [f"missing field '{f}'" for f in RESULT_FIELDS if f not in item]
    if problems:
        return problems
    if not isinstance(item["topic_id"], str) or item["topic_id"] not in topic_ids(ctx):
        problems.append(f"unknown topic_id '{item['topic_id']}'")
    if not isinstance(item["objective_ids"], list):
        problems.append("objective_ids is not a list")
    else:
        allowed = objective_ids(ctx, item["topic_id"]) if isinstance(item["topic_id"], str) else set()
        problems += [f"objective '{o}' does not belong to topic '{item['topic_id']}'"
                     for o in item["objective_ids"] if not isinstance(o, str) or o not in allowed]
    if not isinstance(item["signals"], list):
        problems.append("signals is not a list")
    else:
        seen = set()
        for s in item["signals"]:
            if not isinstance(s, dict) or set(s) != {"label", "evidence"}:
                problems.append("each signal must have exactly 'label' and 'evidence'")
                continue
            if not isinstance(s["label"], str) or s["label"] not in SIGNALS:
                problems.append(f"unknown signal label '{s['label']}'")
            elif s["label"] in seen:
                problems.append(f"signal label '{s['label']}' appears twice")
            else:
                seen.add(s["label"])
            if not isinstance(s["evidence"], str) or not s["evidence"].strip():
                problems.append(f"empty evidence for '{s['label']}'")
    if not isinstance(item["paraphrase"], str) or not item["paraphrase"].strip():
        problems.append("paraphrase is empty")
    elif len(item["paraphrase"]) > MAX_PARAPHRASE_CHARS:
        problems.append(f"paraphrase longer than {MAX_PARAPHRASE_CHARS} characters")
    if not isinstance(item["needs_review"], bool):
        problems.append("needs_review is not true/false")
    if not isinstance(item["review_reason"], str):
        problems.append("review_reason is not text")
    elif item["needs_review"] is True and not item["review_reason"].strip():
        problems.append("needs_review is true but review_reason is empty")
    return problems


def validate(store: Store, ctx: dict, text: str) -> ImportReport:
    rep = ImportReport()
    data, err = extract_json(text)
    if err:
        rep.errors.append(err)
        return rep
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        rep.errors.append("The JSON must be an object with a 'results' list.")
        return rep

    rep.batch_id = data.get("batch_id", "")
    manifest = store.get_export(rep.batch_id)
    if manifest is None:
        rep.errors.append(f"Unknown batch_id '{rep.batch_id}': no export with this ID exists on this computer.")
        return rep
    if data.get("context_version") != manifest["context_version"]:
        rep.errors.append(f"context_version '{data.get('context_version')}' does not match the exported "
                          f"'{manifest['context_version']}'.")
    if data.get("prompt_version") != manifest["prompt_version"]:
        rep.errors.append(f"prompt_version '{data.get('prompt_version')}' does not match the exported "
                          f"'{manifest['prompt_version']}'.")
    if ctx["_sha256"] != manifest["context_sha256"]:
        rep.errors.append("The course context file has changed since this batch was exported. Export a new batch.")
    if manifest["prompt_version"] != PROMPT_VERSION:
        rep.errors.append("This batch was exported with an older prompt version. Export a new batch.")

    # Hashes are computed by the software: the reflections must be unchanged since export.
    current = store.reflection_map()
    for m in manifest["reflections"]:
        r = current.get(m["reflection_id"])
        if r is None or sha256_text(r["masked_text"]) != m["masked_sha256"]:
            rep.errors.append(f"Reflection {m['reflection_id']} changed or disappeared after export. Export a new batch.")
    if rep.errors:
        return rep

    exported = {m["reflection_id"]: m for m in manifest["reflections"]}
    existing = store.results()
    ids = [i.get("reflection_id") if isinstance(i, dict) and isinstance(i.get("reflection_id"), str) else None
           for i in data["results"]]
    duplicated = {i for i in ids if i is not None and ids.count(i) > 1}

    extra_keys = set()
    for item, rid in zip(data["results"], ids):
        if rid is None:
            rep.rejected.append({"reflection_id": "?", "reasons": ["result item has no text reflection_id"]})
            continue
        if rid in duplicated:
            rep.rejected.append({"reflection_id": rid, "reasons": ["reflection_id appears more than once in the reply"]})
            continue
        if rid not in exported:
            rep.rejected.append({"reflection_id": str(rid), "reasons": ["reflection_id is not part of this batch"]})
            continue
        if rid in existing:
            rep.rejected.append({"reflection_id": rid, "reasons": [
                f"already imported (from batch {existing[rid]['batch_id']}); not counted again"]})
            continue
        problems = _check_item(item, ctx)
        if problems:
            rep.rejected.append({"reflection_id": rid, "reasons": problems})
            continue
        extra_keys |= set(item) - set(RESULT_FIELDS)
        clean = {f: item[f] for f in RESULT_FIELDS}

        reasons = []
        masked = _norm(current[rid]["masked_text"])
        bad = [s["label"] for s in clean["signals"] if _norm(s["evidence"]) not in masked]
        if bad:
            reasons.append("evidence not found word-for-word in the reflection text: " + ", ".join(bad))
        if clean["topic_id"] != exported[rid]["topic_id"]:
            reasons.append(f"model topic {clean['topic_id']} differs from the selected topic {exported[rid]['topic_id']}")
        if clean["needs_review"]:
            reasons.append("model flagged for review: " + clean["review_reason"])
        if reasons:
            rep.held.append({"item": clean, "reasons": reasons})
        else:
            rep.official.append(clean)

    seen = {i for i in ids if i in exported}
    rep.missing = [rid for rid in exported if rid not in seen]
    if extra_keys:
        rep.warnings.append("Ignored unexpected fields: " + ", ".join(sorted(extra_keys)))
    return rep


def save_import(store: Store, ctx: dict, text: str, assistant: str, model_name: str, *, local_execution: dict | None = None) -> ImportReport:
    """Re-validates (state may have changed since the preview) and saves if anything is importable.
    assistant and model_name are recorded exactly as the user entered them."""
    if assistant not in ASSISTANTS:
        raise ValueError(f"Choose the chat assistant ({', '.join(ASSISTANTS)}).")
    if not model_name.strip():
        raise ValueError("Enter the model name shown in the chat.")
    with store.locked():   # check and save as one step, so no other program can change the data in between
        return _save_import_locked(store, ctx, text, assistant, model_name, local_execution)


def _save_import_locked(store: Store, ctx: dict, text: str, assistant: str, model_name: str, local_execution=None) -> ImportReport:
    rep = validate(store, ctx, text)
    if not rep.can_save:
        return rep
    manifest = store.get_export(rep.batch_id)
    import_id = f"I{stamp()}"
    while any(i.get("import_id") == import_id for i in store.imports()):
        import_id += "x"
    store.save_import({
        "import_id": import_id,
        "batch_id": rep.batch_id,
        "imported_at": now_iso(),
        "assistant": assistant,
        "model_name_entered_by_user": model_name,
        "local_execution": local_execution,
        "provenance_note": ("Generated via local Ollama by ClassPulse; model tag returned by the local service. "
                            "Format and evidence checks do not establish analysis correctness."
                            if local_execution else "Manually copied from a chat assistant; assistant and model name were entered by "
                            "the user and are not verified by this software. Not a live API call."),
        "prompt_version": manifest["prompt_version"],
        "context_version": manifest["context_version"],
        "context_sha256": manifest["context_sha256"],
        "raw_response": text,
        "report": {"official": [i["reflection_id"] for i in rep.official],
                   "held": [{"reflection_id": h["item"]["reflection_id"], "reasons": h["reasons"]} for h in rep.held],
                   "rejected": rep.rejected, "missing": rep.missing, "warnings": rep.warnings},
    })
    results = store.results()
    for item in rep.official:
        results[item["reflection_id"]] = {"batch_id": rep.batch_id, "import_id": import_id,
                                          "status": "official", "hold_reasons": [], "result": item, "review": None}
    for h in rep.held:
        results[h["item"]["reflection_id"]] = {"batch_id": rep.batch_id, "import_id": import_id,
                                               "status": "held", "hold_reasons": h["reasons"],
                                               "result": h["item"], "review": None}
    store.save_results(results)
    return rep
