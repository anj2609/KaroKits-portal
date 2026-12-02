// Game idea research (docs/ideas-spec.md): the shapes the Ideas page reads, and the words for them.
// The server is the source of truth; these readers only tolerate small shape differences (a list or a page of items,
// fields at the top level or inside `data`) and never fill anything in.

export type SourceRow = { key: string; ok: boolean; skipped?: boolean; items?: number | null; error?: string | null };
export type Run = {
  id: string; status: string; step?: string | null; focus?: string | null;
  started_by?: string | { name?: string; email?: string } | null; started_at?: string | null; finished_at?: string | null;
  error?: string | null; sources?: SourceRow[] | null; counts?: Record<string, number> | null;
  feed?: (string | { at?: string; text?: string; line?: string; kind?: string })[]; ideas?: Idea[];
};
export type Check = { ok: boolean; reason?: string | null };
export type Part = { key: string; label?: string; points: number; max: number; note?: string | null };
export type Evidence = { signal_id?: string; url?: string | null; title?: string | null; quote?: string | null; source?: string | null };
export type Complaint = { quote?: string | null; text?: string | null; url?: string | null; title?: string | null; signal_id?: string };
export type Similar = {
  signal_id?: string; url?: string | null; title?: string | null; name?: string | null; source?: string | null;
  why_similar?: string | null; what_players_complain_about?: string | null; complaints?: (Complaint | string)[]; complaint_quotes?: (Complaint | string)[];
};
export type AdObject = { asset_kind: string; name?: string | null; role_in_play?: string | null; why_brandable?: string | null; universal?: boolean | null };
/** An object the idea proposes that is not in the catalogue yet; it joins the catalogue when the game is built. */
export type NewObject = { key?: string | null; name?: string | null; size?: string | null; shape?: string | null; role?: string | null;
  universal?: boolean | null; role_in_play?: string | null; why_brandable?: string | null };
export type Idea = {
  id: string; run_id?: string | null; rank?: number | null; status: string; title: string; passed?: boolean | null;
  score?: number | null; breakdown?: unknown; checks?: Record<string, Check> | null; note?: string | null;
  created_at?: string | null; decided_by?: string | null; decided_at?: string | null; data?: Record<string, any> | null;
  pitch?: string; fun?: string; replay?: string; idle?: string; fantasy?: string; purpose?: string; usp?: string; mechanic_id?: string; core_verb?: string; twist?: string; theme?: string; player_action?: string;
  run_ends?: string; mode?: string; session_seconds?: number; look?: string; themes?: string[];
  ad_objects?: AdObject[]; new_objects?: NewObject[]; known_game_note?: string | null; why_now?: Evidence[]; similar_games?: Similar[]; build_effort?: string;
  revised_from?: string | null; revision_note?: string | null;
  self_scores?: { hook?: number; feel?: number; depth?: number; reasons?: string | Record<string, string> };
};

/** Only ideas that score at least this are shown anywhere in Ideas (the studio builds nothing under it); the rest
 * stay stored and are only counted. */
export const MIN_SHOWN = 90;
export const isShown = (i: Idea) => (i.score ?? 0) >= MIN_SHOWN;
/** A score as people compare it with the bar: one decimal, never rounded up to it (89.8 stays 89.8). */
export const fmtScore = (n: number) => (Math.floor(n * 10) / 10).toFixed(1);

/** A list endpoint may answer with an array or a page ({items}). */
export const rows = <T,>(r: any): T[] => (Array.isArray(r) ? r : Array.isArray(r?.items) ? r.items : []);

/** The idea's fields, wherever the server put them (top level wins over the stored `data`). */
export function fields(i: Idea): Idea {
  const d = i.data ?? {};
  const out: any = { ...d };
  for (const [k, v] of Object.entries(i)) if (v !== undefined && v !== null) out[k] = v;
  return out as Idea;
}

export const RUNNING = ["queued", "collecting", "mechanics", "ideas", "scoring", "improving"];
export const isRunning = (r?: Run | null) => !!r && RUNNING.includes(r.status);
export const STEPS = [
  ["collecting", "Collecting"], ["mechanics", "Mechanics"], ["ideas", "Ideas"], ["scoring", "Scoring"], ["improving", "Improving"], ["done", "Done"],
] as const;

export const SOURCE_NAMES: Record<string, string> = {
  apple_chart: "App Store charts", apple_new: "App Store new games", apple_lookup: "App Store rating counts",
  apple_reviews: "App Store reviews", play_chart: "Google Play charts", play_details: "Google Play details", play_reviews: "Google Play reviews",
  cited_reviews: "Reviews of cited games", web_gamedistribution: "GameDistribution (HTML5)", web_itch: "itch.io (HTML5)",
  news: "Industry news", reddit: "Reddit",
};
export const SIGNAL_NAMES: Record<string, string> = {
  ...SOURCE_NAMES, chart_new: "New in a chart", chart_climber: "Chart climber", chart_young: "Young game in a top 100",
};
export const sourceName = (k?: string | null) => (k ? SIGNAL_NAMES[k] ?? k.replace(/_/g, " ") : "");

