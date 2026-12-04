"""Scout: build the candidate pool, fetch and pin sources. Code only."""
import json
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import guard, net, store

API = "https://en.wiktionary.org/w/api.php?"
DELAY = 1.5  # seconds between requests, to respect the rate limit
RANKS = [f"{a}-{a + 999}" for a in range(3001, 10000, 1000)]
BLOCK = re.compile(r"fuck|shit|bitch|whore|slut|nigg|fag|cunt|dick|cock|porn|rape|rapis|retard|tits|pussy|bastard|"
                   r"spic|chink|kike|damn|crap|piss|arse|asshole|sperm|penis|vagina|orgasm|erotic|horny|boob|hooker|"
                   r"hell|suicid|molest|screw|butt|sex|naked|nude|whor|ass$|asses")
WORD = re.compile(r"[a-z]{4,20}")


def api(**params):
    url = API + urllib.parse.urlencode({"format": "json", "formatversion": 2, "maxlag": 5, **params})
    request = urllib.request.Request(url, headers={"User-Agent": "AutoEtymon/0.1 (word-origin demo)"})
    for attempt in range(5):
        try:
            data = json.loads(net.get(request, 30))
            if "error" not in data:
                return data
            error = data["error"]["code"]
            wait = 5
        except urllib.error.HTTPError as exc:
            error, wait = str(exc), int(exc.headers.get("Retry-After") or 20)
        except (OSError, ValueError) as exc:
            error, wait = str(exc), 5
        time.sleep(min(wait, 120) + 5 * attempt)
    raise RuntimeError(f"Wiktionary request failed: {error}")


def dropped():
    return store.read(store.DROPPED) if store.DROPPED.exists() else {}


def build_pool():
    words = set()
    for ranks in RANKS:
        page = api(action="parse", prop="links", page=f"Wiktionary:Frequency lists/TV/2006/{ranks}", redirects=1)
        words |= {x["title"] for x in page["parse"]["links"]
                  if x["ns"] == 0 and WORD.fullmatch(x["title"]) and not BLOCK.search(x["title"])}
    store.write(store.POOL, sorted(words))
    return sorted(words)


def parse_english(extract):
    """Return (etymology, senses) for the first English etymology, or None."""
    match = re.search(r"^== English ==\n(.*?)(?=^== [^=]|\Z)", extract, re.S | re.M)
    if not match:
        return None
    parts = re.split(r"^={3,5} (.+?) ={3,5}$", match[1], flags=re.M)
    sections = list(zip(parts[1::2], parts[2::2]))
    found = next((i for i, (title, _) in enumerate(sections) if re.fullmatch(r"Etymology( 1)?", title)), None)
    if found is None:
        return None
    etymology = re.sub(r"\n{2,}", "\n", sections[found][1]).strip()
    kinds = r"(Noun|Verb|Adjective|Adverb|Interjection|Preposition|Conjunction|Pronoun|Determiner)"
    senses = []
    for title, body in sections[found + 1:]:
        if title.startswith("Etymology"):
            break
        if re.fullmatch(kinds, title):
            senses.append(f"{title}: " + re.sub(r"\n{2,}", "\n", body).strip()[:700])
    return etymology[:6000], "\n".join(senses)[:1800]


SPELLING = re.compile(r"(plural of|\w+[- ]?person|simple past|present participle|past participle|written form|eye dialect|"
                      r"pronunciation spelling|misspelling|alternative (form|spelling))", re.I)
NOT_A_SENSE = re.compile(r"^(\w+: |(synonyms?|antonyms?|near-synonyms?|holonyms?|hypernyms?|hyponyms?|see|coordinate terms?)\b)", re.I)
WEAK_SENSE = re.compile(r"^\(?[^)]*\b(obsolete|archaic|dialectal|rare|nonstandard|eye dialect)\b|^(synonym of|alternative (form|"
                        r"spelling) of|obsolete form of|misspelling of|an utterance|plural of|ellipsis of)", re.I)


def qualifies(etymology, senses):
    """A word for readers: a real etymology and at least one current sense of its own."""
    lines = [x.strip() for x in senses.splitlines() if x.strip() and not NOT_A_SENSE.match(x.strip())]
    living = [x for x in lines if not WEAK_SENSE.match(x)]
    return len(etymology) >= 60 and bool(living) and not SPELLING.match(etymology)


