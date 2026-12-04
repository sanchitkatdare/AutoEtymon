import type { Audition, Data, Entry, Role } from "./types.js";

type Kid = Node | string | false | null | undefined | Kid[];
type Handler = (event: Event) => void;
type Props = Record<string, string | number | boolean | null | undefined | Handler>;
type Page = [title: string, ...body: Kid[]];

const main = document.getElementById("main") as HTMLElement;
let D: Data;
let byWord = new Map<string, Entry>();
const groupOf: Record<string, string> = {};

// All data reaches the page as text nodes. Nothing here parses HTML.
const flat = (kids: Kid[]): (Node | string)[] => kids.flatMap(k => Array.isArray(k) ? flat(k) : k == null || k === false ? [] : [k]);
function fill<T extends Element>(el: T, props: Props, kids: Kid[]): T {
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (typeof v === "function") el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  el.append(...flat(kids));
  return el;
}
const h = <K extends keyof HTMLElementTagNameMap>(tag: K, props: Props = {}, ...kids: Kid[]): HTMLElementTagNameMap[K] =>
  fill(document.createElement(tag), props, kids);
const s = (tag: string, props: Props, ...kids: Kid[]): SVGElement => fill(document.createElementNS("http://www.w3.org/2000/svg", tag), props, kids);
const valueOf = (event: Event): string => (event.target as HTMLInputElement | HTMLSelectElement).value;
const plural = (n: number, one: string, many = one + "s"): string => `${n} ${n === 1 ? one : many}`;
const wordHref = (w: string): string => `#/w/${encodeURIComponent(w)}`;
const wordLink = (w: string) => h("a", { href: wordHref(w) }, w);
const safeUrl = (u: string): string => /^https:\/\/en\.wiktionary\.org\//.test(u) ? u : "#/";
const tagList = (e: Entry) => h("ul", { class: "tags", "aria-label": "Type tags", role: "list" },
  e.tag_names.map(t => h("li", { class: `tag ${groupOf[t]}` }, t.replaceAll("-", " "))));
const ERAS: Record<string, string> = {
  "Proto-Indo-European": "about 4500-2500 BCE", "Proto-Germanic": "about 500 BCE-200 CE", "Proto-West Germanic": "about 1-600 CE",
  "Ancient Greek": "about 800 BCE-600 CE", "Latin": "about 75 BCE onward", "Late Latin": "about 200-700", "Vulgar Latin": "about 1-700",
  "Medieval Latin": "about 700-1500", "New Latin": "about 1500 onward", "Old English": "about 450-1150", "Middle English": "about 1150-1500",
  "Old French": "about 700-1400", "Middle French": "about 1400-1600", "Anglo-Norman": "about 1066-1450", "Old Norse": "about 700-1350",
  "Old High German": "about 750-1050", "Middle High German": "about 1050-1350", "Middle Dutch": "about 1150-1500",
  "Middle Low German": "about 1200-1600", "Old Italian": "about 1200-1500", "Old Persian": "about 525-330 BCE",
};
const isModern = (l: string): boolean => /^(modern )?english$/i.test(l);
const langs = (e: Entry): string[] => [...new Set(e.stages.map(x => x.lang).filter(l => !isModern(l)))];
const today = (): number => Math.floor((Date.now() - new Date().getTimezoneOffset() * 6e4) / 864e5);

