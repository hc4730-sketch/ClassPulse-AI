"""AI-Based Masking: the off-the-shelf Piiranha token-classification model, run locally.

No rules are used here. The model's 17 PII tags are mapped to the three in-scope
categories; all other tags (CITY, STREET, USERNAME, ...) are ignored by this MVP.
"""
import time
from pathlib import Path

from .spans import Span

MODEL_ID = "iiiorg/piiranha-v1-detect-personal-information"
CACHE_DIR = Path(__file__).resolve().parent.parent / ".model_cache"
# Context length stated on the model card ("256 Deberta tokens"), special tokens included.
MAX_TOKENS = 256

TAG_TO_LABEL = {"GIVENNAME": "NAME", "SURNAME": "NAME", "TELEPHONENUM": "PHONE", "EMAIL": "EMAIL"}
NAME_TAGS = {"GIVENNAME", "SURNAME"}
_TRIM_TRAILING = ".,;:!?\"'"
_TRIM_LEADING = "\"'"


MAX_PHONE_DIGITS = 15  # E.164: no phone number has more digits


class TextTooLongError(ValueError):
    pass


def _digits(s: str) -> int:
    return sum(c.isdigit() for c in s)


def decode_words(text: str, words: list[tuple[int, int, str, float]]) -> list[Span]:
    """Build entity spans from word-level predictions.

    `words` = [(start, end, tag, prob), ...] in text order, tag without the "I-" prefix
    ("O" for none). Piiranha uses IO tags (no "B-"), so where one entity ends is decided
    from the tag sequence plus the original text between words:
      - EMAIL: never joined. A standard address contains no spaces, so two EMAIL words
        separated by a space cannot reliably be told apart from two different addresses;
        the model's word-level result is kept (an obfuscated "a [at] b [dot] com" therefore
        shows up as several EMAIL detections).
      - PHONE: consecutive PHONE words join only if separated by spaces/tabs
        ("+44 20 7946 0958") and the joined number has at most 15 digits (E.164 maximum);
        otherwise they stay separate. Two short numbers separated only by a space would
        still be joined.
      - NAME:  consecutive GIVENNAME/SURNAME words join only if separated by spaces/tabs
               (no line break, no untagged word or punctuation in between), and a new
               person starts whenever a GIVENNAME follows a SURNAME.
    This is a heuristic: two different people written back-to-back with only a space
    (e.g. "Anna Ben") cannot be told apart from IO tags alone.
    """
    spans: list[Span] = []
    cur = None  # dict(start, end, label, tags, probs)

    def flush():
        nonlocal cur
        if cur:
            spans.append(Span(cur["start"], cur["end"], cur["label"], "ai",
                              "model tags: " + " ".join(cur["tags"]),
                              round(sum(cur["probs"]) / len(cur["probs"]), 3)))
        cur = None

    for start, end, tag, prob in words:
        # Strip punctuation glued to the word ("Whitfield," -> "Whitfield").
        while end > start and text[end - 1] in _TRIM_TRAILING:
            end -= 1
        while start < end and text[start] in _TRIM_LEADING:
            start += 1
        label = TAG_TO_LABEL.get(tag)
        if label is None or start >= end:
            flush()
            continue
        if cur is not None:
            gap = text[cur["end"]:start]
            same_line_space = gap.strip(" \t") == ""
            joinable = (
                same_line_space
                and label == cur["label"] != "EMAIL"
                and not (label == "NAME" and tag == "GIVENNAME" and cur["tags"][-1] == "SURNAME")
                and not (label == "PHONE" and _digits(text[cur["start"]:end]) > MAX_PHONE_DIGITS)
            )
            if joinable:
                cur["end"] = end
                cur["tags"].append(tag)
                cur["probs"].append(prob)
                continue
            flush()
        cur = {"start": start, "end": end, "label": label, "tags": [tag], "probs": [prob]}
    flush()
    return spans


class PiiranhaDetector:
    def __init__(self):
        import torch
        from transformers import AutoModelForTokenClassification, AutoTokenizer

        t0 = time.perf_counter()
        self.torch = torch
        try:
            # Local cache only: no network calls at all (without this, transformers still
            # contacts the Hub and keeps retrying when the computer is offline).
            self.tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, cache_dir=CACHE_DIR, local_files_only=True)
            self.model = AutoModelForTokenClassification.from_pretrained(
                MODEL_ID, cache_dir=CACHE_DIR, local_files_only=True)
            self.source = "local cache"
        except OSError:
            # Model not cached yet (fresh setup): download once, needs internet.
            self.tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, cache_dir=CACHE_DIR)
            self.model = AutoModelForTokenClassification.from_pretrained(MODEL_ID, cache_dir=CACHE_DIR)
            self.source = "downloaded from Hugging Face"
        self.model.eval()
        self.id2tag = {int(i): t.removeprefix("I-") for i, t in self.model.config.id2label.items()}
        self.device = "cpu"
        self.load_seconds = time.perf_counter() - t0
        self.detect("Warm-up run: contact Jane Doe at jane@example.com or 555-010-0000.")

    def count_tokens(self, text: str) -> int:
        return len(self.tokenizer(text, add_special_tokens=True)["input_ids"])

    def check_length(self, text: str) -> int:
        n = self.count_tokens(text)
        if n > MAX_TOKENS:
            raise TextTooLongError(
                f"Text is too long for the AI model: {n} tokens (limit {MAX_TOKENS}, "
                f"including special tokens). Please shorten the text. Nothing was truncated."
            )
        return n

    def detect(self, text: str) -> list[Span]:
        torch = self.torch
        enc = self.tokenizer(text, return_offsets_mapping=True, return_tensors="pt")
        if enc["input_ids"].shape[1] > MAX_TOKENS:
            raise TextTooLongError("Text exceeds the model's token limit.")
        word_ids = enc.word_ids(0)
        offsets = enc.pop("offset_mapping")[0].tolist()
        with torch.inference_mode():
            probs = torch.softmax(self.model(**enc).logits[0], dim=-1)

        # Average token probabilities within each word, so a word gets a single tag
        # (avoids masking only half of an e-mail address).
        words: dict[int, dict] = {}
        for i, w in enumerate(word_ids):
            if w is None:
                continue
            s, e = offsets[i]
            entry = words.setdefault(w, {"start": s, "end": e, "probs": []})
            entry["start"], entry["end"] = min(entry["start"], s), max(entry["end"], e)
            entry["probs"].append(probs[i])
        word_preds = []
        for w in sorted(words):
            entry = words[w]
            avg = torch.stack(entry["probs"]).mean(dim=0)
            idx = int(avg.argmax())
            start, end = entry["start"], entry["end"]
            while start < end and text[start].isspace():  # sentencepiece offsets may include the leading space
                start += 1
            word_preds.append((start, end, self.id2tag[idx], float(avg[idx])))
        # Tags the model found but this MVP does not mask (USERNAME, CITY, ...), for display only.
        ignored = [(text[s:e], tag) for s, e, tag, _ in word_preds if tag != "O" and tag not in TAG_TO_LABEL]
        return decode_words(text, word_preds), ignored
