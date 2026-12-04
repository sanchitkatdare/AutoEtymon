export type Status = "attested" | "disputed" | "unknown";
export interface Problem { code: string; detail: string }
export interface Attempt { stage: "etymologist" | "guard" | "skeptic" | "accepted"; problems: Problem[] }
export interface Stage { lang: string; form: string; meaning: string; relation: string; quote: string }
export interface Entry {
  word: string; gloss: string; story: string; status: Status; stages: Stage[];
  first_use: { label: string; quote: string } | null;
  tags: { tag: string; quote: string }[]; tag_names: string[];
  myth: { claim: string; truth: string; quote: string } | null;
  shift: { from: string; to: string } | null;
  fun_fact: { text: string; quote: string } | null;
  rev: number; rev_date: string; source_url: string; source_text: string; run: string; added: string;
  relatives: { word: string; via: string[] }[]; trace: Attempt[];
  roots: { reused: string[]; new: number } | null; chosen: string | null;
}
export interface Span {
  agent: string; model: string; start: number; seconds: number; ok: boolean; retries: number;
  errors: (string | number)[]; tokens_in: number; tokens_out: number;
}
export interface Score {
  words: number; first_pass: number; accepted: number; held: number; violations: Record<string, number>;
  agent_seconds: number; agent_calls: number; cost_usd: number; tokens_in: number; tokens_out: number;
}
export interface Run {
  id: string; kind: "bootstrap" | "weekly"; date: string; model: string; promoted: boolean; problems: string[];
  score: Score; total_words: number; started: string | null; spans: Span[]; held: { word: string; attempts: Attempt[] }[];
}
export interface Audition { passed: boolean; score: number; detail: string; date: string; prompt: string }
export type Role = "writer" | "judge";
export interface Registry {
  checked: string | null; free_tier_seen?: string; free: Record<string, { shutdown: string | null }>; active: Partial<Record<Role, string>>;
  auditions: Record<Role, Record<string, Audition>>; events: { date: string; kind: string; text: string }[];
}
export interface RootConflict { id: string; meaning: string; root: string; root_meanings: string[]; root_words: string[]; match: "exact" | "near" }
export interface Data {
  words: Entry[]; ancestors: { lang: string; form: string; words: string[] }[]; tag_groups: Record<string, string[]>;
  runs: Run[]; cases: Record<string, number>; lessons: string[]; redo: string[]; dropped: Record<string, string>; quarantined: number; reviews: { word: string; run: string; conflicts: RootConflict[] }[]; registry: Registry;
  calibration: { model: string; claims: number; unsupported: number; caught: number; false_alarms: number } | null;
  telemetry: { agent: string; model: string; calls: number; failed: number; retries: number; p50: number; p95: number; tokens_in: number; tokens_out: number }[];
  proposals: { run: string; status: string; lesson: string; cause: string }[];
}
