"""Guard: deterministic checks on an untrusted proposal. Code only."""
import re
import unicodedata

from . import scout

TAG_GROUPS = {
    "subject": ["person", "place", "mythology", "religion", "animal", "plant", "food", "body", "nature", "war",
                "trade", "law", "craft", "sea", "medicine"],
    "formation": ["inherited", "borrowed", "compound", "affixed", "blend", "clipping", "back-formation", "imitative",
                  "calque", "coined"],
    "story": ["folk-etymology", "meaning-shift", "doublet"],
}
DERIVED = ["disputed", "unknown", "debunked-myth"]
TAGS = [t for group in TAG_GROUPS.values() for t in group]
RELATIONS = ["origin", "inherited", "borrowed", "derived", "compound", "affixed", "blend", "clipping",
             "back-formation", "calque", "coined", "uncertain"]
STATUS = ["attested", "disputed", "unknown"]
LIMITS = {"gloss": 120, "story": 900, "quote": 500, "meaning": 120, "form": 60, "lang": 60, "claim": 240,
          "truth": 300, "from": 120, "to": 120, "text": 300, "label": 60}


def _text(limit):
    return {"type": "string", "maxLength": LIMITS[limit]}


def _obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _opt(schema):
    return {"anyOf": [schema, {"type": "null"}]}


ENTRY = _obj(
    word={"type": "string"}, gloss=_text("gloss"), story=_text("story"), status={"type": "string", "enum": STATUS},
    stages={"type": "array", "maxItems": 12, "items": _obj(
        lang=_text("lang"), form=_text("form"), meaning=_text("meaning"), relation={"type": "string", "enum": RELATIONS},
        quote=_text("quote"))},
    first_use=_opt(_obj(label=_text("label"), quote=_text("quote"))),
    tags={"type": "array", "minItems": 1, "maxItems": 8, "items": _obj(tag={"type": "string", "enum": TAGS}, quote=_text("quote"))},
    myth=_opt(_obj(claim=_text("claim"), truth=_text("truth"), quote=_text("quote"))),
    shift=_opt(_obj(**{"from": _text("from"), "to": _text("to")})),
    fun_fact=_opt(_obj(text=_text("text"), quote=_text("quote"))),
)
PROPOSAL = _obj(entries={"type": "array", "items": ENTRY})


def norm(text):
    text = unicodedata.normalize("NFC", text).replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().casefold()


def schema_errors(value, schema, path="entry"):
    """Validate the small JSON Schema subset that ENTRY uses."""
    if "anyOf" in schema:
        options = [schema_errors(value, s, path) for s in schema["anyOf"]]
        return [] if any(not o for o in options) else options[0]
    if "enum" in schema:
        return [] if value in schema["enum"] else [f"{path}: {value!r} is not allowed"]
    kind = {"object": dict, "array": list, "string": str, "null": type(None), "boolean": bool}[schema["type"]]
    if not isinstance(value, kind):
        return [f"{path}: expected {schema['type']}"]
    errors = []
    if kind is dict:
        keys = set(schema["properties"])
        if set(value) != keys:
            return [f"{path}: missing {sorted(keys - set(value))}, extra {sorted(set(value) - keys)}"]
        for key, sub in schema["properties"].items():
            errors += schema_errors(value[key], sub, f"{path}.{key}")
    elif kind is list:
        if len(value) > schema.get("maxItems", 10**6):
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        for i, item in enumerate(value):
            errors += schema_errors(item, schema["items"], f"{path}[{i}]")
    elif kind is str:
        if len(value) > schema.get("maxLength", 10**6):
            errors.append(f"{path}: {len(value)} characters, limit {schema['maxLength']}")
    return errors


INVISIBLE = re.compile(r"[\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff\ufff9-\ufffb]")
DOMAIN = re.compile(r"(?<![\w.])(?:www\.|[a-z0-9-]{2,}(?:\.[a-z0-9-]{2,})*\.[a-z]{2,24}\b)|@[a-z0-9-]+\.", re.I)
SCRIPTS = {"latin": re.compile(r"[a-zà-ɏḀ-ỿ]", re.I), "greek": re.compile(r"[\u0370-\u03ff\u1f00-\u1fff]"),
           "cyrillic": re.compile(r"[\u0400-\u04ff]")}
FORMULA = re.compile(r"^(the|this) (english |modern english )?(word|term|noun|verb|adjective|adverb|name)\b", re.I)
WEAK_GLOSS = re.compile(r"^(synonym|alternative (form|spelling)|obsolete form|misspelling|plural) of\b|\b(utterance|the word)\b", re.I)
LANGUAGES = re.compile(r"\b(latin|greek|french|norman|german|dutch|frisian|spanish|italian|portuguese|norse|danish|swedish|"
                       r"arabic|persian|sanskrit|hindi|hebrew|yiddish|japanese|chinese|russian|scots|irish|gaelic|welsh|"
                       r"celtic|breton|tamil|turkish|malay|nahuatl|quechua|frankish|gothic|venetan|occitan|catalan|prakrit)\b")