/* Atlas */
type Sort = "az" | "new" | "deep";
const PAGE = 48;
const state = { q: "", tags: new Set<string>(), status: "", sort: "az" as Sort, shown: PAGE };
let atlasScroll = 0;
// Search ignores accents, so "cultura" finds "cultūra".
const fold = (text: string): string => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const fmtDate = (iso: string): string => new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
function readQuery(query: string): void {
  const p = new URLSearchParams(query);
  const sort = p.get("sort");
  Object.assign(state, { q: p.get("q") ?? "", status: p.get("status") ?? "", sort: sort === "new" || sort === "deep" ? sort : "az",
    tags: new Set((p.get("tags") ?? "").split(",").filter(t => Object.hasOwn(groupOf, t))) });
}
function writeQuery(): void {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.tags.size) p.set("tags", [...state.tags].join(","));
  if (state.status) p.set("status", state.status);
  if (state.sort !== "az") p.set("sort", state.sort);
  const hash = `#/${p.size ? `?${p}` : ""}`;
  if (location.hash !== hash) history.replaceState(null, "", hash);  // no hashchange, so no new render
}
function atlas(): Page {
  const pick = D.words[today() * 37 % D.words.length]!;
  const last = D.runs.filter(r => r.promoted && r.kind === "weekly").at(-1);
  const fresh = last ? D.words.filter(e => e.run === last.id) : [];
  const counts: Record<string, number> = {};
  D.words.forEach(e => e.tag_names.forEach(t => counts[t] = (counts[t] ?? 0) + 1));
  const status = h("p", { role: "status", class: "soft" });
  const list = h("ul", { class: "cards", role: "list" });
  const more = h("button", { type: "button", class: "more", onclick() { state.shown += PAGE; apply(false); } });
  const clear = h("button", { type: "button", onclick() { Object.assign(state, { q: "", status: "", tags: new Set(), shown: PAGE }); writeQuery(); render(true); } }, "Clear filters");
  const picked = h("span", { class: "soft" });
  const apply = (reset = true) => {
    if (reset) state.shown = PAGE;
    writeQuery();
    const q = fold(state.q.trim());
    const found = D.words.filter(e => (!state.status || e.status === state.status) &&
      [...state.tags].every(t => e.tag_names.includes(t)) &&
      (!q || [e.word, e.gloss, e.story, ...e.stages.flatMap(x => [x.lang, x.form, x.meaning])].some(t => fold(t).includes(q))));
    const sorts: Record<Sort, (a: Entry, b: Entry) => number> = { az: (a, b) => a.word.localeCompare(b.word), new: (a, b) => b.added.localeCompare(a.added) || b.run.localeCompare(a.run) || a.word.localeCompare(b.word),
      deep: (a, b) => b.stages.length - a.stages.length || a.word.localeCompare(b.word) };
    found.sort(sorts[state.sort]);
    status.textContent = found.length ? `${found.length} of ${plural(D.words.length, "word")}` : "No word matches. Remove a filter or change the search.";
    picked.textContent = state.tags.size ? ` (${state.tags.size} selected)` : "";
    clear.hidden = !(q || state.status || state.tags.size);
    list.hidden = !found.length;
    list.replaceChildren(...found.slice(0, state.shown).map(e => h("li", {}, wordLink(e.word), h("p", {}, e.gloss),
      h("p", { class: "route" }, langs(e).slice(0, 3).join(" → ") || (e.status === "unknown" ? "Origin unknown" : "Formed in English")), tagList(e))));
    more.hidden = found.length <= state.shown;
    more.textContent = `Show ${Math.min(PAGE, found.length - state.shown)} more`;
  };
  const input = h("input", { id: "q", type: "search", autocomplete: "off", oninput(ev) { state.q = valueOf(ev); apply(); } });
  input.value = state.q;
  const select = (id: string, label: string, key: "status" | "sort", options: [string, string][]) => {
    const el = h("select", { id, onchange(ev) { if (key === "sort") state.sort = valueOf(ev) as Sort; else state.status = valueOf(ev); apply(); } }, options.map(([v, t]) => h("option", { value: v }, t)));
    el.value = state[key];
    return h("label", { for: id }, label, el);
  };
  const filters = h("details", { class: "filters", open: state.tags.size > 0 || matchMedia("(min-width: 761px)").matches },
    h("summary", {}, "Filter by tag", picked),
    Object.entries(D.tag_groups).map(([name, tags]) => {
      const present = tags.filter(t => counts[t]);
      return present.length > 0 && h("div", { role: "group", "aria-label": `${name} tags` }, h("span", { class: "group" }, name.charAt(0).toUpperCase() + name.slice(1)),
        present.map(t => h("button", { type: "button", class: "chip", "aria-pressed": String(state.tags.has(t)), onclick(ev) {
          state.tags.has(t) ? state.tags.delete(t) : state.tags.add(t);
          (ev.currentTarget as Element).setAttribute("aria-pressed", String(state.tags.has(t))); apply();
        } }, `${t.replaceAll("-", " ")} ${counts[t]}`)));
    }));
  apply(false);
  return ["Atlas", h("p", { class: "intro" }, `Where ${plural(D.words.length, "everyday English word")} come from. Every step of each history quotes its source, and seven new words arrive each week.`),
    h("h1", { class: "soft small", tabindex: -1 }, "Word of the day"),
    h("div", { class: "lead" }, h("div", {}, h("a", { class: "big", href: wordHref(pick.word) }, pick.word), h("p", { class: "soft" }, pick.gloss)),
      h("div", {}, h("p", {}, pick.story), tagList(pick))),
    fresh.length > 0 && last && [h("h2", {}, `New on ${fmtDate(last.date)}`), h("ul", { class: "inline" }, fresh.map(e => h("li", {}, wordLink(e.word))))],
    h("h2", {}, "All words"),
    h("div", { class: "controls" }, h("label", { for: "q", class: "q" }, "Search words, meanings, languages", input),
      select("status", "Evidence", "status", [["", "Any"], ["attested", "Attested"], ["disputed", "Disputed"], ["unknown", "Unknown"]]),
      select("sort", "Order", "sort", [["az", "A to Z"], ["new", "Newest"], ["deep", "Longest history"]])),
    filters, h("div", { class: "replay-controls" }, status, clear), list, more];
}

/* Word */
const RELATION: Record<string, string> = { origin: "Earliest form given", inherited: "Inherited from the form above", borrowed: "Borrowed from the form above", derived: "Derived from the form above",
  compound: "Combined with another form", affixed: "Formed with an affix", blend: "Blend", clipping: "Shortened", "back-formation": "Back-formation", calque: "Loan translation", coined: "Coined", uncertain: "The link is uncertain" };
