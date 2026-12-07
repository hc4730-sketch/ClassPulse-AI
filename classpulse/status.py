"""Where each reflection is in the (semi-manual) analysis process.

awaiting   submitted; no AI result imported yet (it may already be in an exported prompt)
rerun      submitted; the last imported AI reply for it was rejected or did not include it, so it has to be
           analysed again
review     an AI result was imported but needs a human decision before it can be used
included   "Included in summary": the AI result passed the format and evidence checks, or a reviewer accepted it.
           This says nothing about whether the AI judgement is correct. It is shown to faculty once its topic has
           at least k valid reflections
excluded   a reviewer excluded the AI result
Submitting a reflection never means it has been analysed: analysis happens when an administrator pastes the
prompt into a chat assistant and imports the reply.
"""
from .store import Store, effective_status

ORDER = ("awaiting", "rerun", "review", "included", "excluded")
LABELS = {
    "awaiting": "Awaiting analysis",
    "rerun": "Awaiting analysis again (last reply failed the checks)",
    "review": "Needs review",
    "included": "Included in summary",
    "excluded": "Excluded after review",
}
_FROM_RESULT = {"official": "included", "held": "review", "excluded": "excluded"}


def record_statuses(store: Store) -> dict[str, str]:
    results = store.results()
    failed = set()
    for imp in store.imports():
        failed |= {r["reflection_id"] for r in imp["report"]["rejected"]} | set(imp["report"]["missing"])
    out = {}
    for r in store.reflections():
        rid = r["reflection_id"]
        if rid in results:
            out[rid] = _FROM_RESULT[effective_status(results[rid])]
        else:
            out[rid] = "rerun" if rid in failed else "awaiting"
    return out


def exported_ids(store: Store) -> set[str]:
    return {r["reflection_id"] for b in store.export_ids() for r in store.get_export(b)["reflections"]}
