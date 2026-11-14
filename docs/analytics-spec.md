# AdForge analytics: the contract

One first-party measurement system. Games (through the AdForge game SDK) and the Game Hub app send events only to
AdForge. From them AdForge builds (1) brand campaign reports (asset analytics), (2) game analytics, (3) an audience
page for pitching. No third-party trackers, no personal data, no advertising IDs, IP addresses never stored.
No sample/fake data anywhere: every number comes from real events.

Owners: **server** = `D:\AdForge\backend`; **client** = `D:\AdForge\sdk\js\adforge-game.js`, the studio kits, the
games, the hub (`D:\game-hub`); **dashboard** = `D:\AdForge\dashboard`. Each owner touches only its own files.

---

## 1. Ingest

`POST /api/v1/runtime/{app_key}/events` (no admin auth; same rate limiter and CORS as the runtime config). `app_key` is
a registered application's `app_key`, or the special key **`game-hub`** for the hub app itself (no Application row).
Unknown app → 404. Body may arrive as `application/json` or `text/plain` (sendBeacon); parse JSON either way. Max 512 KB,
max 500 events per request. Answer `202 {"accepted": n, "invalid": n, "dropped": n}`.

```json
{
  "install": "uuid or null",            // random ID the hub creates and keeps; null for child-directed games
  "session": "uuid",                     // one per game launch (hub: one per app foreground)
  "sdk": "2",
  "game_version": "1.4.0", "hub_version": "1.0.0",
  "device": {"os": "android", "class": "phone", "screen": "1080x2400", "lang": "en-IN", "model": "A069"},
  "flags": {"webdriver": false, "in_hub": true, "child": false},
  "events": [ {"e": "session_start", "t": 1794662112378, "load_ms": 840}, ... ]
}
```

- `t` is the client's epoch ms. The server stores `at` = `t` (or receive time when `t` is missing).
- **Country**: from header `CF-IPCountry` / `X-Country` when present (exact); else the region of `device.lang`
  (`en-IN` → `IN`, flagged approximate). The IP address is never stored or logged in analytics tables.
- `device.model` is used only for the emulator check and is not stored.
- Unknown event names are dropped (counted in `dropped`). String props are truncated (120 chars).

### Event names and fields

Hub app (`app_key = game-hub`):
| e | fields |
|---|---|
| `hub_open` | – |
| `hub_close` | `dur_ms` |
| `game_open` | `game` (game id), `from` (`list`) |
| `game_close` | `game`, `dur_ms` |
| `poll_answer` | `poll`, `answer` (option index), `arm` |

Game, sent automatically by the SDK:
| e | fields |
|---|---|
| `session_start` | `load_ms` (page start → game ready) |
| `session_end` | `dur_ms`, `active_ms` (visible, not paused, not idle) |
| `screen` | `name` (Phaser scene key, or set by the game) |
| `pause` / `resume` | – |
| `error` | `msg` (≤120 chars, no user data) |
| `perf` | `fps` (average over the last 30 s), `fps_min` |
| `ad` | per sprite key, aggregated since the last flush: `k` sprite key, `c` creative_id, `cp` campaign_id, `imp`, `vimp`, `meas`, `ms` (in-view ms), `sms` (Σ screen share × ms, for a weighted average), `arm` (`a`/`b`/`holdout`/null) |
| `ad_int` | `k`, `c`, `cp`, `kind` (popped, sliced, broke, collected, stacked, served, tapped, used), `n`, `arm` |

Game, sent by the game's own code (a few calls):
| e | fields |
|---|---|
| `level_start` | `level` |
| `level_end` | `level`, `result` (`win`/`lose`/`quit`), `score`, `dur_ms`, `moves` (optional) |
| `run_end` | `score`, `dur_ms`, `reason` (optional) |

### Invalid traffic (marked at ingest, stored with a reason, excluded from every report, counted in "quality")
| reason | rule |
|---|---|
| `automation` | `flags.webdriver` true |
| `outside_hub` | `flags.in_hub` false (dev server, tests, a browser) |
| `emulator` | `device.model` matches emulator names (sdk_gphone, Emulator, generic, Android SDK built for) |
| `bad_time` | `t` more than 24 h in the future or 7 days in the past |
| `impossible` | an `ad` event whose `ms` exceeds the time since the previous flush + 20 s, or `ad_int` `n` > 30 per second of the flush window |
| `flood` | more than 3,000 events per install per hour |
| `bad_screen` | screen missing or below 100 px on a side |

---

## 2. Measurement rules (SDK)

Follows the IAB/MRC Intrinsic In-Game Measurement Guidelines 2.0 (display):
- Poll every **200 ms**.
- **Impression**: an ad sprite object goes from not rendered to rendered with >0 visible pixels, while the page is
  visible and the game not paused. Each appearance of a pooled piece (each balloon) is one impression.