def fetch(word):
    """Return the pinned source. Fetch it once only. None if the word does not qualify."""
    pinned = store.entries(store.SOURCES).get(word)
    if pinned:
        return pinned
    page = api(action="query", prop="extracts|revisions", explaintext=1, rvprop="ids|timestamp",
               titles=word)["query"]["pages"][0]
    time.sleep(DELAY)
    parsed = parse_english(page.get("extract", ""))
    if not parsed or not qualifies(*parsed):
        return None
    sign = guard.injection({"etymology": parsed[0], "senses": parsed[1]})
    if sign:  # possible prompt injection: keep it away from the agents, and record why
        store.write(store.QUARANTINE, {**(store.read(store.QUARANTINE) if store.QUARANTINE.exists() else {}),
                                       word: {"rev": page["revisions"][0]["revid"], "sign": sign}})
        return None
    revision = page["revisions"][0]
    source = {"word": word, "rev": revision["revid"], "rev_date": revision["timestamp"][:10],
              "url": f"https://en.wiktionary.org/w/index.php?title={word}&oldid={revision['revid']}",
              "etymology": parsed[0], "senses": parsed[1]}
    store.put(store.SOURCES, {word: source})
    return source


def related_form(word, taken):
    """Reject simple inflections of words that the atlas already has."""
    endings = ("s", "es", "d", "ed", "ing", "r", "er", "ly")
    stems = {word[:-len(e)] for e in endings if word.endswith(e) and len(word) - len(e) >= 3}
    return any(s in taken or s + "e" in taken for s in stems)


def fetch_for_scan(word):
    """Like fetch, but a word that is only scanned is not pinned."""
    pinned = store.entries(store.SOURCES).get(word)
    if pinned:
        return pinned
    page = api(action="query", prop="extracts|revisions", explaintext=1, rvprop="ids|timestamp", titles=word)["query"]["pages"][0]
    time.sleep(DELAY)
    parsed = parse_english(page.get("extract", ""))
    if not parsed or not qualifies(*parsed) or guard.injection({"etymology": parsed[0], "senses": parsed[1]}):
        return None
    return {"word": word, "etymology": parsed[0]}


def related(count, taken, skip, seed, known, roots_to_try=25):
    """Words whose English etymology names a root that the atlas already has, so readers find families.

    Start from the roots: search Wiktionary for the phrase "Language form", keep pool words, and verify each one.
    Return [(word, via)]."""
    pool = set(store.read(store.POOL)) - set(taken) - set(skip) - rejected_words() - set(dropped())
    roots = sorted(known)
    random.Random(f"{seed}-related").shuffle(roots)
    found = []
    for lang, form in roots[:roots_to_try]:
        if len(found) == count:
            break
        phrase = f"{lang} {form.split('#')[0]}"
        hits = api(action="query", list="search", srsearch=f'"{phrase}"', srnamespace=0, srlimit=50)["query"]["search"]
        time.sleep(DELAY)
        for word in sorted({x["title"] for x in hits} & pool - {w for w, _ in found}):
            if related_form(word, set(taken) | {w for w, _ in found}):
                continue
            source = fetch_for_scan(word)
            if source and guard.norm(phrase) in guard.norm(source["etymology"]) and fetch(word):  # fetch pins it
                found.append((word, phrase))
                break
    return found


def rejected_words():
    return set(store.read(store.REJECTED)) if store.REJECTED.exists() else set()


def pick(count, taken, skip, seed):
    """Draw random qualifying words. The run id is the seed, so a draw is random but repeatable."""
    pool = store.read(store.POOL) if store.POOL.exists() else build_pool()
    random.Random(seed).shuffle(pool)
    rejected = rejected_words() | set(dropped())
    chosen = []
    for word in pool:
        if len(chosen) == count:
            break
        if word in taken or word in skip or word in rejected or related_form(word, set(taken) | set(chosen)):
            continue
        if fetch(word):
            chosen.append(word)
        else:
            rejected.add(word)
            store.write(store.REJECTED, sorted(rejected))
    return chosen
