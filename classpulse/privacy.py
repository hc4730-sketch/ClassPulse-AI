"""Masking a reflection before it leaves this computer, reusing the existing pii package unchanged.

Rules + the local Piiranha model are combined exactly like the old demo's Hybrid method
(shared overlap resolution and [NAME]/[PHONE]/[EMAIL] replacement). Piiranha is used only for
this masking step; it does not analyse or summarise anything.
"""
from collections import Counter
from dataclasses import dataclass, field

from pii import rules
from pii.ai_model import TextTooLongError  # noqa: F401  (re-exported for callers)
from pii.masking import apply_mask, resolve
from pii.spans import LABELS, MaskedSpan

METHOD = "rules + local AI model (Piiranha)"


class MaskingUnavailable(RuntimeError):
    pass


@dataclass
class MaskResult:
    masked_text: str
    regions: list[MaskedSpan] = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    tokens: int = 0
    out_of_scope_tags: list[str] = field(default_factory=list)  # tag names only, never the text
    ignored: list = field(default_factory=list)  # (text, tag) for on-screen preview only; never stored


def stored_record(topic_id: str, source: str, m: MaskResult, split: str | None = None) -> dict:
    """What is written to disk for one reflection: the masked text and masking facts, never the original."""
    record = {"topic_id": topic_id, "masked_text": m.masked_text, "source": source,
              "masking": {"method": METHOD, "counts": m.counts, "model_tokens": m.tokens,
                          "out_of_scope_tags": m.out_of_scope_tags}}
    return {**record, "split": split} if split else record


def mask_reflection(text: str, detector) -> MaskResult:
    """Raises MaskingUnavailable if the model is not loaded, TextTooLongError if the text exceeds
    the masking model's 256-token limit (nothing is truncated)."""
    if detector is None:
        raise MaskingUnavailable("The masking model is not available, so the reflection cannot be masked.")
    tokens = detector.check_length(text)
    ai_spans, ignored = detector.detect(text)
    regions = resolve(rules.detect(text) + ai_spans)
    counts = Counter(r.label for r in regions)
    return MaskResult(apply_mask(text, regions), regions, {k: counts.get(k, 0) for k in LABELS}, tokens,
                      sorted({tag for _, tag in ignored}), ignored)