const evidence = (quote: string) => h("details", {}, h("summary", {}, "Source text"), h("blockquote", {}, quote));
function highlighted(e: Entry): Kid[] {
  const text = e.source_text, hits: [number, number][] = [];
  for (const q of e.stages.map(x => x.quote)) { const i = text.indexOf(q); if (i >= 0) hits.push([i, i + q.length]); }
  hits.sort((a, b) => a[0] - b[0]);
  const out: Kid[] = []; let at = 0;
  for (const [a, b] of hits) { if (b <= at) continue; const from = Math.max(a, at); out.push(text.slice(at, from), h("mark", {}, text.slice(from, b))); at = b; }
  return [...out, text.slice(at)];
}
const rootText = (r: NonNullable<Entry["roots"]>): string => `${plural(r.new, "new root")}, ${r.reused.length} reused${r.reused.length ? `: ${r.reused.map(x => x.replace("|", " ").split("#")[0]).join(", ")}` : ""}`;
function word(name: string): Page {
  const e = byWord.get(name);
  if (!e) return missing(`The atlas does not have "${name}".`);
  const steps = e.stages.map(x => h("li", { class: `${x.relation === "uncertain" ? "unsure" : ""} ${x.meaning === "not stated" ? "compact" : ""}` },
    h("div", { class: "era" }, x.lang, ERAS[x.lang] && ` · language era: ${ERAS[x.lang]}`), h("div", { class: "form" }, x.form),
    x.meaning !== "not stated" && h("div", {}, x.meaning), h("div", { class: "small soft" }, RELATION[x.relation]), evidence(x.quote)));
  if (e.stages.length) steps.push(h("li", { class: "now" }, h("div", { class: "era" }, "English · today"), h("div", { class: "form" }, e.word), h("div", {}, e.gloss)));
  const i = D.words.indexOf(e), prev = D.words[i - 1], next = D.words[i + 1];
  const tries = e.trace.length;
  return [e.word, h("article", { class: "word" },
    h("h1", { tabindex: -1 }, e.word), h("p", { class: "gloss" }, e.gloss), tagList(e), h("p", { class: "story" }, e.story),
    h("div", { class: "cols" },
      h("div", {}, h("h2", {}, "Timeline"), steps.length ? h("ol", { class: "timeline", role: "list" }, steps)
        : h("p", {}, e.status === "unknown" ? "The source gives no known ancestor, so this word has no timeline." : "The source gives no earlier form.")),
      h("div", {},
        h("h2", {}, "Notes"),
        h("div", { class: "note" }, h("h3", {}, `Evidence: ${e.status}`), h("p", {}, { attested: "The source gives a clear origin.", disputed: "The source gives rival origins or marks a key step as uncertain.", unknown: "The source says that the origin is unknown or obscure." }[e.status])),
        e.first_use && h("div", { class: "note date" }, h("h3", {}, "Dated evidence"), h("p", {}, e.first_use.label), evidence(e.first_use.quote)),
        e.shift && h("div", { class: "note" }, h("h3", {}, "Meaning shift"), h("p", {}, `${e.shift.from} → ${e.shift.to}`)),
        e.myth && h("div", { class: "note myth" }, h("h3", {}, "A popular story that the source rejects"), h("p", {}, e.myth.claim), h("p", {}, e.myth.truth), evidence(e.myth.quote)),
        e.fun_fact && h("div", { class: "note" }, h("h3", {}, "Detail"), h("p", {}, e.fun_fact.text), evidence(e.fun_fact.quote)),
        e.relatives.length > 0 && h("div", { class: "note" }, h("h3", {}, "Relatives in the atlas"), h("ul", { class: "plain" }, e.relatives.map(r => h("li", {}, wordLink(r.word), h("span", { class: "soft" }, ` through ${r.via.join(", ")}`))))),
        h("details", { class: "note" }, h("summary", {}, "Why these tags"), e.tags.map(t => h("div", {}, h("h3", {}, t.tag.replaceAll("-", " ")), h("blockquote", {}, t.quote)))))),
    h("h2", {}, "Evidence and provenance"),
    h("dl", {}, h("dt", {}, "Source"), h("dd", {}, h("a", { href: safeUrl(e.source_url) }, `Wiktionary revision ${e.rev}`), ` of ${e.rev_date}, first English etymology`),
      h("dt", {}, "Added"), h("dd", {}, `${fmtDate(e.added)}, run ${e.run}`), e.chosen && [h("dt", {}, "Chosen by"), h("dd", {}, e.chosen)],
      D.redo.includes(e.word) && [h("dt", {}, "Status"), h("dd", {}, "Queued for a rewrite: this entry breaks a newer quality rule.")], e.roots && [h("dt", {}, "Root lookup"), h("dd", {}, rootText(e.roots))], h("dt", {}, "Checks"), h("dd", {}, tries === 1 ? "Passed on the first attempt" : `Passed on attempt ${tries}`, " · ", h("a", { href: `#/system/${e.word}` }, "Replay this run"))),
    h("details", {}, h("summary", {}, "Full source etymology, with the quoted parts marked"), h("blockquote", {}, highlighted(e))),
    h("nav", { class: "pager", "aria-label": "Neighbouring words" }, prev ? h("a", { href: wordHref(prev.word) }, `← ${prev.word}`) : h("span"), next ? h("a", { href: wordHref(next.word) }, `${next.word} →`) : h("span")))];
}

