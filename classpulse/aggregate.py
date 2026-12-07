"""Class-level summary of the official (validated, or human-accepted) results.

Small-group suppression: a topic is shown only when it has at least K_MIN_VALID valid
reflections (counted as reflections, not people: reflections are anonymous). A suppressed topic
contributes no counts, paraphrases, quotes or export rows; only "suppressed" is reported.
Counts are numbers of AI-assigned labels, not verified correct labels.

Totals follow the same rule (complementary suppression): the number of included reflections is given only for
the topics that are shown, and the total number of submitted reflections is withheld whenever it would let
someone work out how many valid reflections a suppressed topic has (when that remainder is between 1 and k-1).
"""
from collections import Counter

from .context import topic_title
from .dataset import reflection_set
from .schema import SIGNALS
from .status import record_statuses
from .store import Store, effective_status

K_MIN_VALID = 5
# Draft rule, pending team confirmation: an issue signal is "recurring" in a topic when at least
# this many valid reflections in that topic carry it. Comprehension is not an issue.
RECURRING_MIN = 2
ISSUE_SIGNALS = [s for s in SIGNALS if s != "demonstrated_comprehension"]
NOTICE = ("Manually imported AI analysis results (copied from a chat assistant by a person), not live API calls. "
          "Counts are numbers of AI-assigned labels, not verified correct labels. No accuracy is shown.")


def summarize(store: Store, ctx: dict, k: int = K_MIN_VALID, reflection_sets: list[str] | None = None) -> dict:
    """reflection_sets: e.g. ["dev"]; None = all sets. Suppression is applied within the selection."""
    reflections = {rid: r for rid, r in store.reflection_map().items()
                   if reflection_sets is None or reflection_set(r) in reflection_sets}
    results = {rid: r for rid, r in store.results().items() if rid in reflections}
    all_status = record_statuses(store)
    statuses = Counter(all_status[rid] for rid in reflections)
    official = [r["result"] for r in results.values() if effective_status(r) == "official"]
    accepted = {rid for rid, r in results.items() if r.get("review") and effective_status(r) == "official"}

    topics = []
    for t in ctx["topics"]:
        items = [i for i in official if i["topic_id"] == t["topic_id"]]
        entry = {"topic_id": t["topic_id"], "title": topic_title(ctx, t["topic_id"])}
        if len(items) < k:
            topics.append({**entry, "suppressed": True,
                           "note": f"Fewer than {k} valid reflections (including none): nothing is shown."})
            continue
        signals = Counter(s["label"] for i in items for s in i["signals"])
        objectives = Counter(o for i in items for o in i["objective_ids"])
        topics.append({
            **entry,
            "suppressed": False,
            "valid_reflections": len(items),
            "signal_counts": {s: signals.get(s, 0) for s in SIGNALS},
            "objective_counts": dict(sorted(objectives.items())),
            "recurring_issues": [s for s in ISSUE_SIGNALS if signals.get(s, 0) >= RECURRING_MIN],
            "paraphrases": [{"reflection_id": i["reflection_id"], "text": i["paraphrase"]} for i in items],
            "evidence": [{"reflection_id": i["reflection_id"], "label": s["label"], "quote": s["evidence"]}
                         for i in items for s in i["signals"]],
            "human_accepted": sum(1 for i in items if i["reflection_id"] in accepted),
        })
    return {
        "notice": NOTICE,
        "reflection_sets": reflection_sets or "all",
        "k_min_valid_reflections": k,
        "recurring_rule": f"issue signal carried by at least {RECURRING_MIN} valid reflections in the topic (draft rule)",
        "totals": safe_totals(statuses, topics, k),
        "topics": topics,
    }


def safe_totals(statuses: Counter, topics: list[dict], k: int) -> dict:
    """Status counts that cannot reveal the size of a suppressed topic (see module docstring)."""
    shown = sum(t["valid_reflections"] for t in topics if not t["suppressed"])
    remainder = statuses.get("included", 0) - shown            # valid reflections in suppressed topics
    safe = remainder == 0 or remainder >= k
    return {
        "submitted": sum(statuses.values()) if safe else None,
        "awaiting_analysis": statuses.get("awaiting", 0) + statuses.get("rerun", 0),
        "awaiting_rerun": statuses.get("rerun", 0),
        "needs_review": statuses.get("review", 0),
        "included_in_shown_topics": shown,
        "excluded_after_review": statuses.get("excluded", 0) if safe else None,
        "withheld_note": None if safe else ("Total submitted and excluded counts are withheld because they would "
                                            "reveal how many valid reflections a topic below the minimum has."),
    }


def export_summary(store: Store, ctx: dict, reflection_sets: list[str] | None = None) -> dict:
    """The downloadable summary: built from summarize(), so the same suppression applies."""
    return {
        **summarize(store, ctx, reflection_sets=reflection_sets),
        "context_version": ctx["context_version"],
        "context_sha256": ctx["_sha256"],
        "imports": [{"import_id": i["import_id"], "batch_id": i["batch_id"], "imported_at": i["imported_at"],
                     **store.import_metadata(i), "prompt_version": i["prompt_version"]} for i in store.imports()],
    }