export const CHECKS: Record<string, { label: string; rule: string }> = {
  schema: { label: "Complete", rule: "Every field is there and of the right type." },
  evidence: { label: "Evidence", rule: "At least 2 'why now' items from at least 2 different pages, each quoting this run's signals word for word (at least 3 words) and saying something about the idea's action, theme or objects." },
  objects: { label: "Ad objects", rule: "At least 4 objects from the catalogue or valid new ones; at least 1 you play with (not only banners and posters), at least 1 any brand can supply; never a background." },
  format: { label: "Format", rule: "Runs of 30 s to 2 min, one thumb (tap, swipe or drag), levels or endless." },
  idle: { label: "Needs the player", rule: "If you do nothing, you lose or the score stays near zero: the game never scores or progresses by itself." },
  original: { label: "Original", rule: "No chart game's name in the title or pitch, and not too close to any chart game's or our own games' description." },
  distinct: { label: "Distinct", rule: "Not too close to another idea of this run (the higher-scored one is kept)." },
  family_cap: { label: "Family limit", rule: "At most 3 ideas of the same mechanic family per run (the best-scored are kept)." },
  policy: { label: "Policy", rule: "No gambling, not aimed at children, no graphic violence." },
};
export const checkLabel = (k: string) => CHECKS[k]?.label ?? k.replace(/_/g, " ");

type PartInfo = { label: string; max: number; text: string };
const PART_INFO: Record<string, PartInfo> = {
  rising: { label: "Mechanic is rising", max: 25, text: "How strongly the mobile market shows this mechanic rising: its young, new, climbing and under-a-year-old games on the App Store and Google Play, and how many charts and countries they are in. Established games add little; a mechanic seen only in web games is capped low." },
  hook: { label: "3-second hook", max: 15, text: "Whether a player gets it and wants it within 3 seconds, from head-to-head comparisons with the run's other ideas." },
  feel: { label: "Satisfying feel", max: 10, text: "How satisfying each action feels (pops, snaps, combos), from head-to-head comparisons." },
  session_depth: { label: "Session and depth", max: 15, text: "How much there is to master (head-to-head comparisons), plus how well the mode and session length fit our format." },
  brands: { label: "Brand objects", max: 15, text: "How many ad objects, how many of them you play with, and how many any brand can supply. New objects count like catalogue ones." },
  buildable: { label: "Buildable by the studio", max: 10, text: "From its build effort: low 10, medium 6, high 2." },
  fresh: { label: "Familiar but fresh", max: 10, text: "How much room its mechanic family has in today's charts: a few games is best, a crowded family scores less, none at all is unproven. A little less when it plays like a famous game with only a new theme." },
};
const PART_ALIASES: Record<string, string> = {
  proof: "rising", mechanic_rising: "rising", rising_proof: "rising", proof_rising: "rising", market: "rising",
  hook_3s: "hook", three_second_hook: "hook", 
  satisfying_feel: "feel", depth: "session_depth", session: "session_depth", session_and_depth: "session_depth",
  brand: "brands", brand_objects: "brands", brand_demand: "brands", objects: "brands", build: "buildable", buildability: "buildable",
  familiar_fresh: "fresh", familiar_but_fresh: "fresh", freshness: "fresh",
};
export const partInfo = (key: string): PartInfo | undefined => PART_INFO[PART_ALIASES[key] ?? key];

/** The score breakdown as a list, whether the server sent a list or a map of parts. */
export function parts(b: unknown): Part[] {
  const one = (key: string, v: any): Part | null => {
    if (v == null) return null;
    const info = partInfo(key);
    if (typeof v === "number") return { key, points: v, max: info?.max ?? 0 };
    const points = Number(v.points ?? v.score ?? v.value ?? 0);
    return {
      key, label: v.label ?? v.name, points, max: Number(v.max ?? v.out_of ?? info?.max ?? 0),
      note: v.note ?? v.why ?? v.reason ?? v.explanation ?? null,
    };
  };
  if (Array.isArray(b)) return b.map((v: any) => one(String(v.key ?? v.part ?? v.name ?? ""), v)).filter(Boolean) as Part[];
  if (b && typeof b === "object") return Object.entries(b as Record<string, any>).map(([k, v]) => one(k, v)).filter(Boolean) as Part[];
  return [];
}

export const failedChecks = (i: Idea) => Object.entries(i.checks ?? {}).filter(([, c]) => !c.ok);
export const personName = (p: Run["started_by"]) => (typeof p === "string" ? p : p?.name ?? p?.email ?? "");
export function duration(from?: string | null, to?: string | null) {
  if (!from) return "—";
  const s = Math.max(0, Math.round(((to ? new Date(to) : new Date()).getTime() - new Date(from).getTime()) / 1000));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m} min ${s % 60} s` : `${Math.floor(m / 60)} h ${m % 60} min`;
}
export const feedText = (l: NonNullable<Run["feed"]>[number]) => (typeof l === "string" ? l : l.text ?? l.line ?? "");
