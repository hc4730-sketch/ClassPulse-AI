"""Overlap resolution and tag replacement, shared by Traditional, AI-Based and Hybrid.

Every method passes its raw detections through `resolve` and `apply_mask`, so the
replacement behaviour is identical; Hybrid simply feeds in rules + AI detections together.
"""
from .spans import LABEL_PRIORITY, MaskedSpan, Span


def _overlaps(a_start, a_end, b_start, b_end):
    # Strict overlap: spans that only touch (a_end == b_start) are NOT merged.
    return a_start < b_end and b_start < a_end


def resolve(spans: list[Span]) -> list[MaskedSpan]:
    """Turn raw detections into non-overlapping regions to mask.

    1. Exact duplicates (same start, end, label) are collapsed, keeping every source.
    2. Spans that truly overlap are grouped (transitively).
       - Same category: the region covers the union of the group.
       - Different categories: the region still covers the union (so no fragment of
         either detection is left visible) and takes the label with the highest fixed
         priority EMAIL > PHONE > NAME. The note records the conflict.
    3. Touching but non-overlapping spans stay separate.
    """
    if not spans:
        return []
    ordered = sorted(spans, key=lambda s: (s.start, s.end))
    groups: list[list[Span]] = []
    group_end = -1
    for s in ordered:
        if groups and _overlaps(groups[-1][0].start, group_end, s.start, s.end):
            groups[-1].append(s)
            group_end = max(group_end, s.end)
        else:
            groups.append([s])
            group_end = s.end

    result = []
    for g in groups:
        start = min(s.start for s in g)
        end = max(s.end for s in g)
        labels = {s.label for s in g}
        label = min(labels, key=LABEL_PRIORITY.__getitem__)
        keys = {(s.start, s.end, s.label) for s in g}
        notes = []
        if len(g) > 1 and len(keys) == 1:
            notes.append("duplicate detections")
        elif len(keys) > 1 and len(labels) == 1:
            notes.append("overlapping detections merged (union of ranges)")
        if len(labels) > 1:
            notes.append("category conflict " + "/".join(sorted(labels, key=LABEL_PRIORITY.__getitem__))
                         + f" -> {label} by fixed priority; union of ranges masked")
        result.append(MaskedSpan(start, end, label, members=g, note="; ".join(notes)))
    return result


def apply_mask(text: str, regions: list[MaskedSpan]) -> str:
    """Replace each region with its tag, e.g. [NAME]. Regions must not overlap."""
    out, pos = [], 0
    for r in sorted(regions, key=lambda r: r.start):
        if r.start < pos:
            raise ValueError("apply_mask received overlapping regions")
        out.append(text[pos:r.start])
        out.append(f"[{r.label}]")
        pos = r.end
    out.append(text[pos:])
    return "".join(out)
