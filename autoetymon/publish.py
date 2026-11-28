"""Build site/data.json from accepted data, runs, and evals. Code only."""
from collections import Counter

from . import agents, examiner, guard, store


def build():
    words = store.read_all(store.WORDS)
    sources = store.read_all(store.SOURCES)
    runs = store.read_all(store.RUNS)
    related = examiner.relatives(words)
    out = []
    for word, entry in words.items():
        out.append({**entry, "tag_names": guard.derived_tags(entry), "rev_date": sources[word]["rev_date"],
                    "source_text": sources[word]["etymology"],
                    "relatives": [{"word": o, "via": v} for o, v in sorted(related[word].items())],
                    "trace": runs[entry["run"]]["traces"][word]["attempts"]})
    ancestors = [{"lang": lang, "form": form, "words": sorted(members)}
                 for (lang, form), members in examiner.graph(words).items() if len(members) > 1]
    data = {
        "words": out, "ancestors": sorted(ancestors, key=lambda a: (-len(a["words"]), a["lang"], a["form"])),
        "tag_groups": {**guard.TAG_GROUPS, "story": guard.TAG_GROUPS["story"] + guard.DERIVED},
        "runs": [{k: r[k] for k in ("id", "kind", "date", "model", "promoted", "problems", "score", "total_words")}
                 | {"held": [{"word": w, "attempts": t["attempts"]} for w, t in r["traces"].items() if t["result"] == "held"]}
                 for r in sorted(runs.values(), key=lambda r: (r["date"], r["kind"] != "bootstrap", r["id"]))],
        "cases": Counter(c["expect"] for c in store.read_all(store.CASES).values()),
        "calibration": store.read(store.CALIBRATION).get("result") if store.CALIBRATION.exists() else None,
        "lessons": [x[2:] for x in agents._lessons().splitlines()],
        "proposals": list(store.read_all(store.PROPOSALS).values()),
    }
    store.write(store.ROOT / "site/data.json", data)
    return data
