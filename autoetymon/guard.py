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
    tags={"type": "array", "maxItems": 8, "items": _obj(tag={"type": "string", "enum": TAGS}, quote=_text("quote"))},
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
        for i, item in enumerate(value):
            errors += schema_errors(item, schema["items"], f"{path}[{i}]")
    elif kind is str:
        if len(value) > schema.get("maxLength", 10**6):
            errors.append(f"{path}: {len(value)} characters, limit {schema['maxLength']}")
    return errors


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
        fail("schema", error)
    if out:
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
    if entry["first_use"] and not re.search(r"\d", entry["first_use"]["quote"]):
        fail("date", "first_use: the quote states no date")
    names = [t["tag"] for t in entry["tags"]]
    if len(names) != len(set(names)):
        fail("tag", "duplicate tag")
    if "meaning-shift" in names and not entry["shift"]:
        fail("tag", "meaning-shift needs the shift field")
    if entry["status"] == "attested" and not entry["stages"]:
        fail("status", "attested needs at least one stage")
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