/* Origins */
function origins(): Page {
  const map: Record<string, string[]> = {};
  D.words.forEach(e => langs(e).forEach(l => (map[l] ||= []).push(e.word)));
  const rows = Object.entries(map).sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
  const links = (words: string[]) => h("ul", { class: "inline" }, words.map(w => h("li", {}, wordLink(w))));
  const row = ([name, words]: [string, string[]], max: number) => {
    const bar = h("span", { class: "fill" }); bar.style.width = `${words.length / max * 100}%`;
    return h("li", {}, h("details", {}, h("summary", {}, h("span", {}, name), bar, h("span", { class: "num" }, String(words.length))), links(words)));
  };
  return ["Origins", h("h1", { tabindex: -1 }, "Where the words come from"), h("p", { class: "soft" }, "A word counts once for each language on its route, so the totals overlap."),
    h("h2", {}, "Languages on the route"), h("ul", { class: "bars", role: "list" }, rows.map(r => row(r, rows[0]![1].length))),
    h("h2", {}, "Shared ancestors"), h("p", { class: "soft" }, "Code finds these. Two words are relatives if they share an ancestor form. A near form counts only if the meanings agree or a human says so."),
    D.ancestors.length ? h("ul", { class: "plain" }, D.ancestors.map(a => h("li", {}, h("h3", {}, `${a.form} `, h("span", { class: "soft" }, a.lang)), links(a.words)))) : h("p", {}, "No two words share an ancestor yet.")];
}

