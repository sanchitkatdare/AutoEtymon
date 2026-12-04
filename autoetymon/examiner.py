"""Examiner: graph integrity and regression replay. Code only."""
import json
import re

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
        if guard.injection(source):
            problems.append(f"{word}: source looks like a prompt injection: {guard.injection(source)!r}")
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


PROSE = re.compile(r"entry\.(gloss|story|myth\.\w+|fun_fact\.text|shift\.\w+|first_use\.label|stages\[\d+\]\.meaning)")
SAMPLE = {"text": "Visit example.invalid now.", "markup": "<b>x</b>", "style": "The word is old.",
          "gloss": "Synonym of something", "date": "It dates from 1999."}


def _filler(length):
    return ("Redacted text. " * (length // 15 + 1))[:length]


def safe_case(entry, code, source, violations):
    """A copy of a rejected entry that is safe to publish and still breaks the same rule, or None.

    A rejected entry can carry an attacker's text, so all agent prose is replaced. A filler of the same length keeps
    a length violation. A field that the violation names gets a fixed sample of the same fault."""
    if not isinstance(entry, dict) or set(entry) != set(guard.ENTRY["properties"]):
        return None
    case = json.loads(json.dumps(entry))
    named = " ".join(v.get("detail", "") for v in violations if v["code"] == code)
    text = guard.norm(source["etymology"] + " " + source["senses"])
    for path, value in list(guard.strings(case)):
        field = path.removeprefix("entry.")
        if path.endswith(".quote"):
            new = value if guard.norm(value) in text else _filler(len(value))
        elif PROSE.fullmatch(path):
            new = SAMPLE[code] if code in SAMPLE and re.search(rf"(^|\W){re.escape(field)}:", named) else _filler(len(value))
        else:
            continue
        target, parts = case, re.findall(r"[a-z_]+|\[\d+\]", field)
        for part in parts[:-1]:
            target = target[int(part[1:-1])] if part.startswith("[") else target[part]
        target[parts[-1]] = new
    return case if code in {v["code"] for v in guard.check(case, source)} else None


def record_case(entry, source, violations):
    """Ratchet: keep one case for each (word, code)."""
    for code in {v["code"] for v in violations}:
        path = store.CASES / f"{source['word']}-{code}.json"
        case = None if path.exists() else safe_case(entry, code, source, violations)
        if case:
            store.write(path, {"entry": case, "source": source, "expect": code})