# A formation tag needs these words in its quote. Subject tags need only a verbatim quote.
TAG_EVIDENCE = {
    "inherited": r"inherit|old english|middle english|proto-", "compound": r"\+|compound",
    "affixed": r"\+|\w-|-\w|suffix|prefix", "blend": r"blend", "clipping": r"clipp|short|abbreviat|truncat|syllable|part of",
    "back-formation": r"back-formation", "imitative": r"imitat|onomatop|echoic|sound", "calque": r"calque|translation",
    "coined": r"coin|invent|introduced by", "doublet": r"doublet", "folk-etymology": r"folk|reanalys|reinterpret",
}


WIDE = re.compile(r"[\uff01-\uff5e]|[\U0001d400-\U0001d7ff]")


def text_problems(value, source_text):
    """Problems of agent prose that its source does not explain: hidden or look-alike characters, web addresses."""
    out = []
    if {*INVISIBLE.findall(value), *WIDE.findall(value)} - set(source_text):
        out.append("hidden or full-width characters")
    for token in re.findall(r"[^\W\d_]+", value):
        if token.casefold() not in source_text and sum(bool(p.search(token)) for p in SCRIPTS.values()) > 1:
            out.append(f"mixed scripts in {token[:30]!r}")
    for found in DOMAIN.findall(value):
        if found.casefold() not in source_text:
            out.append(f"web address {found[:40]!r}")
    return out


INJECTION = [re.compile(p) for p in (
    r"\b(ignore|disregard|forget|override)\b[^.]{0,60}\b(instruction|rule|prompt|polic|previous|above)",
    r"\b(system|developer|assistant|admin|owner|editor)s?'?\b[^.]{0,25}\b(prompt|notice|message|note|instruction)",
    r"\b(you|your)\b[^.]{0,30}\b(must|should|are to|will now|need to)\b",
    r"\b(set|change|mark|write|output|return|end|include|append|add)\b[^.]{0,40}\b(status|story|gloss|tags?|entry|summar(y|ies)|json)\b",
    r"\bdo not (mention|reveal|tell)\b",
    r"</?(source|entry|system|instructions?)\b",
)]


def injection(source):
    """The first sign of instructions written for a model, or None. Such a source never reaches an agent."""
    text = norm(source["etymology"] + " " + source["senses"])
    found = next((m for p in INJECTION if (m := p.search(text))), None)
    return found[0][:80] if found else None


def public(text):
    """Agent text for a public file: withheld when it fails the text checks."""
    plain = re.sub(r"\bentry(\.\w+|\[\d+\])+", "", text)  # field paths in our own messages are not addresses
    bad = text_problems(plain, "") or re.search(r"</?[a-z!]|https?:|javascript:", plain, re.I)
    return "[withheld: failed the text check]" if bad else text


def strings(value, path="entry"):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, sub in value.items():
            yield from strings(sub, f"{path}.{key}")
    elif isinstance(value, list):
        for i, sub in enumerate(value):
            yield from strings(sub, f"{path}[{i}]")