/* System */
type Kind = "agent" | "code" | "human" | "store";
type Part = [name: string, kind: Kind, x: number, y: number, job: string, input: string, output: string, power: string];
const NODES: Record<string, Part> = {
  wiktionary: ["Wiktionary", "store", 20, 90, "The public source. Its text is untrusted data.", "Nothing", "Etymology text at a fixed revision", "Read only"],
  scout: ["Scout", "code", 220, 90, "Draws random words again for each run. Fetches each source once and pins its revision.", "Word pool", "Pinned sources", "Network, writes sources"],
  etymologist: ["Etymologist", "agent", 420, 90, "Turns source text into a story, a timeline and tags. Quotes the source for each step.", "Sources, lessons, rejection reasons", "Proposed entries", "No tools, no files, no network"],
  guard: ["Guard", "code", 620, 90, "Checks schema, verbatim quotes, forms, languages, dates, tags and markup.", "Proposed entries, sources", "Pass, or exact violations", "Writes regression cases"],
  skeptic: ["Skeptic", "agent", 820, 90, "Looks for prose claims that the source does not support.", "Guarded entries, sources", "A verdict for each word", "No tools, no files, no network"],
  cases: ["Cases", "store", 620, 250, "Each Guard rejection becomes a permanent test. A weaker Guard fails the next run.", "Rejected entries", "Regression tests", "Append only"],
  examiner: ["Examiner", "code", 820, 250, "Checks the whole atlas and replays every case before anything is published.", "Staged words, cases", "Promote or stop", "Read only"],
  librarian: ["Librarian", "code", 420, 250, "Looks up each root before a word is accepted: reuses a match, adds a new root, or holds a conflict for a human. Then it writes the batch. All words move, or none.", "Supported words, known roots", "Entries and graph", "Writes words"],
  atlas: ["Atlas", "store", 220, 250, "The words that you read on this site.", "Entries", "This site", "Public"],
  coach: ["Coach", "agent", 820, 400, "Reads the failures of a run and proposes one lesson.", "Failure reasons", "One proposed lesson", "No tools, no files, no network"],
  human: ["Human", "human", 420, 400, "Accepts or rejects each lesson. No agent can change its own rules.", "Proposed lesson", "Decision", "Full control"],
  lessons: ["Lessons", "store", 220, 400, "At most 12 accepted lessons. They join the Etymologist prompt.", "Accepted lesson", "Prompt text", "Human writes"],
};
const EDGES: [path: string, label: string, x: number, y: number, back?: 1][] = [
  ["M150 120H216", "reads", 183, 112], ["M350 120H416", "sources", 383, 112], ["M550 120H616", "entries", 583, 112], ["M750 120H816", "passes", 783, 112],
  ["M665 90V62H505V86", "violations", 585, 56, 1], ["M885 90V28H465V86", "unsupported claims", 675, 22, 1],
  ["M685 150V246", "rejections", 722, 205], ["M750 280H816", "replay", 783, 272], ["M885 150V246", "supported", 920, 205],
  ["M885 310V340H485V314", "all checks pass", 650, 334], ["M420 280H354", "promotes", 386, 272],
  ["M950 120H972V430H954", "failures", 944, 372], ["M820 430H554", "one lesson", 687, 422], ["M420 430H354", "accepts", 386, 422],
  ["M220 430H190V190H485V154", "joins the prompt", 290, 182],
];
// The phone layout: one column in flow order. Edges between neighbours run straight down; others use side lanes.
const TALL = ["wiktionary", "scout", "etymologist", "guard", "skeptic", "cases", "examiner", "librarian", "atlas", "coach", "human", "lessons"];
const LINKS: [from: string, to: string, label: string, back?: 1][] = [
  ["wiktionary", "scout", "reads"], ["scout", "etymologist", "sources"], ["etymologist", "guard", "entries"], ["guard", "skeptic", "passes"],
  ["guard", "etymologist", "violations", 1], ["skeptic", "etymologist", "unsupported claims", 1], ["guard", "cases", "rejections"],
  ["cases", "examiner", "replay"], ["skeptic", "examiner", "supported"], ["examiner", "librarian", "all checks pass"], ["librarian", "atlas", "promotes"],
  ["skeptic", "coach", "failures"], ["coach", "human", "one lesson"], ["human", "lessons", "accepts"], ["lessons", "etymologist", "joins the prompt"],
];
type Edge = [path: string, label: string, x: number, y: number, back?: 1, anchor?: string];
function tallLayout(): [Record<string, [number, number]>, Edge[]] {
  const at: Record<string, [number, number]> = {};
  TALL.forEach((id, i) => at[id] = [200, 20 + i * 90]);
  const lanes = { left: 0, right: 0 };
  const edges = LINKS.map(([a, b, label, back]): Edge => {
    const [, ya] = at[a]!, [, yb] = at[b]!;
    if (TALL.indexOf(b) === TALL.indexOf(a) + 1) return [`M265 ${ya + 60}V${yb - 4}`, label, 272, (ya + yb + 60) / 2 + 4, back, "start"];
    const up = yb < ya, side = up ? "left" : "right", lane = ++lanes[side];
    const x = up ? 200 - 14 * lane : 330 + 14 * lane, edge = up ? 200 : 330, tip = up ? edge - 4 : edge + 4;
    return [`M${edge} ${ya + 30 + (up ? 0 : 8)}H${x}V${yb + 30 - (up ? 8 : 0) + (up ? lane * 3 : 0)}H${tip}`, label,
      up ? edge - 8 : x + 6, up ? ya + 26 : yb + 22, back, up ? "end" : "start"];
  });
  return [at, edges];
}
function diagram(onpick: (id: string) => void, tall = false): [SVGElement, Record<string, SVGElement>] {
  const [place, edges]: [Record<string, [number, number]>, Edge[]] = tall ? tallLayout()
    : [Object.fromEntries(Object.entries(NODES).map(([id, n]) => [id, [n[2], n[3]]])), EDGES.map(([d, l, x, y, b]): Edge => [d, l, x, y, b, "middle"])];
  const svg = s("svg", { viewBox: tall ? "0 0 480 1100" : "0 0 990 480", class: tall ? "tall" : "", role: "group", "aria-label": "System diagram. Select a part to read about it." },
    s("defs", {}, ["", "back"].map(k => s("marker", { id: "arrow" + k, markerWidth: 8, markerHeight: 8, refX: 7, refY: 4, orient: "auto", markerUnits: "userSpaceOnUse" }, s("polygon", { points: "0,0 8,4 0,8", class: `head ${k}` })))),
    edges.map(([d, label, x, y, back, anchor]) => s("g", { "aria-hidden": "true" }, s("path", { d, class: back ? "edge back" : "edge", "marker-end": `url(#arrow${back ? "back" : ""})` }), s("text", { x, y, class: "lbl", "text-anchor": anchor ?? "middle" }, label))));
  const shapes: Record<Kind, (x: number, y: number) => SVGElement> = {
    code: (x, y) => s("rect", { x, y, width: 130, height: 60, class: "shape" }), agent: (x, y) => s("rect", { x, y, width: 130, height: 60, rx: 30, class: "shape" }),
    human: (x, y) => s("polygon", { points: `${x + 18},${y} ${x + 112},${y} ${x + 130},${y + 30} ${x + 112},${y + 60} ${x + 18},${y + 60} ${x},${y + 30}`, class: "shape" }),
    store: (x, y) => s("path", { d: `M${x} ${y + 8}a65 8 0 0 1 130 0v44a65 8 0 0 1 -130 0zM${x} ${y + 8}a65 8 0 0 0 130 0`, class: "shape" }),
  };
  const els: Record<string, SVGElement> = {};
  for (const [id, [name, kind]] of Object.entries(NODES)) {
    const [x, y] = place[id]!;
    const go = () => onpick(id);
    const node = s("g", { class: `node ${kind}`, role: "button", tabindex: 0, "aria-pressed": "false", "aria-label": `${name}, ${kind}`, onclick: go,
      onkeydown(ev) { const { key } = ev as KeyboardEvent; if (key === "Enter" || key === " ") { ev.preventDefault(); go(); } } },
      shapes[kind](x, y), s("text", { x: x + 65, y: y + 32, class: "name", "text-anchor": "middle" }, name), s("text", { x: x + 65, y: y + 48, class: "kind", "text-anchor": "middle" }, kind));
    els[id] = node;
    svg.append(node);
  }
  return [svg, els];
}
type Step = [node: string, text: string, bad?: 1];
function replaySteps(e: Entry): Step[] {
  const out: Step[] = [["scout", `Pinned revision ${e.rev} of "${e.word}".`]];
  e.trace.forEach((a, i) => {
    const why = a.problems.map(p => `${p.code}: ${p.detail}`).join(" ");
    out.push(["etymologist", i ? `Attempt ${i + 1}: rewrote the entry with the rejection reasons.` : `Proposed ${plural(e.stages.length, "timeline stage")} and ${plural(e.tags.length, "tag")}.`]);
    if (a.stage === "etymologist") { out.push(["etymologist", `The agent call failed. ${why}`, 1]); return; }
    if (a.stage === "guard") { out.push(["guard", `Rejected. ${why}`, 1]); return; }
    out.push(["guard", "Passed every deterministic check."]);
    out.push(a.stage === "skeptic" ? ["skeptic", `Rejected. ${why}`, 1] : ["skeptic", "Found no unsupported claim."]);
  });
  if (e.roots) out.push(["librarian", `Root lookup: ${rootText(e.roots)}.`]);
  return [...out, ["examiner", "The whole atlas and every regression case passed."], ["librarian", `Promoted the batch ${e.run}.`], ["atlas", `"${e.word}" is public.`]];
}
function system(name?: string): Page {
  const info = h("div", { class: "note", "aria-live": "polite" });
  const show = (id: string): void => {
    const [title, kind, , , job, input, output, power] = NODES[id]!;
    info.replaceChildren(h("h3", {}, `${title} (${kind})`), h("p", {}, job), h("dl", {}, h("dt", {}, "Receives"), h("dd", {}, input), h("dt", {}, "Returns"), h("dd", {}, output), h("dt", {}, "Permissions"), h("dd", {}, power)));
    for (const [k, el] of Object.entries(els)) el.setAttribute("aria-pressed", String(k === id));
  };
  const [svg, els] = diagram(show, matchMedia("(max-width: 760px)").matches);
  const hard = [...D.words].sort((a, b) => b.trace.length - a.trace.length || a.word.localeCompare(b.word));
  let current = byWord.get(name ?? "") ?? hard[0]!, steps: Step[] = [], at = -1;
  const list = h("ol", { class: "steps" });
  const said = h("p", { role: "status" });
  const now = h("p", { class: "now-step" });
  const mark = () => {
    Object.values(els).forEach(el => el.classList.remove("live", "reject"));
    list.replaceChildren(...steps.slice(0, at + 1).map(([id, text, bad], i) => h("li", { class: bad ? "bad" : "", "aria-current": i === at ? "step" : null }, `${NODES[id]![0]}: ${text}`)));
    if (at >= 0) { const [id, text, bad] = steps[at]!; els[id]!.classList.add("live"); if (bad) els[id]!.classList.add("reject"); show(id); now.textContent = `${NODES[id]![0]}: ${text}`; now.className = bad ? "now-step bad" : "now-step"; }
    else now.textContent = "Press Next step to follow the word through the system.";
    said.textContent = at < 0 ? `${plural(steps.length, "step")}, ${plural(current.trace.length, "attempt")}.` : `Step ${at + 1} of ${steps.length}.`;
    nextBtn.disabled = at >= steps.length - 1; backBtn.disabled = at < 0;
  };
  const load = () => { steps = replaySteps(current); at = -1; mark(); };
  const nextBtn = h("button", { type: "button", onclick() { at++; mark(); } }, "Next step");
  const backBtn = h("button", { type: "button", onclick() { at--; mark(); } }, "Previous step");
  const allBtn = h("button", { type: "button", onclick() { at = steps.length - 1; mark(); } }, "Show all");
  const choose = h("select", { id: "replay-word", onchange(ev) { current = byWord.get(valueOf(ev)) ?? current; load(); } }, hard.map(e => h("option", { value: e.word }, `${e.word} (${plural(e.trace.length, "attempt")})`)));
  choose.value = current.word;
  show("etymologist"); load();
  return ["How it works", h("h1", { tabindex: -1 }, "How the atlas grows"),
    h("p", {}, "Every week the harness adds seven words. Agents read and write. Code decides what is allowed. A human decides what the agents learn."),
    h("section", { class: "replay", "aria-labelledby": "replay-title" }, h("h2", { id: "replay-title" }, "Replay a real run"),
      h("div", { class: "replay-controls" }, h("label", { for: "replay-word" }, "Word"), choose, backBtn, nextBtn, allBtn), said, now),
    h("figure", {}, h("div", { class: "scroll", tabindex: 0, role: "region", "aria-label": "System diagram" }, svg),
      h("figcaption", {}, "Rounded shapes are agents, squares are code, the hexagon is a human, and cylinders are stored data. Dashed red lines send work back. Select a part to see its permissions.")),
    h("div", { class: "system" }, h("div", {}, h("h2", {}, "Selected part"), info), h("div", {}, h("h2", {}, "All steps so far"), list)),
    h("h2", {}, "How it improves"), h("ol", {}, h("li", {}, "The Guard rejects a bad entry and stores it as a regression case."), h("li", {}, "The Etymologist gets the exact reasons and has three attempts. After that, the word is held and another word replaces it."),
      h("li", {}, "The Coach reads all failures of the run and proposes one lesson."), h("li", {}, "A human accepts or rejects the lesson. The next run shows if the first-pass rate changed.")),
    h("h2", {}, "All parts as text"), h("div", { class: "table", tabindex: 0, role: "region", "aria-label": "Parts table, scrollable" }, h("table", {}, h("caption", {}, "The same content as the diagram"), h("thead", {}, h("tr", {}, ["Part", "Kind", "Job", "Permissions"].map(t => h("th", { scope: "col" }, t)))),
      h("tbody", {}, Object.values(NODES).map(n => h("tr", {}, h("th", { scope: "row" }, n[0]), h("td", {}, n[1]), h("td", {}, n[4]), h("td", {}, n[7]))))))];
}

