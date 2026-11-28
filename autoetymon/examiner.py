"""Examiner: graph integrity and regression replay. Code only."""
from . import guard, store


def graph(words):
    """Map each ancestor (lang, form) to the words that share it."""
    nodes = {}
    for word, entry in words.items():
        for stage in entry["stages"]:
            if stage["lang"] not in ("English", "Modern English"):
                nodes.setdefault((stage["lang"], guard.norm(stage["form"])), set()).add(word)
    return nodes


def relatives(words):
    out = {w: {} for w in words}
    for (lang, form), members in graph(words).items():
        for word in members:
            for other in members - {word}:
                out[word].setdefault(other, []).append(f"{lang} {form}")
    return out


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
        problems += [f"{word}: {v['code']} {v['detail']}" for v in guard.check(core, source)]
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
