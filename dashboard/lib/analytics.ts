// Analytics: number formats and helpers shared by the report, game analytics and audience pages.
// Shapes follow docs/analytics-spec.md section 5. Rates and shares arrive as fractions (0.42 = 42%).

export type Range = { from: string; to: string };
export type Hidden = { hidden: true };
export const isHidden = (r: unknown): r is Hidden => !!r && typeof r === "object" && (r as any).hidden === true;

const pad = (n: number) => String(n).padStart(2, "0");
export const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export function lastDays(n: number): Range {
  const to = new Date(), from = new Date();
  from.setDate(from.getDate() - (n - 1));
  return { from: isoDay(from), to: isoDay(to) };
}

const ok = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
/** 1,284 · 12.9K · 4.2M */
export const num = (v?: number | null, digits = 0) => {
  if (!ok(v)) return "—";
  const a = Math.abs(v);
  if (a >= 1e6) return `${(v / 1e6).toFixed(1).replace(/\.0$/, "")}M`;
  if (a >= 1e4) return `${(v / 1e3).toFixed(1).replace(/\.0$/, "")}K`;
  return v.toLocaleString(undefined, { maximumFractionDigits: digits });
};
/** Full number with separators (tables, tooltips). */
export const full = (v?: number | null, digits = 0) => (ok(v) ? v.toLocaleString(undefined, { maximumFractionDigits: digits }) : "—");
export const pct = (v?: number | null, digits = 1) => (ok(v) ? `${(v * 100).toFixed(digits)}%` : "—");
export const secs = (v?: number | null) => (!ok(v) ? "—" : v < 60 ? `${v.toFixed(1)} s` : v < 3600 ? `${(v / 60).toFixed(1)} min` : `${(v / 3600).toFixed(1)} h`);
export const ms = (v?: number | null) => (!ok(v) ? "—" : v < 1000 ? `${Math.round(v)} ms` : `${(v / 1000).toFixed(2)} s`);
export const money = (v?: number | null, currency?: string | null) => {
  if (!ok(v)) return "—";
  try { return v.toLocaleString(undefined, { style: "currency", currency: currency || "USD", maximumFractionDigits: 2 }); }
  catch { return `${v.toFixed(2)} ${currency ?? ""}`.trim(); }
};
export const dayLabel = (d: string) => {
  const t = new Date(`${d.slice(0, 10)}T00:00:00`);
  return Number.isNaN(t.getTime()) ? d : t.toLocaleDateString([], { month: "short", day: "numeric" });
};
export const dateLabel = (d?: string | null) => {
  if (!d) return "—";
  const t = new Date(d.length <= 10 ? `${d}T00:00:00` : d);
  return Number.isNaN(t.getTime()) ? d : t.toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
};
export const sum = (xs: { n?: number | null }[] | undefined) => (xs ?? []).reduce((a, x) => a + (ok(x.n) ? x.n : 0), 0);
// Average per day from the first day with any players: days before measurement began aren't zeros.
export const mean = (xs: { n?: number | null }[] | undefined) => {
  const i = xs?.findIndex((x) => (x.n ?? 0) > 0) ?? -1;
  if (!xs || i < 0) return xs?.length ? 0 : null;
  const tail = xs.slice(i);
  return sum(tail) / tail.length;
};

/** "fewer than 50 players": the privacy floor, when the server tells us its value. */
export const fewer = (min?: number | null) => (ok(min) ? `fewer than ${min} players` : "too few players to show");
/** The server may say its privacy floor in one of these places (not in the contract; optional). */
export const minGroupOf = (d: any): number | null => d?.min_group ?? d?.privacy?.min_group ?? null;

export const COUNTRY = (code?: string | null) => {
  if (!code) return "Unknown";
  try { return new Intl.DisplayNames([], { type: "region" }).of(code.toUpperCase()) ?? code; } catch { return code; }
};

/** A breakdown row whose shape the contract leaves open ("countries: [...]"): find a label and a count. */
export function looseRow(r: any): { label: string; value: number | null; approx?: boolean; share?: number | null } {
  if (typeof r === "string") return { label: r, value: null };
  const label = r.country !== undefined ? COUNTRY(r.country)
    : r.device_class !== undefined ? [r.device_class, r.os].filter(Boolean).join(" · ")
    : r.name ?? r.theme ?? r.key ?? r.label ?? r.os ?? "—";
  const value = r.players ?? r.reach ?? r.installs ?? r.n ?? r.count ?? r.games ?? null;
  return { label: String(label), value: ok(value) ? value : null, approx: !!r.approx, share: ok(r.share) ? r.share : null };
}