/* Growth and Harness */
type Table = (caption: string, heads: string[], rows: (string | number)[][]) => HTMLElement;
const table: Table = (caption, heads, rows) => h("div", { class: "table", tabindex: 0, role: "region", "aria-label": caption }, h("table", {}, h("caption", {}, caption), h("thead", {}, h("tr", {}, heads.map((t, i) => h("th", { scope: "col", class: i ? "num" : "" }, t)))),
  h("tbody", {}, rows.map(r => h("tr", {}, r.map((c, i) => i ? h("td", { class: "num" }, String(c)) : h("th", { scope: "row" }, String(c))))))));
const sum = (k: "first_pass" | "words"): number => D.runs.reduce((n, r) => n + (r.score[k] || 0), 0);
function growth(): Page {
  const free = D.runs.filter(r => r.model.startsWith("gemini") && r.promoted).reduce((n, r) => n + r.score.accepted, 0);
  return ["Growth", h("h1", { tabindex: -1 }, "How the atlas grows"),
    h("dl", { class: "figures" }, ([["words in the atlas", D.words.length], ["passed on the first attempt", `${sum("first_pass")} of ${sum("words")}`], ["words written by a free model", free], ["waiting for a rewrite", D.redo.length]] as [string, string | number][]).map(([t, v]) => h("div", {}, h("dt", {}, t), h("dd", { class: "num" }, String(v))))),
    h("p", {}, "Each run is one row. A weekly run adds seven words. A rewrite run replaces entries that break a newer quality rule. ", h("a", { href: "#/harness" }, "Open the harness page"), " for models, checks and traces."),
    h("h2", {}, "Runs"), table("One row for each run", ["Run", "Date", "Model", "Tried", "First pass", "Accepted", "Held", "Atlas size", "Promoted"], D.runs.map(r => [r.id, fmtDate(r.date), r.model, r.score.words, r.score.first_pass, r.score.accepted, r.score.held, r.total_words, r.promoted ? "yes" : "no"]))];
}
function harness(): Page {
  const codes: Record<string, number> = {};
  D.runs.forEach(r => Object.entries(r.score.violations).forEach(([k, v]) => codes[k] = (codes[k] || 0) + v));
  const held = D.runs.flatMap(r => r.held.map(x => ({ ...x, run: r.id })));
  const c = D.calibration;
  return ["Harness", h("h1", { tabindex: -1 }, "Harness"), h("p", { class: "soft" }, "The machinery behind the atlas: checks, models, calls and the decisions that wait for a human."),
    h("h2", {}, "Failures caught"), Object.keys(codes).length ? table("Violations by rule, all runs", ["Rule", "Count", "Regression cases"], Object.entries(codes).sort((a, b) => b[1] - a[1]).map(([k, v]) => [k, v, D.cases[k] || 0])) : h("p", {}, "No failures yet."),
    h("h2", {}, "Is the Skeptic reliable?"), c ? h("p", {}, `It saw ${c.claims} labelled claims, of which ${c.unsupported} were false. It caught ${c.caught} and raised ${plural(c.false_alarms, "false alarm")}. The Skeptic uses ${c.model}. The harness author wrote the claims, so the set is small and not independent.`) : h("p", {}, "Not calibrated yet."),
    observability(table),
    h("h2", {}, "Lessons"), D.lessons.length ? h("ul", {}, D.lessons.map(t => h("li", {}, t))) : h("p", {}, "No lesson is accepted yet."),
    D.proposals.map(p => h("div", { class: "note" }, h("h3", {}, `${p.run}: ${p.status}`), h("p", {}, p.lesson), h("p", { class: "soft small" }, p.cause))),
    h("h2", {}, "Root conflicts"), D.reviews.length ? h("ul", {}, D.reviews.flatMap(r => r.conflicts.map(c => h("li", {}, h("strong", {}, r.word), `: is ${c.id.replace("|", " ")} (${c.meaning}) the same root as ${c.root.replace("|", " ").split("#")[0]} (${c.root_meanings.join("; ")}), used by ${c.root_words.join(", ")}?`)))) : h("p", {}, "No root conflict waits for a human."),
    h("h2", {}, "Rewrite queue"), D.redo.length ? h("p", {}, `${plural(D.redo.length, "entry", "entries")} break a newer quality rule and wait for a rewrite: `, D.redo.map((w, i) => [i ? ", " : "", wordLink(w)])) : h("p", {}, "No entry waits for a rewrite."),
    h("h2", {}, "Removed words"), Object.keys(D.dropped).length ? h("ul", {}, Object.entries(D.dropped).map(([w, why]) => h("li", {}, h("strong", {}, w), `: ${why}`))) : h("p", {}, "No word was removed."),
    h("p", { class: "soft" }, `${plural(D.quarantined, "source")} looked like a prompt injection and never reached an agent.`),
    h("h2", {}, "Held words"), held.length ? h("ul", {}, held.map(x => h("li", {}, h("strong", {}, x.word), ` (${x.run}): ${x.attempts.at(-1)?.problems.map(p => p.detail).join(" ")}`))) : h("p", {}, "No word is held.")];
}