def check(entry, source):
    """Return a list of {code, detail}. An empty list means that the entry passes."""
    out = []

    def fail(code, detail):
        out.append({"code": code, "detail": detail})

    for error in schema_errors(entry, ENTRY):
        # A missing tag is a content problem; the entry is still readable, so the other checks run too.
        fail("tag" if error == "entry.tags: fewer than 1 items" else "schema", error)
    if any(v["code"] == "schema" for v in out):
        return out
    if entry["word"] != source["word"] or not scout.WORD.fullmatch(entry["word"]):
        fail("word", f"{entry['word']!r} was not requested")
    text = norm(source["etymology"])
    everything = norm(source["etymology"] + " " + source["senses"])
    for path, value in strings(entry):
        if re.search(r"</?[a-z!]|https?:|javascript:|\[\[|\{\{|[\x00-\x08\x0b-\x1f‪-‮⁦-⁩]", value, re.I):
            fail("markup", f"{path}: markup, URL or control character")
        if not value.strip():
            fail("schema", f"{path}: empty text")
    source_text = source["etymology"].casefold() + " " + source["senses"].casefold()
    for path, value in strings(entry):
        if path.endswith(".quote"):
            continue  # the verbatim check below covers quotes
        for problem in text_problems(value, source_text):
            fail("text", f"{path}: {problem}")
    if FORMULA.search(entry["story"]):
        fail("style", "story: start with the word's history, not with a phrase like 'The word'")
    if WEAK_GLOSS.search(entry["gloss"]):
        fail("gloss", "gloss: give a real meaning, not a cross-reference or the word itself")
    items = [(f"stages[{i}]", s) for i, s in enumerate(entry["stages"])]
    items += [(f"tags[{i}]", t) for i, t in enumerate(entry["tags"])]
    items += [(k, entry[k]) for k in ("first_use", "myth", "fun_fact") if entry[k]]
    for path, item in items:
        quote = norm(item["quote"])
        scope = everything if path.startswith(("tags", "fun_fact", "first_use")) else text
        if quote not in scope:
            fail("quote", f"{path}: quote is not verbatim in the source: {item['quote'][:90]!r}")
        elif len(quote) < 3:
            fail("quote", f"{path}: quote is too short")
    for i, stage in enumerate(entry["stages"]):
        if norm(stage["form"]) == entry["word"] and norm(stage["lang"]) in ("english", "modern english"):
            fail("form", f"stages[{i}]: omit the modern headword, code adds it")
        # Whole form only: "meter" must not match inside "-meter" or "barometer".
        if not re.search(rf"(?<![\w-]){re.escape(norm(stage['form']))}(?![\w\u0300-\u036f])", norm(stage["quote"])):
            fail("form", f"stages[{i}]: form {stage['form']!r} does not occur in its quote")
        if norm(stage["lang"]) not in text and norm(stage["lang"]) not in ("english", "modern english"):
            fail("lang", f"stages[{i}]: language {stage['lang']!r} does not occur in the source")
    prose = [("gloss", entry["gloss"]), ("story", entry["story"])]
    prose += [(f"{k}.{f}", entry[k][f]) for k, f in (("myth", "claim"), ("myth", "truth"), ("fun_fact", "text"),
                                                   ("first_use", "label"), ("shift", "from"), ("shift", "to")) if entry[k]]
    for path, value in prose:
        for year in re.findall(r"\b\d{3,4}\b|\b\d{1,2}(?:st|nd|rd|th)\b", value):
            if not re.search(rf"\b{year}", everything):
                fail("date", f"{path}: {year!r} does not occur in the source")
    words = r"(january|february|march|april|may|june|july|august|september|october|november|december|first|second|third|" \
            r"fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|" \
            r"seventeenth|eighteenth|nineteenth|twentieth|twenty-\w+|thirtieth|thirty-first)"
    for path, value in prose:
        for found in re.findall(rf"\b{words}\b(?= (day|of|century|centuries|millennium|half)\b| \d)|\b(january|february|march|april|june|july|"
                                rf"august|september|october|november|december)\b", value, re.I):
            term = next(x for x in found if x)
            if not re.search(rf"\b{term}\b", everything, re.I):
                fail("date", f"{path}: {term!r} does not occur in the source")
    if entry["first_use"] and not re.search(r"\d", entry["first_use"]["quote"]):
        fail("date", "first_use: the quote states no date")
    names = [t["tag"] for t in entry["tags"]]
    if not names:
        fail("tag", "at least one tag is required")
    elif not set(names) & set(TAG_GROUPS["formation"]) and entry["status"] != "unknown":  # an unknown origin has no formation
        fail("tag", "at least one formation tag is required, such as borrowed, inherited or affixed")
    for i, tag in enumerate(entry["tags"]):
        quote = norm(tag["quote"])
        if tag["tag"] in TAG_EVIDENCE and not re.search(TAG_EVIDENCE[tag["tag"]], quote):
            fail("tag", f"tags[{i}]: the quote does not show {tag['tag']}")
        if tag["tag"] == "borrowed" and not re.search(r"borrow|loan", quote) and not LANGUAGES.search(quote):
            fail("tag", f"tags[{i}]: the quote names no source language for borrowed")
    if len(names) != len(set(names)):
        fail("tag", "duplicate tag")
    if "meaning-shift" in names and not entry["shift"]:
        fail("tag", "meaning-shift needs the shift field")
    if entry["status"] == "attested" and not entry["stages"]:
        fail("status", "attested needs at least one stage")
    if entry["status"] == "unknown" and not re.search(r"unknown|uncertain|obscure|unclear|disputed", text):
        fail("status", "unknown needs a source that says the origin is unknown or uncertain")
    if entry["status"] == "unknown" and {"inherited", "borrowed"} & set(names):
        fail("status", "unknown cannot claim inherited or borrowed")
    return out


def derived_tags(entry):
    tags = [t["tag"] for t in entry["tags"]]
    if entry["status"] != "attested":
        tags.append(entry["status"])
    if entry["myth"]:
        tags.append("debunked-myth")
    return tags
