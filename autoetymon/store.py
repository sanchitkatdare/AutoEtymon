"""Paths and atomic JSON files."""
import json
import os
import re
from pathlib import Path

WORD_NAME = re.compile(r"[a-z]{4,20}")
ROOT = Path(__file__).resolve().parent.parent
SOURCES, WORDS, RUNS = ROOT / "data/sources", ROOT / "data/words", ROOT / "data/runs"
POOL, REJECTED = ROOT / "data/pool.json", ROOT / "data/rejected.json"
CASES, CALIBRATION = ROOT / "evals/cases", ROOT / "evals/calibration.json"
DROPPED = ROOT / "data/dropped.json"
REDO, QUARANTINE = ROOT / "data/redo.json", ROOT / "data/quarantine.json"
ROOTS, REVIEWS = ROOT / "harness/roots.json", ROOT / "harness/reviews"
MODELS = ROOT / "harness/models.json"
LESSONS, PROPOSALS = ROOT / "harness/lessons.md", ROOT / "harness/proposals"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_all(folder):
    return {p.stem: read(p) for p in sorted(Path(folder).glob("*.json"))}


# Shards: one file for each starting letter. A shard with more than MAX words splits into two letter ranges
# ("s" becomes "sa-sh" and "si-sz", then "sha-shm"...). Other shards keep their names, so diffs stay small.
MAX = 100


def _range(name):
    low, _, high = name.partition("-")
    return low, high or low


def covers(name, word):
    low, high = _range(name)
    return low <= word[:len(low)] <= high


def split(name, words):
    """Split one shard name into two names at the letter that balances them best."""
    low, high = _range(name)
    if low == high:
        low, high = low + "a", high + "z"
    letters = [low[:-1] + chr(c) for c in range(ord(low[-1]), ord(high[-1]) + 1)]
    if len(letters) == 1:
        return split(low, words)
    cut = min(range(1, len(letters)), key=lambda i: abs(2 * sum(w[:len(low)] < letters[i] for w in words) - len(words)))
    return [a if a == b else f"{a}-{b}" for a, b in ((low, letters[cut - 1]), (letters[cut], high))]


def shards(folder):
    return {p.stem: read(p) for p in sorted(Path(folder).glob("*.json"))}


def entries(folder):
    """Every item of a sharded folder. A word in two shards or in the wrong shard is an error."""
    out = {}
    for name, items in shards(folder).items():
        for word, item in items.items():
            if word in out or not covers(name, word):
                raise ValueError(f"{word} is misplaced in shard {name}")
            out[word] = item
    return out


def put(folder, items):
    """Add or replace items, and split the shards that grow too large."""
    current, changed, removed = shards(folder), set(), set()
    for word, item in items.items():
        name = next((n for n in current if covers(n, word)), None)
        if name is None:  # an earlier split can leave a range without words, so use the shortest free prefix
            name = next(word[:n] for n in range(1, len(word) + 1)
                        if not any(_range(c)[0][:n] <= word[:n] <= _range(c)[1][:n] for c in current))
            current[name] = {}
        current[name][word] = item
        changed.add(name)
    while large := next((n for n in current if len(current[n]) > MAX), None):
        items_in = current.pop(large)
        removed.add(large)
        for name in split(large, list(items_in)):
            part = {w: i for w, i in items_in.items() if covers(name, w)}
            if part:
                current[name] = part
                changed.add(name)
                removed.discard(name)
    for name in changed & set(current):
        write(Path(folder) / f"{name}.json", current[name])
    for name in removed - set(current):
        (Path(folder) / f"{name}.json").unlink(missing_ok=True)
