"""The loop: Scout, Etymologist, Guard, Skeptic, Examiner, Librarian, Coach."""
import datetime as dt
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import agents, examiner, guard, scout, store

ATTEMPTS, BATCH, WORKERS, ROUNDS = 3, 8, 4, 3


def ingest(words, sources):
    """Run the agent loop on one batch. Return (accepted, traces, usage list)."""
    pending, accepted, usage = list(words), {}, []
    traces = {w: {"attempts": [], "result": "held"} for w in words}
    feedback = {}
    for _ in range(ATTEMPTS):
        if not pending:
            break
        try:
            data, used = agents.etymologist([sources[w] for w in pending], feedback)
        except agents.AgentError as exc:
            for word in pending:
                traces[word]["attempts"].append({"stage": "etymologist", "problems": [{"code": "agent", "detail": str(exc)}]})
            continue
        usage.append({"agent": "etymologist", **used})
        entries = {e["word"]: e for e in data["entries"]}
        clean = []
        for word in pending:
            entry = entries.get(word)
            problems = guard.check(entry, sources[word]) if entry else [{"code": "word", "detail": "entry is missing"}]
            if problems:
                traces[word]["attempts"].append({"stage": "guard", "problems": problems})
                feedback[word] = {"entry": entry, "problems": problems}
                if entry:
                    examiner.record_case(entry, sources[word], problems)
            else:
                clean.append(word)
        if clean:
            try:
                verdicts, used = agents.skeptic([(w, sources[w], entries[w]) for w in clean])
                usage.append({"agent": "skeptic", **used})
            except agents.AgentError as exc:
                verdicts = {w: {"supported": False, "problem": f"skeptic failed: {exc}"} for w in clean}
            for word in clean:
                verdict = verdicts.get(word, {"supported": False, "problem": "no verdict"})
                if verdict["supported"]:
                    accepted[word] = entries[word]
                    traces[word]["attempts"].append({"stage": "accepted", "problems": []})
                    traces[word]["result"] = "accepted"
                    pending.remove(word)
                else:
                    problems = [{"code": "unsupported", "detail": verdict["problem"]}]
                    traces[word]["attempts"].append({"stage": "skeptic", "problems": problems})
                    feedback[word] = {"entry": entries[word], "problems": problems}
    return accepted, traces, usage


def promote(new, existing, run_id):
    """Librarian: stage, examine, then move. All or nothing."""
    clash = set(new) & set(existing)
    if clash:
        raise SystemExit(f"overwrite rejected: {sorted(clash)}")
    sources = store.read_all(store.SOURCES)
    stamp = {"run": run_id, "added": dt.date.today().isoformat()}
    staged = {w: {**e, **stamp, "rev": sources[w]["rev"], "source_url": sources[w]["url"]} for w, e in new.items()}
    problems = examiner.examine({**existing, **staged}, sources) + examiner.replay(store.read_all(store.CASES))
    if problems:
        return problems
    with tempfile.TemporaryDirectory(dir=store.ROOT / "data", prefix=".staging-") as folder:
        for word, entry in staged.items():
            store.write(Path(folder) / f"{word}.json", entry)
        for word in staged:
            (Path(folder) / f"{word}.json").replace(store.WORDS / f"{word}.json")
    return []


def scorecard(traces, usage):
    attempts = [a for t in traces.values() for a in t["attempts"]]
    first = sum(1 for t in traces.values() if t["attempts"] and t["attempts"][0]["stage"] == "accepted")
    done = sum(1 for t in traces.values() if t["result"] == "accepted")
    codes = Counter(p["code"] for a in attempts for p in a["problems"])
    return {"words": len(traces), "first_pass": first, "accepted": done, "held": len(traces) - done,
            "violations": dict(codes), "cost_usd": round(sum(u["cost_usd"] for u in usage), 4),
            "tokens_in": sum(u["tokens_in"] for u in usage), "tokens_out": sum(u["tokens_out"] for u in usage),
            "agent_seconds": round(sum(u["seconds"] for u in usage), 1), "agent_calls": len(usage)}


def execute(run_id, kind, target, budget):
    """Accept words, then promote them together. A weekly run needs exactly `target` words."""
    existing = store.read_all(store.WORDS)
    held_before = {w for r in store.read_all(store.RUNS).values() for w, t in r["traces"].items() if t["result"] == "held"}
    accepted, traces, usage, problems = {}, {}, [], []
    for _ in range(ROUNDS):
        need = target - len(accepted)
        if need <= 0 or sum(u["cost_usd"] for u in usage) > budget:
            break
        words = scout.pick(need, set(existing) | set(accepted), held_before | set(traces))
        sources = {w: scout.fetch(w) for w in words}
        batches = [words[i:i + BATCH] for i in range(0, len(words), BATCH)]
        with ThreadPoolExecutor(WORKERS) as pool:
            for got, trace, used in pool.map(lambda b: ingest(b, sources), batches):
                accepted.update(got)
                traces.update(trace)
                usage += used
        print(f"{len(accepted)}/{target} accepted, {sum(u['cost_usd'] for u in usage):.2f} USD", flush=True)
    if len(accepted) < target and (kind == "weekly" or not accepted):
        problems = [f"only {len(accepted)} of {target} words passed"]
    else:
        problems = promote(accepted, existing, run_id)
    record = {"id": run_id, "kind": kind, "date": dt.date.today().isoformat(), "model": agents.MODEL,
              "promoted": not problems, "problems": problems, "traces": traces, "usage": usage,
              "score": scorecard(traces, usage), "total_words": len(existing) + (0 if problems else len(accepted))}
    store.write(store.RUNS / f"{run_id}.json", record)
    if problems:
        print("\n".join(problems))
    return record


def propose_lesson(record):
    failures = [p for t in record["traces"].values() for a in t["attempts"] for p in a["problems"] if p["code"] != "agent"]
    if not failures:
        return None
    lesson, _ = agents.coach(failures[:80])
    proposal = {"run": record["id"], "status": "pending", **lesson, "failures_seen": len(failures)}
    store.write(store.PROPOSALS / f"{record['id']}.json", proposal)
    return proposal