function observability(table: Table): Kid[] {
  const R = D.registry, role = (m: string): string => Object.entries(R.active).filter(([, v]) => v === m).map(([k]) => k).join(", ") || "standby";
  const test = (r: Role, m: string): string => { const a: Audition | undefined = R.auditions[r][m]; return a ? `${a.passed ? "passed" : "failed"}: ${a.detail}` : "not tested"; };
  const traced = D.runs.filter(r => r.spans.length).at(-1);
  const out = [h("h2", {}, "Models"), h("p", {}, `Before each run, code reads Google's model list, price page and shutdown dates. It tests new free models on fixed work and switches to the newest model that passes. A model without a proven free tier is never called. Last check: ${R.checked || "never"}.`),
    h("p", { class: "note" }, "The free tier depends on one setting that code cannot see: the Google project must have no billing account. ",
      R.free_tier_seen ? `Google's last quota message named the Free Tier on ${fmtDate(R.free_tier_seen)}.` : "No quota message has named the tier yet."),
    table("Free models, newest first", ["Model", "Role", "Writer test", "Judge test", "Shutdown"], Object.keys(R.free).sort((a, b) => b.localeCompare(a, "en", { numeric: true })).map(m => [m, role(m), test("writer", m), test("judge", m), R.free[m]?.shutdown ?? "not announced"])),
    h("details", {}, h("summary", {}, `Model history, ${plural(R.events.length, "event")}`), h("ul", {}, R.events.toReversed().map(e => h("li", {}, `${e.date} ${e.kind}: ${e.text}`)))),
    h("h2", {}, "Agent calls"), table("All runs, by agent and model", ["Agent", "Model", "Calls", "Failed", "Retries", "Median s", "p95 s", "Tokens in", "Tokens out"], D.telemetry.map(t => [t.agent, t.model, t.calls, t.failed, t.retries, t.p50, t.p95, t.tokens_in.toLocaleString("en"), t.tokens_out.toLocaleString("en")]))];
  if (!traced) return out;
  const t0 = Math.min(...traced.spans.map(x => x.start)), end = Math.max(...traced.spans.map(x => x.start + x.seconds)) - t0 || 1;
  return [...out, h("h2", {}, `Trace of ${traced.id}`), h("p", { class: "soft" }, `${plural(traced.spans.length, "call")} in ${Math.round(end)} seconds. Each bar starts when the call starts.`),
    h("ol", { class: "trace", role: "list" }, traced.spans.map(x => { const bar = h("span", { class: x.ok ? "fill" : "fill failed" }); bar.style.marginLeft = `${(x.start - t0) / end * 100}%`; bar.style.width = `${x.seconds / end * 100}%`;
      return h("li", {}, h("span", {}, `${x.agent} · ${x.model}`), h("span", { class: "lane" }, bar), h("span", { class: "num" }, `${x.seconds}s${x.ok ? "" : " failed"}${x.errors.length ? ` (${x.errors.join(", ")})` : ""}`)); }))];
}

