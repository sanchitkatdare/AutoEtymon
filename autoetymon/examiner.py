"""Examiner: graph integrity and regression replay. Code only."""
from . import guard, roots, store


def graph(words):
    """Map each root, as (lang, form), to the words that share it."""
    found = roots.known(words, roots.load())
    return {tuple(r.split("|", 1)): v["words"] for r, v in found.items()}


def relatives(words):
    out = {w: {} for w in words}
    for (lang, form), members in graph(words).items():
        for word in members:
            for other in members - {word}:
                out[word].setdefault(other, []).append(f"{lang} {form.split('#')[0]}")
    return out


def queued():
    return set(store.read(store.REDO)) if store.REDO.exists() else set()


def requeue(words, sources):
    """After a rule change: queue every word that breaks a rule. Return the queue."""
    core = lambda e: {k: v for k, v in e.items() if k in guard.ENTRY["properties"]}
    failing = sorted(w for w, e in words.items() if guard.check(core(e), sources[w]))
    store.write(store.REDO, failing)
    return failing


def examine(words, sources):
    problems = []
    for word, entry in words.items():
        source = sources.get(word)
        core = {k: v for k, v in entry.items() if k in guard.ENTRY["properties"]}
        if entry["word"] != word:
            problems.append(f"{word}: file name and word differ")
        if not source:
            problems.append(f"{word}: source is missing")
            continue
        if entry["rev"] != source["rev"]:
            problems.append(f"{word}: pinned revision differs")
        if word not in queued():  # a queued word breaks a newer rule and waits for its rewrite
            problems += [f"{word}: {v['code']} {v['detail']}" for v in guard.check(core, source)]
    for place, target in roots.load().items():
        word, _, own = place.partition("|")
        if word in words and own not in {roots.key(s) for s in roots.steps(words[word])}:
            problems.append(f"root book: {place} is not a stage of the word")
        if own.split("|")[0] != target.split("|")[0]:
            problems.append(f"root book: {place} links to another language")
    related = relatives(words)
    for word, others in related.items():
        problems += [f"{word}: relative {o} has no link back" for o in others if word not in related.get(o, {})]
    return problems


def replay(cases):
    """Every case must still produce its expected violation."""
    problems = []
    for name, case in cases.items():
        codes = {v["code"] for v in guard.check(case["entry"], case["source"])}
        if case["expect"] not in codes:
            problems.append(f"case {name}: expected {case['expect']}, got {sorted(codes)}")
    return problems


def record_case(entry, source, violations):
    """Ratchet: keep one case for each (word, code)."""
    for code in {v["code"] for v in violations}:
        path = store.CASES / f"{source['word']}-{code}.json"
        if not path.exists():
            store.write(path, {"entry": entry, "source": source, "expect": code})
