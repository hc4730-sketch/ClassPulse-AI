"""Course context: topics, source quotes and learning objectives (data/classpulse/course_context.json)."""
import hashlib
import json
from pathlib import Path

CONTEXT_FILE = Path(__file__).resolve().parent.parent / "data" / "classpulse" / "course_context.json"


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def load_context(path: Path = CONTEXT_FILE) -> dict:
    ctx = json.loads(Path(path).read_text(encoding="utf-8"))
    # Computed by the software over the whole file content (canonical form), so any edit to the
    # context changes the hash even if nobody bumps context_version.
    ctx["_sha256"] = sha256_text(json.dumps(ctx, sort_keys=True, ensure_ascii=False))
    return ctx


def topic_ids(ctx: dict) -> list[str]:
    return [t["topic_id"] for t in ctx["topics"]]


def objective_ids(ctx: dict, topic_id: str) -> set[str]:
    for t in ctx["topics"]:
        if t["topic_id"] == topic_id:
            return {o["objective_id"] for o in t["objectives"]}
    return set()


def topic_title(ctx: dict, topic_id: str) -> str:
    return next((t["title"] for t in ctx["topics"] if t["topic_id"] == topic_id), topic_id)
