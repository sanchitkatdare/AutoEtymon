"""The loop: Scout, Etymologist, Guard, Skeptic, Examiner, Librarian, Coach."""
import datetime as dt
from collections import Counter

from . import agents, examiner, guard, models, roots, scout, store

ATTEMPTS, BATCH, ROUNDS = 3, 8, 3


def _public(problems):
    return [{**p, "detail": guard.public(p["detail"])} for p in problems]


def ingest(words, sources):
    """Like _ingest. If the free quota ends, unfinished words are deferred, not held."""
    accepted, traces, usage = {}, {w: {"attempts": [], "result": "held"} for w in words}, []
    try:
        _ingest(words, sources, accepted, traces, usage)
    except agents.QuotaError as exc:
        print(f"Quota: {agents.reason(exc)}", flush=True)
        for trace in traces.values():
            if trace["result"] != "accepted":
                trace["result"] = "deferred"
    return accepted, traces, usage


def _ingest(words, sources, accepted, traces, usage):
    """Run the agent loop on one batch. Fill accepted, traces and usage."""
    pending, feedback = list(words), {}
    for _ in range(ATTEMPTS):
        if not pending:
            break
        try:
            data, used = agents.etymologist([sources[w] for w in pending], feedback)
        except agents.AgentError as exc:
            for word in pending:
                traces[word]["attempts"].append({"stage": "etymologist", "problems": [{"code": "agent", "detail": agents.reason(exc)}]})
            continue
        usage.append(used)
        entries = {e["word"]: e for e in data["entries"] if isinstance(e, dict) and isinstance(e.get("word"), str)}
        clean = []
        for word in pending:
            entry = entries.get(word)
            problems = guard.check(entry, sources[word]) if entry else [{"code": "word", "detail": "entry is missing"}]
            if problems:
                traces[word]["attempts"].append({"stage": "guard", "problems": _public(problems)})
                feedback[word] = {"entry": entry, "problems": problems}
                if entry:
                    examiner.record_case(entry, sources[word], problems)
            else:
                clean.append(word)
        if clean:
            try:
                verdicts, used = agents.skeptic([(w, sources[w], entries[w]) for w in clean])
                usage.append(used)
            except agents.AgentError as exc:
                verdicts = {w: {"supported": False, "problem": f"skeptic failed: {agents.reason(exc)}"} for w in clean}
            for word in clean:
                verdict = verdicts.get(word, {"supported": False, "problem": "no verdict"})
                if verdict["supported"]:
                    accepted[word] = entries[word]
                    traces[word]["attempts"].append({"stage": "accepted", "problems": []})
                    traces[word]["result"] = "accepted"
                    pending.remove(word)
                else:
                    problems = [{"code": "unsupported", "detail": verdict["problem"]}]
                    traces[word]["attempts"].append({"stage": "skeptic", "problems": _public(problems)})
                    feedback[word] = {"entry": entries[word], "problems": problems}


def promote(new, existing, run_id, book=None):
    """Librarian: stage in memory, examine, then write. A failed check writes nothing."""
    clash = set(new) & set(existing)
    if clash:
        raise SystemExit(f"overwrite rejected: {sorted(clash)}")
    sources = store.entries(store.SOURCES)
    stamp = {"run": run_id, "added": dt.date.today().isoformat()}
    staged = {w: {**e, **stamp, "rev": sources[w]["rev"], "source_url": sources[w]["url"]} for w, e in new.items()}
    problems = examiner.examine({**existing, **staged}, sources) + examiner.replay(store.read_all(store.CASES))
    if problems:
        return problems
    if book:
        store.write(store.ROOTS, book)
    store.put(store.WORDS, staged)
    for word in staged:
        (store.REVIEWS / f"{word}.json").unlink(missing_ok=True)
    return []


def scorecard(traces, usage):
    attempts = [a for t in traces.values() for a in t["attempts"]]
    first = sum(1 for t in traces.values() if t["attempts"] and t["attempts"][0]["stage"] == "accepted")
    done = sum(1 for t in traces.values() if t["result"] == "accepted")
    codes = Counter(p["code"] for a in attempts for p in a["problems"])
    return {"words": len(traces), "first_pass": first, "accepted": done, "held": sum(t["result"] == "held" for t in traces.values()),
            "violations": dict(codes), "cost_usd": round(sum(u["cost_usd"] for u in usage), 4),
            "tokens_in": sum(u["tokens_in"] for u in usage), "tokens_out": sum(u["tokens_out"] for u in usage),
            "agent_seconds": round(sum(u["seconds"] for u in usage), 1), "agent_calls": len(usage)}