export const REASONS: Record<string, string> = {
  automation: "Automated browser (webdriver)",
  outside_hub: "Played outside the hub (dev server, tests, a browser)",
  emulator: "Emulator",
  bad_time: "Clock far off (24 h ahead or 7 days behind)",
  impossible: "Impossible numbers (more in-view time or taps than the time allows)",
  flood: "Flood (over 3,000 events per player per hour)",
  bad_screen: "Missing or tiny screen",
};
export const KIND_NAMES: Record<string, string> = {
  popped: "Popped", sliced: "Sliced", broke: "Broke", collected: "Collected", stacked: "Stacked", served: "Served", tapped: "Tapped", used: "Used",
  matched: "Matched",
};

/** One line per interaction kind: what the player actually did with the branded piece (shown on hover). */
export const KIND_HELP: Record<string, string> = {
  popped: "The player tapped a branded balloon and popped it (Pop Rush).",
  sliced: "The player swiped through a branded lantern or fish and cut it in two (Lantern Slash).",
  stacked: "The player dropped a branded block onto the tower (Stack Tower).",
  served: "The player solved a level and the drink poured into the branded cup (Pipe Pour).",
  collected: "The player picked up a branded item, like the energy-drink power-up (Alley Parkour).",
  broke: "The player's ball hit a branded brick and broke it (Brick Breaker).",
  matched: "The player lined up branded fruit and cleared them (Fruit Match).",
  used: "The player used a branded piece in play, like shooting the branded ball (Bounce Court).",
  tapped: "The player tapped a branded piece.",
};
export const kindHelp = (k: string) => KIND_HELP[k] ?? "Something the player did with a branded piece.";

/** One line per number shown in the reports, by its label (shown on hover over tiles and column headings). */
const METRIC_HELP: Record<string, string> = {
  impressions: "How many times a branded piece appeared on screen. Each balloon or lantern counts once.",
  viewable: "Appearances where at least half the piece was on screen for a full second (the industry standard for 'seen').",
  "viewable rate": "Share of appearances that were viewable.",
  "avg seconds in view": "Average time a branded piece stayed on screen per appearance, while the player was actively playing.",
  "avg in view": "Average time a branded piece stayed on screen per appearance, while the player was actively playing.",
  "exposure hours": "All the time branded pieces were on screen, added up.",
  reach: "How many different players saw the brand at least once.",
  "players reached": "How many different players saw the brand at least once.",
  frequency: "How many times each player saw the brand, on average.",
  interactions: "How many times players did something with a branded piece: popped, sliced, stacked, collected...",
  "interaction rate": "Interactions per appearance: how often an appearance of the brand was played with.",
  "screen share": "How much of the screen the branded piece covered, on average.",
  players: "Different players (one per phone).",
  "monthly players": "Different players in the last 30 days.",
  "players, last 30 days": "Different players in the last 30 days.",
  "daily players": "Different players per day, averaged since measuring began.",
  "new players": "Players who played for the first time in this period.",
  "minutes per player per day": "Average active play time per player on the days they played (idle and paused time not counted).",
  "sessions per player per day": "How many times a player opens games on a day they play.",
  sessions: "How many times a game was opened and played.",
  "sessions per player": "How many times each player opened the game, on average.",
  "avg session": "Average active time per game session.",
  "come back the next day": "Share of new players who played again the day after their first day.",
  "retention d1 / d7 / d30": "Share of new players who came back 1, 7 and 30 days after their first day.",
  "day 1": "Share of new players who came back the day after their first day.",
  "day 7": "Share of new players who came back 7 days after their first day.",
  "day 14": "Share of new players who came back 14 days after their first day.",
  "day 30": "Share of new players who came back 30 days after their first day.",
  runs: "Finished runs or rounds of the game.",
  "avg score": "Average score per run.",
  "best score": "Highest score in this period.",
  "avg run": "Average length of a run.",
  "load time (median)": "Time from opening the game until it is ready to play, for a typical player.",
  "load time (slowest 10%)": "Load time for the slowest 10% of opens.",
  "fps (average)": "Frames per second: how smooth the game runs. 60 is smooth; below 30 feels choppy.",
  "fps (worst 10%)": "Frames per second in the choppiest 10% of moments.",
  fps: "Frames per second: how smooth the game runs. 60 is smooth; below 30 feels choppy.",
  "errors per session": "Code errors per game session. Ideally 0.",
  opens: "How many times the game was opened from the hub.",
  "avg minutes": "Average minutes per open.",
  games: "Games in the Game Hub.",
  "win rate": "Share of finished levels that were won.",
  started: "Times the level was started.", won: "Times the level was won.", lost: "Times the level was lost.",
  quit: "Times the player left the level before finishing.",
};
export const metricHelp = (label: unknown) => (typeof label === "string" ? METRIC_HELP[label.trim().toLowerCase()] : undefined);
