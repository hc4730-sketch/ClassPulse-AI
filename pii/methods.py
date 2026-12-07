"""The three test configurations. Each one runs end-to-end on the same input text:
detection -> shared overlap resolution -> shared tag replacement.
"""
import statistics
import time
from collections import Counter
from dataclasses import dataclass, field

from . import rules
from .masking import apply_mask, resolve
from .spans import LABELS, MaskedSpan

METHODS = ("Traditional", "AI-Based", "Hybrid")
TIMING_REPEATS = 3


@dataclass
class MethodResult:
    method: str
    masked_text: str = ""
    regions: list[MaskedSpan] = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    seconds: float | None = None
    ignored: list = field(default_factory=list)  # out-of-scope model tags, not masked
    error: str = ""


def _traditional(text, detector):
    return rules.detect(text), []


def _ai(text, detector):
    return detector.detect(text)


def _hybrid(text, detector):
    # Runs both detectors again (no reuse of earlier results) so its time is end-to-end.
    ai_spans, ignored = detector.detect(text)
    return rules.detect(text) + ai_spans, ignored


_DETECT = {"Traditional": _traditional, "AI-Based": _ai, "Hybrid": _hybrid}


def _run_once(method, text, detector):
    spans, ignored = _DETECT[method](text, detector)
    regions = resolve(spans)
    return apply_mask(text, regions), regions, ignored


def format_ms(seconds: float) -> str:
    ms = seconds * 1000
    return f"{ms:.3f} ms" if ms < 1 else f"{ms:.1f} ms"


def run_method(method: str, text: str, detector) -> MethodResult:
    """Run one method TIMING_REPEATS times; report the median wall-clock time."""
    if method != "Traditional" and detector is None:
        return MethodResult(method, error="AI model is not available, so this method could not run.")
    times = []
    for _ in range(TIMING_REPEATS):
        t0 = time.perf_counter()
        masked, regions, ignored = _run_once(method, text, detector)
        times.append(time.perf_counter() - t0)
    counts = Counter(r.label for r in regions)
    return MethodResult(method, masked, regions, {label: counts.get(label, 0) for label in LABELS},
                        statistics.median(times), ignored)
