"""Root lookup: before a word is written, match each of its ancestors to the roots that the atlas has. Code only.

A root id is "Language|form". harness/roots.json maps "word|id" to another root id when they differ.
"""
import re
import unicodedata

from . import guard, store

STOP = set("a an the to of or and one who which that be is in on for with by from as at it its not something someone".split())


def load():
    return store.read(store.ROOTS) if store.ROOTS.exists() else {}


def key(stage):
    return f"{stage['lang']}|{guard.norm(stage['form'])}"


def fold(form):
    """Ignore accents, length marks, asterisks and punctuation: "*sāl-" and "sal" fold to the same text."""
    text = unicodedata.normalize("NFD", form.casefold())
    return "".join(c for c in text if not unicodedata.combining(c) and c.isalnum())


def variants(form):
    return {v for v in (guard.norm(x) for x in re.split(r"[,/]", form)) if v}


def _stems(meaning):
    if meaning == "not stated":
        return set()
    words = re.findall(r"[a-z]+", meaning.casefold())
    return {re.sub(r"(ing|ed|es|s|e)$", "", w) if len(w) > 4 else w for w in words if w not in STOP}


def agree(meaning, others):
    """True if a content word is shared, False if none is, None if one side states no meaning."""
    mine = _stems(meaning)
    theirs = set().union(*map(_stems, others))
    return bool(mine & theirs) if mine and theirs else None


def steps(entry):
    return [s for s in entry["stages"] if s["lang"] not in ("English", "Modern English")]


def known(words, book):
    """Every root in the atlas, with its forms, meanings and words."""
    out = {}
    for word, entry in words.items():
        for stage in steps(entry):
            root = out.setdefault(book.get(f"{word}|{key(stage)}", key(stage)),
                                  {"lang": stage["lang"], "forms": set(), "meanings": set(), "words": set()})
            root["forms"] |= variants(stage["form"])
            root["meanings"].add(stage["meaning"])
            root["words"].add(word)
    return out


def lookup(word, entry, index, book):
    """Return (assign, report, conflicts) for a new word.

    Exact form: reuse the root, unless both meanings are stated and differ.
    Near form: reuse the root only if both meanings are stated and agree.
    Everything else with a match is a conflict for a human.
    """
    assign, conflicts, report = {}, [], {"reused": [], "new": 0}
    for stage in steps(entry):
        own, place = key(stage), f"{word}|{key(stage)}"
        if place in book:
            if book[place] in index:
                report["reused"].append(book[place])
            else:
                report["new"] += 1
            continue
        same = {r: v for r, v in index.items() if v["lang"] == stage["lang"]}
        exact = [r for r, v in same.items() if v["forms"] & variants(stage["form"])]
        near = [] if exact else [r for r, v in same.items() if {fold(f) for f in v["forms"]} & {fold(f) for f in variants(stage["form"])} - {""}]
        fits = [r for r in exact if agree(stage["meaning"], same[r]["meanings"]) is not False] or \
               [r for r in near if agree(stage["meaning"], same[r]["meanings"])]
        if len(fits) == 1:
            report["reused"].append(fits[0])
            if fits[0] != own:
                assign[place] = fits[0]
        elif exact or near:
            root = (fits or exact or near)[0]
            conflicts.append({"id": own, "meaning": stage["meaning"], "quote": stage["quote"], "root": root,
                              "root_meanings": sorted(same[root]["meanings"]), "root_words": sorted(same[root]["words"]),
                              "match": "exact" if exact else "near"})
        else:
            report["new"] += 1
    return assign, report, conflicts


def decide(review, number, same):
    """Record a human decision. Return the new book entry."""
    conflict = review["conflicts"][number]
    if same:
        target = conflict["root"]
    else:  # a homonym needs its own id; a near form already has one
        target = f"{conflict['id']}#{review['word']}" if conflict["match"] == "exact" else conflict["id"]
    return {f"{review['word']}|{conflict['id']}": target}
