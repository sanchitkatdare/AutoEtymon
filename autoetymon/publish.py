"""Build site/data.json from accepted data, runs, and evals. Code only."""
from collections import Counter

from . import agents, examiner, guard, models, scout, store


def judge_result(registry):
    model = registry["active"].get("judge")
    result = registry["auditions"]["judge"].get(model)
    return {**result, "model": model} if result else None


def telemetry(runs):
    """Calls, failures, latency and tokens for each agent and model. Old runs have usage only."""
    groups = {}
    for record in runs.values():
        for call in record.get("spans") or [{**u, "model": u.get("model", record["model"]), "ok": True} for u in record["usage"]]:
            groups.setdefault((call["agent"], call["model"]), []).append(call)
    out = []
    for (agent, model), calls in sorted(groups.items()):
        times = sorted(c["seconds"] for c in calls)
        out.append({"agent": agent, "model": model, "calls": len(calls), "failed": sum(not c["ok"] for c in calls),
                    "retries": sum(c.get("retries", 0) for c in calls), "p50": times[len(times) // 2],
                    "p95": times[min(len(times) - 1, int(len(times) * 0.95))],
                    "tokens_in": sum(c["tokens_in"] for c in calls), "tokens_out": sum(c["tokens_out"] for c in calls)})
    return out


def build():
    words = store.entries(store.WORDS)
    sources = store.entries(store.SOURCES)
    runs = store.read_all(store.RUNS)
    related = examiner.relatives(words)
    out = []
    for word, entry in words.items():
        out.append({**entry, "tag_names": guard.derived_tags(entry), "rev_date": sources[word]["rev_date"],
                    "source_text": sources[word]["etymology"],
                    "relatives": [{"word": o, "via": v} for o, v in sorted(related[word].items())],
                    "trace": runs[entry["run"]]["traces"][word]["attempts"],
                    "roots": runs[entry["run"]]["traces"][word].get("roots"),
                    "chosen": runs[entry["run"]]["traces"][word].get("chosen")})
    ancestors = [{"lang": lang, "form": form.split("#")[0], "words": sorted(members)}
                 for (lang, form), members in examiner.graph(words).items() if len(members) > 1]
    data = {
        "words": out, "ancestors": sorted(ancestors, key=lambda a: (-len(a["words"]), a["lang"], a["form"])),
        "tag_groups": {**guard.TAG_GROUPS, "story": guard.TAG_GROUPS["story"] + guard.DERIVED},
        "runs": [{k: r[k] for k in ("id", "kind", "date", "model", "promoted", "problems", "score", "total_words")}
                 | {"started": r.get("started"), "spans": r.get("spans", [])}
                 | {"held": [{"word": w, "attempts": t["attempts"]} for w, t in r["traces"].items() if t["result"] == "held"]}
                 for r in sorted(runs.values(), key=lambda r: (r["date"], r["kind"] != "bootstrap", r["id"]))],
        "cases": Counter(c["expect"] for c in store.read_all(store.CASES).values()),
        "registry": models.load(), "telemetry": telemetry(runs),
        "calibration": judge_result(models.load()),
        "reviews": [{"word": w, "run": r["run"], "conflicts": r["conflicts"]} for w, r in store.read_all(store.REVIEWS).items()],
        "dropped": scout.dropped(), "quarantined": len(store.read(store.QUARANTINE)) if store.QUARANTINE.exists() else 0, "redo": sorted(store.read(store.REDO)) if store.REDO.exists() else [],
        "lessons": [x[2:] for x in agents._lessons().splitlines()],
        "proposals": list(store.read_all(store.PROPOSALS).values()),
    }
    store.write(store.ROOT / "site/public/data.json", data)
    return data