def match_roots(new, accepted, existing, book, traces, run_id):
    """Look up every root before a word is accepted. A word with a conflict waits for a human. Updates book."""
    passed, words = {}, {**existing, **accepted}
    for word, entry in new.items():
        assign, report, conflicts = roots.lookup(word, entry, roots.known(words, book), book)
        trace = traces[word]["trace"]
        if conflicts:
            trace["result"] = "review"
            store.write(store.REVIEWS / f"{word}.json",
                        {"word": word, "run": run_id, "entry": entry, "trace": trace, "conflicts": conflicts})
            continue
        trace.update(result="accepted", roots=report)
        book.update(assign)
        passed[word] = words[word] = entry
    return passed


def reviewed(existing):
    """Words whose root conflicts all have a human decision."""
    book, sources = roots.load(), store.entries(store.SOURCES)
    return {w: r for w, r in store.read_all(store.REVIEWS).items()
            if w not in existing and all(f"{w}|{c['id']}" in book for c in r["conflicts"])
            and not guard.check(r["entry"], sources[w])}


def carry_over(existing):
    """Accepted words of the latest run, if it stopped before it had enough. The Guard checks them again."""
    runs = [r for r in store.read_all(store.RUNS).values() if r["kind"] == "weekly"]
    last = max(runs, key=lambda r: r.get("started", ""), default={})
    sources = store.entries(store.SOURCES)
    return {w: c for w, c in last.get("carry", {}).items()
            if w not in existing and w in sources and not guard.check(c["entry"], sources[w])}


def execute(run_id, kind, target):
    """Accept words, then promote them together. A weekly run needs exactly `target` words."""
    agents.spans.clear()
    started = dt.datetime.now().isoformat(timespec="seconds")
    chosen = models.select()
    existing = store.entries(store.WORDS)
    held_before = {w for r in store.read_all(store.RUNS).values() for w, t in r["traces"].items() if t["result"] == "held"}
    carried = {**(carry_over(existing) if kind == "weekly" else {}), **reviewed(existing)}
    book, traces, usage, problems = roots.load(), {}, [], []
    accepted = match_roots({w: c["entry"] for w, c in list(carried.items())[:target]}, {}, existing, book, carried, run_id)
    for _ in range(ROUNDS):
        need = target - len(accepted)
        if need <= 0:
            break
        words = scout.pick(need, set(existing) | set(accepted), held_before | set(traces) | set(carried) | set(store.read_all(store.REVIEWS)), run_id)
        sources = {w: scout.fetch(w) for w in words}
        batches = [words[i:i + BATCH] for i in range(0, len(words), BATCH)]
        for batch in batches:
            got, trace, used = ingest(batch, sources)
            accepted.update(match_roots(got, accepted, existing, book, {w: {"trace": t} for w, t in trace.items()}, run_id))
            traces.update(trace)
            usage += used
            print(f"{len(accepted)}/{target} accepted", flush=True)
            if any(t["result"] == "deferred" for t in trace.values()):
                break
        if any(t["result"] == "deferred" for t in traces.values()):
            break
    if len(accepted) < target and (kind == "weekly" or not accepted):
        problems = [f"only {len(accepted)} of {target} words passed"]
    else:
        problems = promote(accepted, existing, run_id, book)
    score = scorecard(traces, usage)  # carried words were scored in their own run
    kept = {w: {"entry": e, "trace": traces.get(w) or carried[w]["trace"]} for w, e in accepted.items()}
    if problems and kind == "weekly":
        print(f"{len(kept)} accepted words are kept for the next run")
    traces = {**{w: k["trace"] for w, k in kept.items()}, **traces}
    record = {"id": run_id, "kind": kind, "date": dt.date.today().isoformat(), "model": " + ".join(chosen[r] for r in ("writer", "judge")), "models": chosen,
              "started": started, "spans": agents.spans[:], "prompt": models.fingerprint("writer"),
              "deferred": sorted(w for w, t in traces.items() if t["result"] == "deferred"),
              "promoted": not problems, "problems": problems, "traces": traces, "usage": usage,
              "score": score, "carry": kept if problems and kind == "weekly" else {}, "total_words": len(existing) + (0 if problems else len(accepted))}
    store.write(store.RUNS / f"{run_id}.json", record)
    if problems:
        print("\n".join(problems))
    return record


def propose_lesson(record):
    failures = [p for t in record["traces"].values() for a in t["attempts"] for p in a["problems"] if p["code"] != "agent"]
    if not failures:
        return None
    lesson, _ = agents.coach(failures[:80])
    proposal = {"run": record["id"], "status": "pending", **{k: guard.public(v) for k, v in lesson.items()},
                "failures_seen": len(failures)}
    store.write(store.PROPOSALS / f"{record['id']}.json", proposal)
    return proposal
