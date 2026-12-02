# Game idea research ("Ideas"): the contract

Weekly (or on demand) research that turns REAL market signals into scored casual game ideas for the studio.
Method (from studio practice: Voodoo, Homa, AppMagic): start from what is rising in the market, extract the
proven **mechanics** (never the games), combine a proven mechanic + one fresh twist + a theme under our rules,
check hard in code, score, show the top 5. A person picks; the ranking is advice.

Our games are casual portrait one-thumb games played on **phones** (HTML5 inside our Android-first hub app), so
the market we read is **mobile**: the App Store and Google Play casual, puzzle and word charts (YouTube is deliberately not a source). HTML5 web
portals are a minor signal. Free sources only; no X/Twitter.

No mock or sample data anywhere. A source that fails is reported as failed, never filled in. **Our own data never
steers the ideas**: no analytics, no brand demand; our games appear only so an idea is not a copy of one of them.

Owners:
- **studio** (`D:\AdForge\studio`): `/game-ideas` skill + `market-researcher` agent (the Claude steps);
- **server** (`D:\AdForge\backend`): collectors, checks, scoring, storage, API, run button;
- **dashboard** (`D:\AdForge\dashboard`): the Ideas page.

---

## 1. One run, step by step

`/game-ideas [run=<id>] [focus words...]` in `D:\AdForge\studio` (from a terminal, or started by AdForge's button):

1. **Collect** (code): `D:/AdForge/backend/.venv/Scripts/python D:/AdForge/backend/scripts/research.py start [--run <id>] [--focus "..."]`
   creates the run in AdForge (or uses the given one), fetches every source, cleans the signals (§2), saves the
   snapshot, and writes `D:/AdForge/studio/research/<run_id>/signals.json`, `context.json` and `brief.md` (one short line per
   useful signal: what the agent reads; signals.json stays the source of truth for the checks). The brief must fit one
   Read (25,000 tokens): it is held under 100,000 characters (~18k tokens): rising sections whole, the rest capped
   (established games as a short list of what is crowded), and over that the least useful sections are trimmed first.
2. **Mechanics** (Claude, `market-researcher` Job 1): reads brief.md and context.json, writes `mechanics.json`.
3. **Screenshots** (code): `... research.py shots <run_id>` saves 2 portrait store screenshots of each mechanic's top
   2 games (rising first, then most charts x countries; the same game on both stores counts once) to
   `shots/<mechanic_id>/`, with `shots/index.md`. Links come from the App Store lookup and Google Play's details.
   Ideas (same agent, Opus, Job 2): looks at the screenshots, then writes `ideas.json`, about 20 ideas, designed fun
   first (`fun`, `replay`, `idle`), ad objects chosen last; at most 3 per mechanic family.
4. **Pairs** (code): `... research.py pairs <run_id>` runs the checks and writes `pairs.json`: pairs among the ideas that
   pass (each in about 6 pairs, balanced, shuffled with the run id as the seed).
5. **Judging** (same agent, Job 3): reads ideas.json + pairs.json, writes `judgements.json` (§6b).
6. **Check and score** (code): `... research.py finish <run_id>` checks mechanics.json (§5), validates `ideas.json`, runs
   every check, scores (hook/feel/depth from the judgements), stores the ideas, writes `result.json` (top 5 + the rest
   with reasons + the mechanics report), prints a summary.
7. The lead replies with the top 5 in a few lines. Cards are in AdForge's Ideas page.

`research.py status <run_id> <step> [--error "..."]` lets the skill report progress (collecting, mechanics,
ideas, scoring, done, failed).

---

## 2. Sources (all free)

Every fetched item becomes a **signal** with a stable id. A failing source is listed in `sources` with its error and
the run continues; a source that is not configured is listed with `"skipped": true` (not failed).

| source key | what | how |
|---|---|---|
| `apple_chart` | Top free and top grossing, 100 per chart, genres 7003 Casual, 7012 Puzzle, 7019 Word; countries us, gb, in, br, de, jp | `https://itunes.apple.com/{cc}/rss/topfreeapplications/limit=100/genre={g}/json` (and `topgrossingapplications`) |
| `apple_new` | Newest free games (only those released in the last 12 months are kept) | `https://itunes.apple.com/{cc}/rss/newfreeapplications/limit=100/genre=6014/json` (us, gb) |
| `apple_lookup` | Rating counts of the flagged apps (growth proxy, diffed between runs) | `https://itunes.apple.com/lookup?id={ids}&country=us` |
| `apple_reviews` | Recent reviews of the top 8 climbers (1–3 stars kept for complaints, 4–5 for what players love) | `https://itunes.apple.com/{cc}/rss/customerreviews/page=1/id={id}/sortBy=mostRecent/json` |
| `play_chart` | Google Play top free and top grossing, GAME_CASUAL, GAME_PUZZLE, GAME_WORD, same 6 countries (English listings) | `backend/tools/gplay/gplay.mjs` (npm `google-play-scraper` 10.1.4), ≥ 1 s between calls, 2 retries |
| `play_details` | Release date, installs bucket, rating count of the ~150 Play apps in most charts (new/climbing first) | same script, `details` |
| `play_reviews` | Reviews of the top 8 Play climbers / rising apps (same rule as Apple), in the country's language | same script, `reviews` |
| `web_gamedistribution` | Newest HTML5 games (minor signal) | GameDistribution catalogue RSS (JSON), retry 3x |
| `web_itch` | New and popular HTML5 games (minor signal) | `https://itch.io/games/html5/new-and-popular.xml` |
| `news` | Games-industry analysis | gamerefinery, mobilegamer.biz, pocketgamer.biz, naavik, deconstructoroffun feeds |
| `reddit` | Player buzz, top of the week | r/AndroidGaming, iosgaming, MobileGaming, incremental_games; ≥ 10 s apart, retry once on 429 |

Google Play has no "new games" list any more (the library offers TOP_FREE, TOP_PAID and GROSSING only), so there
is no `play_new`: young Play games are found from their release dates (`play_details`).

Polite fetching: a descriptive User-Agent, timeouts 20 s, at most 2 requests a second per host. Only titles,
summaries and short review texts are kept; never reviewer names.

**Derived chart signals** (code, per store, vs the previous successful run's ranks in `research_chart_ranks`):
`chart_new` (in a chart now, not last run), `chart_climber` (up ≥ 10 places), `chart_young` (released < 90 days and in a
top 100). A chart the previous run did not fetch (a new store or country) makes nobody new in it. On the first run
only release dates mark what is rising; say so in the summary.

**Rising vs established.** A chart game is *rising* when released in the last 12 months, or new in a chart, or
climbing. Older games are labelled `established` in their text and meta (`stage`: young, recent, established,
unknown; `rising`: bool); they show what is crowded, not what is rising.

**Cleaning** (before signals.json is written; counts in `cleaning`):
- gambling and casino games are dropped everywhere (charts, new list, reviews, web, news, Reddit): casino,
  poker, bingo, teen patti, rummy, pachinko/パチ/スロ, jackpot, vegas, betting, lottery, a casino category, or "slots"
  in a gambling context ("Sort Slot" puzzles stay);
- news and Reddit: only items from the last 30 days that name a chart game or use a mechanic or genre word.

## 3. `signals.json`
```json
{ "run_id": "...", "fetched_at": "ISO", "focus": "...", "first_run": false, "cleaning": {"dropped_gambling": 12, ...},
  "sources": [{"key": "apple_chart", "ok": true, "items": 3600, "error": null}],
  "signals": [
    {"id": "s123", "source": "chart_young", "url": "https://apps.apple.com/...", "title": "Meowdoku!",
     "text": "App Store · Puzzle · young, released 2026-10-02 · #1 Casual US (free) · in 4 charts across GB, US · also in 3 charts on Google Play · <summary>",
     "meta": {"store": "apple", "country": "us", "genre": "7003", "rank": 1, "prev_rank": null, "release": "2026-10-02", "app_id": "...",
              "stage": "young", "rising": true, "spread": 4, "spread_total": 7}},
    {"id": "s456", "source": "play_reviews", "url": "...", "title": "Review of Magic Sort! (2★)", "text": "<review ≤400 chars>", "meta": {"store": "play", "stars": 2, "app_id": "..."}},
  ] }
```
Charts are summarised per app and store (one signal with its best rank, countries and charts; `spread` = charts x
countries in its store, `spread_total` = across both stores by name), so the file stays under ~1,500 signals.

## 4. `context.json`
```json
{ "asset_kinds": [{"key": "balloon", "name": "Balloon", "role": "play_piece", "universal": true, "size": "256x256", "shape": "round"}, ...],
  "our_games": [{"id": "pop-rush", "title": "Pop Rush", "description": "..."}],
  "new_object_sizes": {"piece": "256x256", "bar": "512x128", "banner": "1024x256", "poster": "768x512"},
  "rules": ["casual, portrait, one thumb, played on phones ...", "runs or levels of 30 s to 2 min", "at least 4 ad objects, at least one of them the piece you play with; never the background", "...", "at most 3 ideas per mechanic family"] }
```
No analytics and no brand demand.

## 5. `mechanics.json` (agent; checked by code)
```json
{ "mechanics": [{"id": "m1", "verb": "sort", "summary": "drag coloured items into matching containers until all are sorted",
                 "fail_state": "...", "hook": "...", "seen_in": ["s123", "s140"], "rising": "3 young top-10 sort games in 4 countries",
                 "family": "sort items by colour"}] }
```
Only mechanics backed by ≥ 2 signals. A mechanic is a verb + loop, never a game name. `family` groups mechanics that
are the same puzzle in a different skin (arrows, car parks and bus jams: "tap pieces out in the right order").
Code checks it in `finish` (and `pairs`) and reports what it changed:
- **evidence must match**: every game signal in `seen_in` must mention, in its title or own description (not the facts
  code added), the mechanic's action (its verb or a synonym:
  sort/organize/arrange, merge/combine, jam/traffic/parking/bus/car, arrow/slide out, pour/sand/fill, shoot/aim/bubble/blast,
  word/letter/spell, stack/balance/fit, run/dodge, idle/upgrade/clicker...; the summary's actions only when the verb names
  none). Games that don't are dropped from it and don't count;
- **one game backs one mechanic**: a signal in several mechanics' `seen_in` stays in the one it fits best;
- a mechanic backed only by web-portal games is **unproven** (its rising score is capped low).

## 6. `ideas.json` (agent): the contract the checks read
```json
{ "ideas": [{
   "title": "Fizz Stack", "pitch": "One sentence.",
   "fun": "the moment that feels good (6+ words)", "replay": "why a 10th run (6+ words)",
   "fantasy": "who the player is in the theme's world and what they make (6+ words)",
   "purpose": "the goal across many sessions the levels serve (6+ words)", "usp": "what similar games don't do (6+ words)",
   "idle": "if you do nothing: what happens when the player stops touching the screen for the whole round (6+ words)",
   "mechanic_id": "m1", "core_verb": "stack", "twist": "one fresh twist", "theme": "summer beach",
   "player_action": "one thumb: tap to drop", "run_ends": "when ...", "mode": "levels|endless", "session_seconds": 60,
   "look": "a few words", "themes": ["summer", "party"],
   "ad_objects": [{"asset_kind": "drink_can", "role_in_play": "the piece you stack", "why_brandable": "..."}],
   "new_objects": [{"name": "Sticker", "key": "sticker", "size": "piece", "shape": "round", "role": "play_piece", "universal": true,
                    "role_in_play": "...", "why_brandable": "..."}],
   "why_now": [{"signal_id": "s123", "quote": "exact words from that signal's title or text"}],
   "similar_games": [{"signal_id": "s140", "what_players_complain_about": "...", "complaint_signal_ids": ["s456"]}],
   "self_scores": {"hook": 1-5, "feel": 1-5, "depth": 1-5, "reasons": "one line each"},
   "build_effort": "low|medium|high"
}]}
```
`similar_games` are settled by code in `finish` (`similar.py`): a cited game stays only if it is one of the idea's mechanic's games (or a chart game of its family), and the list is topped up to 3 from the mechanic's own games, rising first; each says why (`why_similar`).
`new_objects` (optional; or `ad_objects` entries with `"new": true`): objects the catalogue lacks. Size piece 256x256 /
bar 512x128 / banner 1024x256 / poster 768x512; shape round/outline/rect. They join the catalogue only when the game
is built. `self_scores` are only a fallback for §6b. `fantasy`, `purpose` and `usp` are required (schema), and the theme must be in the play:
`player_action`, `fun` or `fantasy` names a thing of the theme's world (schema fails a theme that is only paint). Studio's build
request carries `fun`, `replay`, `idle`, `fantasy`, `purpose` and `usp` word for word.
`idle` ("If you do nothing"): the player must lose or stay near zero (the board fills, the timer runs out; nothing
scores by itself); a thinking game may say "nothing happens, the level waits". An idea whose game would progress or
score with no input plays itself and is dropped (and fails the `idle` check).

### 6b. `pairs.json` (code) and `judgements.json` (agent)
```json
{"pairs": [{"id": "p1", "a": 3, "b": 17, "a_title": "...", "b_title": "..."}], "criteria": {"hook": "...", "feel": "...", "depth": "..."}}
{"judgements": [{"pair": "p1", "hook": "a", "feel": "b", "depth": "a", "why": "a few words"}]}
```
`a`/`b` are indexes into ideas.json; `finish` uses the judgements only when the titles still match (a new ideas.json
needs `pairs` again; `pairs` moves an older judgements.json to judgements.previous.json).

### 6c. Improve (one round, after the first `finish`)
`research.py improve` writes `improve.md`: each top idea that passed but scores under 90 (at most 5), every score part
it lost with the score's own note and what would honestly win it back, and the run's rising mechanics whose family
still has room. The agent (Job 4) writes `revisions.json` `{"revisions": [{"from": i, "what_changed", "idea": {...}}]}`;
`research.py revise` appends the revisions to `ideas.json` beside the originals (`revised_from`, `revision_note`;
`ideas.original.json` keeps the first version). Then pairs, judging and `finish` again over all of them: the same
checks and score, and `distinct` keeps the better of an idea and its revision. Nothing is adjusted by hand.

## 7. Checks (code, in `finish`); a failing idea is kept with its reasons, never silently dropped
| check | rule |
|---|---|
| `schema` | all fields present and of the right type; `fun`, `replay` and `idle` at least 6 words each (optional for your own ideas) |
| `evidence` | ≥ 2 `why_now` items; every `signal_id` exists in this run; every `quote` (normalised) appears in that signal's title + text, has ≥ 3 words, and shares a meaningful word (stemmed, synonyms, no stop words) with the idea's core verb / mechanic action, player action, theme or ad objects; the items come from ≥ 2 different URLs |
| `objects` | ≥ 4 objects (catalogue kinds + valid new objects); ≥ 1 you play with (role play_piece, reward or power_up, or a new object marked as the piece), never only surfaces; ≥ 1 universal; none a background. A new object must have all its fields, not be a background, not be a functional item whose look says what it does (magnet, shield, bomb...) unless it is a product, and not duplicate a catalogue kind (then: use the existing key) |
| `format` | `session_seconds` 30–120; `player_action` mentions one thumb / tap / swipe / drag; mode levels or endless |
| `idle` | the "if you do nothing" line must not say the game still scores or progresses: it fails when it names scoring or progress (score, points, win, earn, progress, clear, complete, fill, collect, grow...) and no loss or negation word at all (lose, fail, ends, over, runs out, topples, no, not, never, nothing, zero, stays, waits...), or when one clause says the score goes on by itself ("you still score", "points add up on their own") without a negation. Conservative word heuristics; required for researched ideas, passes when an own idea leaves it out |
| `original` | no chart game's whole name; text similarity to every chart game's summary and to each of our games' description < 0.55 |
| `distinct` | similarity to every other idea in this run < 0.7 (the higher-scored one is kept) |
| `family_cap` | at most 3 ideas per mechanic family (the 3 best-scored that pass everything else); the rest fail with "too many ideas of the same kind" |
| `policy` | no gambling words; not aimed at children (baby, nursery, toddler, kids, preschool, school kids...); no graphic violence (kill, blood, gore, smash a village, war crimes...) |

**Known games** (a note, never a failure): an idea that plays like a famous casual game (Suika merge, 2048, Flappy
Bird, Tetris, Candy Crush, Fruit Ninja, Subway Surfers, Angry Birds, Helix Jump, Stack, Wordle, Threes, Bubble Shooter,
Zuma; text similarity ≥ 0.25 to its description, or 3 of its key action words) gets `known_game_note: "Plays like X; twist: <its twist>"`.

## 8. Score (code, 100 points; shown with a breakdown)
| part | points | from |
|---|---|---|
| proof the mechanic is rising | 25 | its checked mechanic's young / new / climbing / under-a-year games on both stores (up to 15; established games 0.5 each), their spread in charts x countries (up to 10); web-only = unproven, at most 5 |
| 3-second hook | 15 | pairwise judgements (Bradley–Terry strength with one virtual win and loss), relative to the run's strongest idea on the criterion, which gets full marks; without judgements the self-score, and the note says so |
| satisfying feel | 10 | pairwise judgements (same) |
| session and depth | 15 | depth from the pairwise judgements (10.5; an `idle` that lets the game score or progress by itself loses; a game that waits is fine) + mode/session fit (4.5) |
| brand objects | 15 | number of objects (6), share you play with (4.5), share any brand can supply (4.5); new objects count normally; no demand |
| buildable by the studio | 10 | `build_effort` low 10 / medium 6 / high 2 |
| familiar but fresh | 10 | how crowded its mechanic family is in the current charts: distinct chart games (both stores, by name) whose title or own description mentions the family's action. None 3 ("unproven"), 1–3 10; more, by share of all the run's chart games: < 2 % 10, < 4 % 8, < 7 % 6, < 12 % 4, else 2. −3 with a known-game note and a theme-only twist |
Top 5 = best scores among ideas passing every check, one per mechanic `family` (falls back to `core_verb`).

## 9. Storage (migrations 0009, 0010)
- `research_runs`: id, status (queued, collecting, mechanics, ideas, scoring, done, failed), focus, started_by,
  started_at, finished_at, step, error, folder, sources (JSON), counts (JSON), log_path, pid.
- `research_chart_ranks`: run_id, store (apple, play), country, chart, genre, app_id (≤ 160: Play package names), name,
  rank, release_date, rating_count (for new/climbers next run, per store).
- `game_ideas`: id, run_id (null for your own ideas), rank, status (candidate, top, picked, rejected, own), title, data
  (the idea as written), evidence (resolved why_now/similar games, known_game_note, valid new_objects), checks, passed,
  score, breakdown, created_at, decided_by, decided_at, note.

## 10. API (admin only for runs; viewer may read)
- `POST /api/v1/admin/research/runs` `{focus?}` → starts `claude -p "/game-ideas run=<id> <focus>"` in `D:\AdForge\studio` in
  the background (stream-json log in the run folder). One run at a time (409). `POST /research/runs/{id}/stop`.
- `GET /api/v1/admin/research/runs`, `GET /research/runs/{id}` → run + `feed` + ideas (top first, then passing, then failing).
- `GET /api/v1/admin/ideas?status=` ; `POST /api/v1/admin/ideas` (your own idea: same fields as §6, `why_now` optional,
  checks run except `evidence`, no family limit) ; `PATCH /api/v1/admin/ideas/{id}` `{status: picked|rejected|candidate, note?}`.
- Every card carries: idea fields, `why_now` resolved to {url, title, quote, source, store, stage}, `similar_games` with
  their complaint quotes, `ad_objects` (name, role, universal), `new_objects`, `known_game_note`, `checks`, `score`, `breakdown`.
  No brand counts.