- **Measured**: an impression the SDK could measure (Phaser auto-tracking or the game's manual `exposure` calls).
- **Viewable**: at least **50%** of the object's bounds inside the canvas, the visible part covering at least **1.5%**
  of the canvas, for **5 consecutive polls (1 s)**. One viewable per impression.
- **In-view time** (`ms`): every poll where the object is ≥50% in view, page visible, not paused, not idle.
- **Idle**: `document.hidden`, the game paused (hub-pause or the game's pause), or no touch/key for 30 s. Idle time is
  never counted.
- **Screen share**: visible object area ÷ canvas area, weighted by in-view time.
- Auto-tracking for Phaser: the SDK wraps `Phaser.Game.prototype.step` (inside `patchPhaser`) to find running games;
  each poll it walks active scenes' display lists (containers included) for GameObjects whose texture key is an ad
  sprite key, checks `visible`, alpha > 0 up the parent chain, and world bounds against the camera/canvas.
- Manual API for other engines: `AdForge.exposure(key, inViewFraction, screenShare, objectId?)` called each frame or
  poll while the object exists, and `AdForge.exposureEnd(key, objectId?)` when it leaves.

### SDK public API (additions)
```
AdForge.track(name, props)            // level_start, level_end, run_end
AdForge.adEvent(key, kind, n = 1)     // a player popped/sliced/collected a branded piece (no-op if the key has no ad)
AdForge.screen(name)                  // optional; Phaser scenes are reported automatically
AdForge.setPaused(bool)               // optional; hub-pause is detected automatically
AdForge.exposure(...), AdForge.exposureEnd(...)
AdForge.arm(key) -> 'a' | 'b' | 'holdout' | null
```

### Sending
- Flush every **15 s**, on `visibilitychange` → hidden, on `pagehide`, and after `session_end`.
- `fetch(url, {method: 'POST', keepalive: true, body: JSON, headers: text/plain})`; `navigator.sendBeacon` with a
  `text/plain` blob on pagehide. Failed batches are kept in localStorage (cap 2,000 events) and retried.
- `install`: `ADFORGE_CONFIG.install` (the hub injects it); else a UUID kept in localStorage. `null` when
  `ADFORGE_CONFIG.child` is true. `flags.in_hub` = `!!window.GameHub || !!ADFORGE_CONFIG.install`.
- Measurement must never break a game: every tracker call is wrapped in try/catch.

---

## 3. A/B picture tests and holdout brand lift

- **Picture test**: a brand uploads a second picture (B) for one checklist box. While a test runs, every slot that
  shows box A gets `creative.ab = {"test_id", "b": <RuntimeCreative>, "split": 0.5}` in the runtime config.
- **Holdout**: a brand campaign has `holdout_pct` (0–50, default 0). Its creatives get
  `creative.holdout = {"bc": brand_campaign_id, "pct": 10}`.
- The SDK assigns the arm deterministically: `fnv1a(install + id) / 2^32 < split` (holdout first: inside `pct` →
  `holdout`: the game's own picture shows, exposure is still measured and reported with `arm: "holdout"`).
  No install (child) → always `a`, never holdout.
- **Brand-lift poll**: the hub asks `GET /api/v1/runtime/game-hub/poll?install=...`; the server returns at most one
  open poll for a campaign this install was exposed to (arm a/b) or held out from, not answered before, at most one
  poll per install per day: `{"poll": id, "question": "...", "options": ["...", ...]}` or `{"poll": null}`. The hub shows
  it as a small dialog when the player returns to the hub from a game (skippable), and posts `poll_answer` to its
  events. The lift report compares the "brand" answer rate exposed vs holdout.
- Picture-test winner rule: two-proportion z-test on interaction rate (interactions ÷ impressions), and
  Welch's t-style comparison on mean in-view seconds; a winner is declared only at p < 0.05 with ≥100 viewable
  impressions per arm; otherwise "not enough data yet".

---

## 4. Storage (server)

Migration 0008. Postgres; counters upserted at ingest (`INSERT ... ON CONFLICT DO UPDATE`), no batch job needed.
- `analytics_events` (raw, kept **90 days**): id, at, received_at, app, install, session, event, country,
  country_approx, os, device_class, game_version, props (JSON), invalid (reason or null). Index (app, at), (event, at).
- `analytics_players` (app, install) PK: first_day, last_day, active_days, country, device_class, os.
- `analytics_player_days` (app, day, install) PK: sessions, active_ms (kept 400 days). DAU, MAU, retention.
- `analytics_ad_hourly` PK (hour, app, placement_key, creative_id, campaign_id, arm): impressions, measured, viewable,
  inview_ms, share_ms, interactions (JSON kind → n), invalid_impressions. `brand_campaign_id` column (from the campaign).
- `analytics_ad_reach` (campaign_id, install) PK: brand_campaign_id, first_at, last_at, impressions, viewable,
  interactions, arm.
- `analytics_game_hourly` PK (hour, app): sessions, session_ms, active_ms, levels_started, levels_won, levels_lost,
  levels_quit, runs, errors, load_ms_sum, load_n, fps_sum, fps_n, invalid_events.
- `creative_tests`: id, brand_id, asset_kind, variant, creative_a, creative_b, split, status (running/stopped),
  created_by, created_at, stopped_at.
- `brand_campaigns` gets `holdout_pct` (int, default 0), `price_cpm` (numeric, null), `currency` (3, null),
  `budget` (numeric, null).
- `lift_polls`: id, brand_campaign_id, question, options (JSON), brand_option (index), status, created_at.
  `lift_answers` (poll_id, install) PK: arm, answer, at.
- Pruning: a background task at startup and every 6 h deletes raw events older than 90 days and player days older
  than 400 days.

Privacy: `ANALYTICS_MIN_GROUP` (setting, default 50): any breakdown row with fewer unique installs is returned as
`{"hidden": true}` instead of numbers. Local dev `.env` sets it to 1.

---

## 5. Report API (admin, viewer role)

All take `from`, `to` (ISO dates, default last 30 days) and return JSON. Shapes below are the contract the dashboard
builds against; extra fields are fine, missing fields are not.

`GET /api/v1/admin/analytics/brand-campaigns/{id}/report`
```
{ campaign: {id, name, brand, status, created_at, start_time, end_time, games, slots, holdout_pct, price_cpm, currency, budget},
  summary: {impressions, viewable, viewable_rate, measured_rate, avg_inview_s, exposure_hours, avg_screen_share,
            reach, frequency, interactions, interaction_rate, invalid_rate},
  daily: [{day, impressions, viewable, interactions, reach}],
  by_hour_of_day: [{hour, impressions, viewable}],
  by_game: [{app_key, name, impressions, viewable, viewable_rate, avg_inview_s, interactions, interaction_rate, reach}],
  by_object: [{asset_kind, kind_name, impressions, viewable, avg_inview_s, avg_screen_share, interactions, interaction_rate}],
  by_picture: [{creative_id, name, asset_kind, variant, url, impressions, viewable, avg_inview_s, interactions, interaction_rate}],
  by_slot: [{app_key, placement_key, name, asset_kind, impressions, viewable, avg_inview_s, interactions}],
  interactions_by_kind: [{kind, n}],
  by_country: [{country, approx, reach, impressions, viewable}],
  by_device: [{device_class, os, reach, impressions, viewable}],
  quality: {invalid_impressions, invalid_rate, by_reason: [{reason, n}]},
  economics: {price_cpm, currency, cost, cost_per_1000_viewable, cost_per_engagement} | null,
  tests: [{test_id, asset_kind, variant, a: {...arm stats}, b: {...}, winner: "a"|"b"|null, verdict, p_interaction, p_inview}],
  lift: {holdout_pct, exposed: {answers, brand_share}, holdout: {answers, brand_share}, lift_pts, p, verdict} | null,
  benchmarks: [{metric, value, source, url}],
  method: [{metric, how}] }
```
`GET /api/v1/admin/analytics/brands/{id}/report` – same shape over all the brand's campaigns.
`GET /api/v1/admin/analytics/games`
```
{ hub: {dau: [{day, n}], mau, new_players: [{day, n}], sessions, minutes_per_player_day, retention: {d1, d7, d30},
        game_opens: [{app_key, name, opens, players, avg_minutes}]},
  games: [{app_key, name, dau_avg, players, sessions, avg_session_s, d1, d7, levels_won_rate, errors_per_session, fps}] }
```
`GET /api/v1/admin/analytics/games/{app_key}`
```
{ app_key, name,
  audience: {dau: [{day, n}], mau, new_players: [{day, n}], countries: [...], devices: [...]},
  engagement: {sessions, sessions_per_player, avg_session_s, minutes_per_player_day, screens: [{name, views}]},
  retention: {d1, d7, d30, cohorts: [{week, players, d1, d7, d14, d30}]},
  progress: {levels: [{level, started, won, lost, quit, win_rate, avg_s}], runs, avg_score, best_score, avg_run_s},
  health: {load_ms_p50, load_ms_p90, fps_avg, fps_p10, errors_per_session, top_errors: [{msg, n}]} }
```
`GET /api/v1/admin/analytics/audience` – hub totals for pitching:
`{players_30d, dau_avg, mau, minutes_per_player_day, sessions_per_player_day, retention: {d1,d7,d30}, games, game_themes:[...], countries:[...], devices:[...], since}`

Creative tests: `POST /api/v1/admin/brands/{id}/tests` multipart (`kind`, `variant`, `file`): uploads picture B with
the same checks as the checklist, starts a test against the current box picture (A). `GET .../tests`,
`POST /api/v1/admin/creative-tests/{id}/stop`. A brand campaign's `holdout_pct`, `price_cpm`, `currency`, `budget`
are set in `BrandCampaignIn`. Polls: `POST /api/v1/admin/brand-campaigns/{id}/polls` `{question, options, brand_option}`,
`GET` the same path.

Benchmarks (published, vendor-reported, shown as "industry reference", with links):
viewable rate 98.9% mobile (Moat, cited by Anzu), mean time viewed 3.1 s (Lumen/Anzu), brand lift +13% awareness /
+14% recall (Anzu), IVT 0.16% mobile (HUMAN, cited by Anzu), IAB/MRC viewability definition (IAB IIG Guidelines 2.0).
