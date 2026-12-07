"""Local JSON storage for the ClassPulse demo (default: outputs/classpulse/).

reflections.json   masked reflections only (the original text of a form entry is never written)
exports/           one manifest per exported batch (+ the exact prompt text that was exported)
imports/           one record per saved import: raw AI reply, who/what produced it (as entered), report
results.json       one analysis result per reflection, with its status (official / held) and review
corrections.json   append-only corrections of import metadata (assistant / model name)
summaries/         one manifest per exported class-summary prompt (with the software-computed class data)
summary_imports/   imported class-summary drafts: raw AI reply, accepted parts, report
summary_reviews.json  one faculty decision per summary draft

Several local programs can use the same folder (the Streamlit app, and the Chrome extension's local helper). Every
change is made under a small cross-process lock file (.lock in the data folder), so two writers cannot interleave
a read-modify-write; the lock is re-entrant within one process.
"""
import functools
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .schema import ASSISTANTS

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "outputs" / "classpulse"
BATCH_ID_RE = re.compile(r"B\d{8}-\d{6}(?:-\d+)?")
CORRECTABLE_IMPORT_FIELDS = ("assistant", "model_name_entered_by_user")
SUMMARY_ID_RE = re.compile(r"S\d{8}-\d{6}(?:-\d+)?")
SUMMARY_DECISIONS = ("use as a starting point", "do not use")
LOCK_TIMEOUT_S = 15
LOCK_STALE_S = 60      # a lock file older than this is left over from a crashed program and is removed
_THREAD_LOCK = threading.RLock()
_DEPTH: dict[str, int] = {}


