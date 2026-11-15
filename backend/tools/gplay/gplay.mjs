// Google Play for AdForge's game-idea research (docs/ideas-spec.md §2), through the maintained google-play-scraper
// library: Google Play has no public feed, and parsing its pages ourselves would break every few months.
//
//   node gplay.mjs < job.json      job: {"cmd": "charts"|"details"|"reviews", ...}; prints one JSON object on stdout:
//                                  {"results": [...], "errors": ["what failed", ...], "calls": n}
//
// charts:  {categories: ["GAME_CASUAL"], collections: ["TOP_FREE", "GROSSING"], countries: ["us"], num: 100, lang: "en"}
// details: {apps: [{appId, country, lang}]}
// reviews: {apps: [{appId, country, lang}], num: 100, low_max: 8, high_max: 4}
//
// Slow and low volume on purpose: at least `gap_ms` (default 1000) between calls, up to 2 retries with a growing wait.
// A call that still fails is named in `errors`; nothing is ever filled in. Reviewer names and images are never output.
import gplay from "google-play-scraper";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function readJob() {
  const chunks = [];
  for await (const c of process.stdin) chunks.push(c);
  return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
}

function makeCall(gap, retries) {
  let last = 0;
  let calls = 0;
  const call = async (fn) => {
    let err;
    for (let attempt = 0; attempt <= retries; attempt++) {
      const wait = last + gap - Date.now();
      if (wait > 0) await sleep(wait);
      last = Date.now();
      calls++;
      try {
        return await fn();
      } catch (e) {
        err = e;
        if (attempt < retries) await sleep(gap * 2 * (attempt + 1));
      }
    }
    throw err;
  };
  return { call, count: () => calls };
}

const iso = (d) => {
  if (!d) return null;
  const t = new Date(d);
  return Number.isNaN(t.getTime()) ? null : t.toISOString().slice(0, 10);
};
const why = (e) => String((e && (e.message || e)) || "failed").slice(0, 160);

async function charts(job, call) {
  const results = [], errors = [];
  for (const country of job.countries || []) {
    for (const collection of job.collections || []) {
      for (const category of job.categories || []) {
        try {
          const rows = await call(() => gplay.list({ category, collection, country, lang: job.lang || "en", num: job.num || 100 }));
          rows.forEach((a, i) => results.push({ country, chart: collection, genre: category, rank: i + 1, app_id: a.appId,
            name: a.title, summary: a.summary || "", url: a.url, developer: a.developer || "" }));
        } catch (e) {
          errors.push(`${country}/${collection}/${category}: ${why(e)}`);
        }
      }
    }
  }
  return { results, errors };
}

async function details(job, call) {
  const results = [], errors = [];
  for (const a of job.apps || []) {
    try {
      const d = await call(() => gplay.app({ appId: a.appId, country: a.country || "us", lang: a.lang || "en" }));
      results.push({ app_id: d.appId, name: d.title, released: iso(d.released), installs: d.installs || null,
        min_installs: d.minInstalls ?? null, ratings: d.ratings ?? null, score: d.score ?? null, genre: d.genre || "",
        genre_id: d.genreId || "", summary: d.summary || "", url: d.url, updated: d.updated ? iso(d.updated) : null,
        screenshots: (d.screenshots || []).slice(0, 6) });
    } catch (e) {
      errors.push(`${a.appId}: ${why(e)}`);
    }
  }
  return { results, errors };
}

async function reviews(job, call) {
  const results = [], errors = [];
  const lowMax = job.low_max ?? 8, highMax = job.high_max ?? 4;
  for (const a of job.apps || []) {
    try {
      const r = await call(() => gplay.reviews({ appId: a.appId, country: a.country || "us", lang: a.lang || "en",
        sort: gplay.sort.NEWEST, num: job.num || 100 }));
      let low = 0, high = 0;
      for (const v of r.data || []) {
        const stars = Number(v.score) || 0;
        if (!stars || !v.text) continue;
        if (stars <= 3 && low < lowMax) low++;
        else if (stars >= 4 && high < highMax) high++;
        else continue;
        results.push({ review_id: v.id, app_id: a.appId, country: a.country || "us", stars, title: v.title || "",
          text: String(v.text).slice(0, 1000), date: v.date ? iso(v.date) : null });
      }
    } catch (e) {
      errors.push(`${a.appId}: ${why(e)}`);
    }
  }
  return { results, errors };
}

const CMDS = { charts, details, reviews };

const job = await readJob();
const fn = CMDS[job.cmd];
if (!fn) {
  process.stdout.write(JSON.stringify({ results: [], errors: [`unknown cmd ${job.cmd}`], calls: 0 }));
  process.exit(2);
}
const { call, count } = makeCall(Math.max(1000, job.gap_ms || 1000), job.retries ?? 2);
const out = await fn(job, call);
process.stdout.write(JSON.stringify({ ...out, calls: count() }));
