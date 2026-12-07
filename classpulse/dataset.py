"""Fictional reflection dataset v1 and its frozen development / final-evaluation split.

The split file records the hash of the dataset file it was made for; if the dataset changes
afterwards, loading stops instead of silently mixing a new text with an old split.
"""
import hashlib
import json
import random
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "classpulse"
DATASET_FILE = DATA_DIR / "reflections_v1.json"
SPLIT_FILE = DATA_DIR / "split_v1.json"
SPLITS = ("dev", "eval")
LOAD_ORDER_SEED = 20261021
SET_TITLES = {"demo": "Demo class (pilot + form entries)", "dev": "Development set", "eval": "Final evaluation set"}


def load_split_items(split: str, dataset_file: Path = DATASET_FILE, split_file: Path = SPLIT_FILE) -> list[dict]:
    if split not in SPLITS:
        raise ValueError(f"Unknown split '{split}'.")
    raw = Path(dataset_file).read_text(encoding="utf-8")
    meta = json.loads(Path(split_file).read_text(encoding="utf-8"))
    if hashlib.sha256(raw.encode("utf-8")).hexdigest() != meta["dataset_sha256"]:
        raise ValueError("The dataset file changed after the split was made. Make a new dataset version and split.")
    return [it for it in json.loads(raw)["items"] if meta["assignments"][it["item_id"]] == split]


def load_order(items: list[dict], split: str) -> list[dict]:
    """The order in which a set is added (and so numbered R### and batched). The dataset file is written in
    scenario blocks, so file order would put similar items next to each other in a prompt; a fixed-seed
    shuffle removes that hint while staying reproducible."""
    order = sorted(items, key=lambda i: i["item_id"])
    random.Random(f"{LOAD_ORDER_SEED}-{split}").shuffle(order)
    return order


def reflection_set(record: dict) -> str:
    """Which set a stored reflection belongs to. Pilot and form entries (no split field) form the demo class;
    the development and evaluation sets are kept apart from it and from each other."""
    return record.get("split", "demo")
