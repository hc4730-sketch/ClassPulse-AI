"""Shared data structures used by all three methods."""
from dataclasses import dataclass, field

# The only categories this MVP detects and masks.
LABELS = ("NAME", "PHONE", "EMAIL")

# Fixed, pre-declared priority for cross-category overlaps (highest first).
# Decided before looking at any results; applied identically to every method.
LABEL_PRIORITY = {"EMAIL": 0, "PHONE": 1, "NAME": 2}


@dataclass(frozen=True)
class Span:
    """One detection from a single method: character offsets into the original text."""
    start: int
    end: int
    label: str
    source: str  # "rules" or "ai"
    rule: str = ""  # which regex / model tag produced it (for inspection)
    score: float | None = None


@dataclass
class MaskedSpan:
    """One region that is actually replaced in the output, plus the detections behind it."""
    start: int
    end: int
    label: str
    members: list[Span] = field(default_factory=list)
    note: str = ""