class StoreBusy(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _mutating(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.locked():
            return method(self, *args, **kwargs)
    return wrapper


class Store:
    def __init__(self, root: Path | str | None = None):
        self.root = Path(root or os.environ.get("CLASSPULSE_DATA_DIR") or DEFAULT_DIR)
        for sub in ("exports", "imports", "summaries", "summary_imports"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ locking
    @contextmanager
    def locked(self):
        key = str(self.root.resolve())
        with _THREAD_LOCK:
            fd = self._acquire() if _DEPTH.get(key, 0) == 0 else None
            _DEPTH[key] = _DEPTH.get(key, 0) + 1
            try:
                yield
            finally:
                _DEPTH[key] -= 1
                if fd is not None:
                    os.close(fd)
                    (self.root / ".lock").unlink(missing_ok=True)

    def _acquire(self) -> int:
        path, start = self.root / ".lock", time.monotonic()
        while True:
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()}".encode())
                return fd
            except FileExistsError:
                try:
                    if time.time() - path.stat().st_mtime > LOCK_STALE_S:
                        path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() - start > LOCK_TIMEOUT_S:
                    raise StoreBusy("The data folder is busy (another ClassPulse program is writing). Try again.")
                time.sleep(0.05)

    # ------------------------------------------------------------ helpers
    def _read(self, path: Path, default):
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

    def _write(self, path: Path, data):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    # ------------------------------------------------------------ reflections
    def reflections(self) -> list[dict]:
        return self._read(self.root / "reflections.json", [])

    def reflection_map(self) -> dict[str, dict]:
        return {r["reflection_id"]: r for r in self.reflections()}

    @_mutating
    def add_reflection(self, record: dict) -> str:
        items = self.reflections()
        rid = f"R{len(items) + 1:03d}"
        items.append({"reflection_id": rid, **record, "created_at": now_iso()})
        self._write(self.root / "reflections.json", items)
        return rid

    # ------------------------------------------------------------ exports
    @_mutating
    def save_export(self, manifest: dict, prompt: str):
        self._write(self.root / "exports" / f"{manifest['batch_id']}.json", manifest)
        (self.root / "exports" / f"{manifest['batch_id']}.prompt.txt").write_text(prompt, encoding="utf-8")

    def export_ids(self) -> list[str]:
        return sorted(p.stem for p in (self.root / "exports").glob("*.json"))

    def get_export(self, batch_id: str) -> dict | None:
        # batch_id comes from pasted text: only accept the format export.py generates.
        if not isinstance(batch_id, str) or not BATCH_ID_RE.fullmatch(batch_id):
            return None
        return self._read(self.root / "exports" / f"{batch_id}.json", None)

    def get_prompt(self, batch_id: str) -> str:
        return (self.root / "exports" / f"{batch_id}.prompt.txt").read_text(encoding="utf-8")

    # ------------------------------------------------------------ imports and results
    def imports(self) -> list[dict]:
        return [self._read(p, {}) for p in sorted((self.root / "imports").glob("*.json"))]

    @_mutating
    def save_import(self, record: dict):
        self._write(self.root / "imports" / f"{record['import_id']}.json", record)

    # ------------------------------------------------------------ import metadata corrections
    # Append-only: the import record itself is never rewritten. Only who/what produced the reply can be
    # corrected; analysis results and review decisions are not touched by a correction.
    def corrections(self) -> list[dict]:
        return self._read(self.root / "corrections.json", [])

    @_mutating
    def add_import_correction(self, import_id: str, field: str, new_value: str, reason: str,
                              recorded_via: str) -> dict:
        record = next((i for i in self.imports() if i.get("import_id") == import_id), None)
        if record is None:
            raise ValueError(f"Unknown import '{import_id}'.")
        if field not in CORRECTABLE_IMPORT_FIELDS:
            raise ValueError(f"Only {', '.join(CORRECTABLE_IMPORT_FIELDS)} can be corrected.")
        if field == "assistant" and new_value not in ASSISTANTS:
            raise ValueError(f"Assistant must be one of {', '.join(ASSISTANTS)}.")
        if not new_value.strip() or not reason.strip():
            raise ValueError("Both the new value and the reason are required.")
        old = self.import_metadata(record)[field]
        if new_value.strip() == old:
            raise ValueError("The new value is the same as the current value.")
        items = self.corrections()
        entry = {"correction_id": f"C{len(items) + 1:03d}", "import_id": import_id, "field": field,
                 "old_value": old, "new_value": new_value.strip(), "reason": reason.strip(),
                 "recorded_at": now_iso(), "recorded_via": recorded_via}
        self._write(self.root / "corrections.json", items + [entry])
        return entry

    def import_metadata(self, record: dict) -> dict:
        """Current assistant / model name of an import: the original values with corrections applied in order."""
        meta = {f: record[f] for f in CORRECTABLE_IMPORT_FIELDS}
        applied = [c for c in self.corrections() if c["import_id"] == record["import_id"]]
        for c in applied:
            meta[c["field"]] = c["new_value"]
        return {**meta, "corrections": applied}

    # ------------------------------------------------------------ class summaries (AI draft, faculty decides)
    @_mutating
    def save_summary_export(self, manifest: dict, prompt: str):
        self._write(self.root / "summaries" / f"{manifest['summary_id']}.json", manifest)
        (self.root / "summaries" / f"{manifest['summary_id']}.prompt.txt").write_text(prompt, encoding="utf-8")

    def summary_export_ids(self) -> list[str]:
        return sorted(p.stem for p in (self.root / "summaries").glob("*.json"))

    def get_summary_export(self, summary_id: str) -> dict | None:
        if not isinstance(summary_id, str) or not SUMMARY_ID_RE.fullmatch(summary_id):
            return None
        return self._read(self.root / "summaries" / f"{summary_id}.json", None)

    def get_summary_prompt(self, summary_id: str) -> str:
        return (self.root / "summaries" / f"{summary_id}.prompt.txt").read_text(encoding="utf-8")

    def summary_imports(self) -> list[dict]:
        return [self._read(p, {}) for p in sorted((self.root / "summary_imports").glob("*.json"))]

    @_mutating
    def save_summary_import(self, record: dict):
        self._write(self.root / "summary_imports" / f"{record['import_id']}.json", record)

    def summary_reviews(self) -> list[dict]:
        return self._read(self.root / "summary_reviews.json", [])

    @_mutating
    def add_summary_review(self, import_id: str, decision: str, note: str, *, evidence_review_id: str | None = None) -> dict:
        """One final faculty decision per imported summary draft; the draft itself is never changed."""
        if decision not in SUMMARY_DECISIONS:
            raise ValueError(f"Decision must be one of: {', '.join(SUMMARY_DECISIONS)}.")
        if not note.strip():
            raise ValueError("A note from the reviewer is required.")
        if not any(i.get("import_id") == import_id for i in self.summary_imports()):
            raise ValueError(f"Unknown summary import '{import_id}'.")
        reviews = self.summary_reviews()
        if any(r["import_id"] == import_id for r in reviews):
            raise ValueError("This summary draft has already been reviewed; the decision is not changed.")
        entry = {"import_id": import_id, "decision": decision, "note": note.strip(), "at": now_iso(),
                 "evidence_review_id": evidence_review_id}
        self._write(self.root / "summary_reviews.json", reviews + [entry])
        return entry

    def results(self) -> dict[str, dict]:
        return self._read(self.root / "results.json", {})

    @_mutating
    def save_results(self, results: dict[str, dict]):
        self._write(self.root / "results.json", results)

    @_mutating
    def set_review(self, reflection_id: str, decision: str, note: str):
        """Record one human decision. The AI output and hold reasons stay untouched next to it,
        and a decision cannot be overwritten."""
        if decision not in ("accepted", "excluded"):
            raise ValueError(f"Unknown decision '{decision}'.")
        if not note.strip():
            raise ValueError("A reviewer's reason is required.")
        results = self.results()
        if results[reflection_id].get("review"):
            raise ValueError(f"{reflection_id} has already been reviewed; the decision is not changed.")
        results[reflection_id]["review"] = {"decision": decision, "note": note.strip(), "at": now_iso()}
        self.save_results(results)


def effective_status(result: dict) -> str:
    """official: counts in the faculty summary. held: waiting for human review. excluded: rejected by a reviewer."""
    review = result.get("review")
    if review:
        return "official" if review["decision"] == "accepted" else "excluded"
    return result["status"]
