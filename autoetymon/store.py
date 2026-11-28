"""Paths and atomic JSON files."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES, WORDS, RUNS = ROOT / "data/sources", ROOT / "data/words", ROOT / "data/runs"
POOL, REJECTED = ROOT / "data/pool.json", ROOT / "data/rejected.json"
CASES, CALIBRATION = ROOT / "evals/cases", ROOT / "evals/calibration.json"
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