const missing = (text: string): Page => ["Not found", h("h1", { tabindex: -1 }, "Not found"), h("p", {}, text), h("p", {}, h("a", { href: "#/" }, "Open the atlas"))];
let shownView = "";
function render(focus = false): void {
  if (location.hash === "#main") { main.focus(); return; }
  const [path = "", query = ""] = location.hash.replace(/^#\/?/, "").split("?");
  const [view = "", arg] = path.split("/").map(x => { try { return decodeURIComponent(x); } catch { return x; } });
  if (shownView === "" && view !== "") atlasScroll = scrollY;  // remember the place in the list
  if (view === "") readQuery(query);
  const views: Record<string, () => Page> = { "": atlas, w: () => word(arg ?? ""), origins, system: () => system(arg), growth, harness };
  const [title, ...body] = Object.hasOwn(views, view) ? views[view]!() : missing("This page does not exist.");
  main.replaceChildren(...flat(body));
  document.title = `${title} | AutoEtymon`;
  document.querySelectorAll<HTMLElement>("[data-nav]").forEach(a => a.dataset.nav === (view === "w" ? "" : view) ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  const back = focus && view === "" && shownView !== "" && atlasScroll > 0;
  shownView = view;
  if (focus) { main.querySelector("h1")?.focus({ preventScroll: true }); scrollTo(0, back ? atlasScroll : 0); }
}
const button = document.getElementById("theme") as HTMLButtonElement;
const dark = (): boolean => (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
const label = (): string => button.textContent = dark() ? "Light theme" : "Dark theme";
button.addEventListener("click", () => { const t = dark() ? "light" : "dark"; document.documentElement.dataset.theme = t; try { localStorage.setItem("theme", t); } catch {} label(); });
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", label);
label();
try {
  const response = await fetch("data.json", { cache: "no-cache" });
  if (!response.ok) throw new Error(`status ${response.status}`);
  D = await response.json() as Data;
  if (!D.words.length) throw new Error("the atlas is empty");
  byWord = new Map(D.words.map(e => [e.word, e]));
  for (const [g, tags] of Object.entries(D.tag_groups)) tags.forEach(t => groupOf[t] = g);
  addEventListener("hashchange", () => render(location.hash !== "#main"));
  render();
} catch (error) {
  main.replaceChildren(h("h1", {}, "The atlas did not load"), h("p", {}, `Reason: ${error instanceof Error ? error.message : "unknown"}. Reload this page.`));
}
