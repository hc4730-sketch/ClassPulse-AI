"""Build one batch of masked reflections into the fixed analysis prompt.

The software computes every hash and keeps it in the batch manifest; the model only sees and
echoes identifiers (batch_id, context_version, prompt_version, reflection_id).
Reflections are embedded as JSON strings, so quotes and line breaks in a reflection cannot change
the prompt's structure. That does not stop a model from following instructions written inside a
reflection; this is tested as a scenario, not assumed to be prevented.
"""
import json
from pathlib import Path

from .context import sha256_text
from .dataset import reflection_set
from .schema import SIGNALS
from .store import Store, now_iso, stamp

PROMPT_FILE = Path(__file__).resolve().parent / "prompts" / "analyze_batch.md"
PROMPT_VERSION = "analyze-v0.1"
MAX_BATCH = 25


def pending_reflections(store: Store) -> list[dict]:
    """Reflections that have no analysis result yet (official, held or excluded)."""
    done = store.results()
    return [r for r in store.reflections() if r["reflection_id"] not in done]


def _context_for_prompt(ctx: dict) -> str:
    topics = [{
        "topic_id": t["topic_id"],
        "title": t["title"],
        "description": t["description"],
        "key_wording_from_course_brief": [q["text"] for q in t["source_quotes"]],
        "objectives": [{"objective_id": o["objective_id"], "text": o["text"]} for o in t["objectives"]],
    } for t in ctx["topics"]]
    return json.dumps({"course": ctx["course"]["title"], "topics": topics}, indent=2, ensure_ascii=False)


def build_prompt(template: str, batch_id: str, ctx: dict, reflections: list[dict]) -> str:
    items = [{"reflection_id": r["reflection_id"], "selected_topic_id": r["topic_id"], "text": r["masked_text"]}
             for r in reflections]
    values = {
        "<<PROMPT_VERSION>>": PROMPT_VERSION,
        "<<CONTEXT_VERSION>>": ctx["context_version"],
        "<<BATCH_ID>>": batch_id,
        "<<COUNT>>": str(len(items)),
        "<<SIGNAL_DEFINITIONS>>": "\n".join(f"- {k}: {v}" for k, v in SIGNALS.items()),
        "<<COURSE_CONTEXT>>": _context_for_prompt(ctx),
        # Inserted last, so text inside a reflection is never treated as a placeholder.
        "<<REFLECTIONS>>": json.dumps(items, indent=2, ensure_ascii=False),
    }
    out = template
    for key, val in values.items():
        out = out.replace(key, val)
    return out


def create_batch(store: Store, ctx: dict, reflections: list[dict]) -> tuple[dict, str]:
    with store.locked():
        return _create_batch_locked(store, ctx, reflections)


def _create_batch_locked(store: Store, ctx: dict, reflections: list[dict]) -> tuple[dict, str]:
    if not reflections:
        raise ValueError("There are no reflections to export.")
    if len(reflections) > MAX_BATCH:
        raise ValueError(f"A batch can hold at most {MAX_BATCH} reflections.")
    sets = {reflection_set(r) for r in reflections}
    if len(sets) > 1:
        raise ValueError("A batch must not mix reflection sets (" + ", ".join(sorted(sets)) + ").")
    batch_id = f"B{stamp()}"
    n = 1
    while store.get_export(batch_id):
        n += 1
        batch_id = f"B{stamp()}-{n}"
    template = PROMPT_FILE.read_text(encoding="utf-8")
    prompt = build_prompt(template, batch_id, ctx, reflections)
    manifest = {
        "batch_id": batch_id,
        "created_at": now_iso(),
        "prompt_version": PROMPT_VERSION,
        "prompt_template_sha256": sha256_text(template),
        "prompt_sha256": sha256_text(prompt),
        "context_version": ctx["context_version"],
        "context_sha256": ctx["_sha256"],
        "reflection_set": sets.pop(),
        "reflections": [{"reflection_id": r["reflection_id"], "topic_id": r["topic_id"],
                         "masked_sha256": sha256_text(r["masked_text"])} for r in reflections],
    }
    store.save_export(manifest, prompt)
    return manifest, prompt
