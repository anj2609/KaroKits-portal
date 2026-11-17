# Base kit

The base every Game Hub game starts from: the studio's Phaser 4 + TypeScript + Vite project, plus
a **kit** in `src/kit/` that holds **only what is the same for every game**: how it reaches
AdForge, how it lives inside the Game Hub, saving, and the hook the checks drive. Nothing a player
sees or hears is in the kit.

**Every game designs its own title screen, menus, buttons, typography, sounds, effects, pause and
game-over screens**, from its own brief and art bible, so no two games in the hub look or feel
alike. Do not copy another game's UI or feel code.

The project ships as a tiny placeholder game ("Tap Demo", deliberately plain: title, how-to, play,
over) to show the wiring.
**Replace everything in `src/game/`, `assets/`, `adforge/` and `data/`, and `icon.png`.**

## What the kit does

| File | What it does |
|---|---|
| `src/kit/start.ts` | `startGame({ id, scenes, home?, background?, phaser? })`: waits for AdForge (at most ~1.5 s), starts Phaser portrait at `W` = 720 by `H` (from the phone's shape), scaled to fit, with the game's own scenes; then the lifecycle and the hook. `W`, `H`, `currentGameId()`. |
| `src/kit/adforge.ts` | Awaits `window.AdForge.ready()` and calls `patchPhaser(Phaser)`, so every `this.load.image(key, url)` whose key carries an ad loads that ad, fitted to the sprite's size. Fails open. `hasAd(key)`, `isBrandPicture(key)`. **Measurement** (AdForge measures ad sprites, screens, pauses, errors and fps by itself; the game adds a few calls, all safe no-ops without `window.AdForge`): `levelStart(level)`, `levelEnd(level, result, score, durMs, moves?)` (`result` `'win'`/`'lose'`/`'quit'`), `runEnd(score, durMs, reason?)` for endless games, `adEvent(key, kind, n?)` for each player interaction with an ad sprite (`kind` `popped`, `sliced`, `broke`, `collected`, `stacked`, `served`, `tapped`, `used`; `key` = the whole piece's sprite key), `track(name, props)`. |
| `src/kit/hub.ts` | When the hub app (or the tab) goes to the background: stops the loop and Phaser's sound and emits **`'hub-pause'`** on `game.events` (**`'hub-resume'`** on return), so the game can open its own pause screen. **Owns Android's Back** (see contract 9); Back on the home screen asks with the hub's own dialog (`GameHub.askLeave()`). `inHub()`, `exitToHub()`. |
| `src/kit/howto.ts` | The how-to-play flow (contract 11): `playOrHowto(scene)` for the title's Play (the `howto` scene before the first round only, saved with `Store`), `openHowto(scene)` for the title's `?` button, `closeHowto(scene)` for the how-to screen's button, `howtoSeen()`, `HOWTO` (= `'howto'`). The screen itself is the game's. |
| `src/kit/save.ts` | `Store<T>` over localStorage (fails soft); `vibrate(ms)`. |
| `src/kit/testing.ts` | `window.game` for the checks: `scene` (top running scene's key), `state` (that scene's `state`, or what `exposeState()` gave), `play` (the scene object), `press(code)`, `hold(code, on)`, `tap(x, y)`, `swipe([[x, y], ...])`, `back()` (Android's back button), `exited` (true once the game asked to leave), `step(n)` (with `?manual=1` only `step` advances the game), `named(name)` / `tapNamed(name)` (a game object by its `setName` name: the title's `help` and `play`, the how-to screen's `play`), `measured` (every `levelEnd` / `runEnd` so far). |
| `src/kit/index.ts` | What games import: `import { startGame, W, H, Store, vibrate, inHub, exitToHub, exposeState, hasAd } from './kit'`. |
| `src/hook.ts` | The studio's hook types and `?manual=1` / `?seed=`. |
| `tools/check.mjs` | **`npm run check`**: types, unit, build, single build, browser tests (`e2e`), the **idle check** (`idle`, contract 12), AdForge check, the app icon check (`icon`, contract 13), one line each; full output in `production/qa/check.log`. `npm run check -- e2e` runs one step. |
| `tests/integration/kit.ts` | Helpers for browser tests: `open`, `stepUntil`, `startRound` (title → how-to screen if shown → play), `writeBotScore({ score, seconds, levels? })`. |
| `tests/integration/idle.spec.ts` | The idle check (`@idle`): a round with no input, 1.5× the session length on the scene clock, against QA's bot score. |
| `tools/shots.mjs` | **`npm run shots`**: every screen listed in `tools/shots.config.mjs` at 720×1280 into `production/qa/evidence/<id>/`, plus **`sheet.png`**, all screens on one small image (the one to review). |
| `tools/browser.mjs` | Finds the installed Chrome/Edge for the checks (WebGL in software). |
| `tools/adforge-check.mjs` | The ad-able sprites check (`node tools/adforge-check.mjs .`). |
| `tools/icon_kit.py` | Building blocks for the game's app icon (`Icon(top, bottom)`, `backdrop`, `glow`, `rays`, `add` a sprite, `sparkles`, `vignette`, `draw`, `save`), used from `tools/make-art.py`. `save` writes `icon.png` and `production/qa/evidence/<id>/icon-preview.png`. |
| `tools/icon-check.mjs` | The app icon check (`node tools/icon-check.mjs .`, contract 13). |

## What a game must do (the contract)

1. **`src/main.ts`**: `startGame({ id: '<hub id = AdForge app id>', scenes: [...] })` with the game's
   own scenes, first one first.
2. **Load ad-able sprites by key** in the game's loading scene with `this.load.image('<key>', url)`,
   the same key as `adforge/adforge-game.json`; draw them with `setDisplaySize` at their slot size.
   (Rules: `.claude/docs/hub-rules.md` §2 in the hub studio.)
3. **Keep the round's public state** in the play scene's `state` property (or call `exposeState`),
   so checks can read it. Make the game drivable by the hook: key input via Phaser's keyboard or
   window listeners, touch via Phaser pointer events.
4. **Run game logic on the scene clock**, never on animation completion: moves, win checks,
   timers and sequences use `update(time, delta)` or `this.time.delayedCall`, and tweens are only
   visual. Tweens follow real time, so with `?manual=1` a check could not step through them.
5. **Handle `'hub-pause'`**: when the app goes to the background mid-round, the round must come
   back paused (with the game's own pause screen), never already lost.
10. **Measurement:** levelled games call `levelStart` / `levelEnd` (every way a level ends: win, lose, quit), endless
   games `runEnd` at game over; every player interaction with an ad sprite calls `adEvent(key, kind)` (a balloon
   popped, a lantern sliced, a block stacked, a cup served). Banners and posters have none. From `./kit/adforge`.
6. **Rules as plain functions** in `src/game/` with Vitest tests in `tests/unit/`; randomness only
   through a seeded rng.
7. **A scripted run** of a real round in `tests/integration/<game>.spec.ts`, driven through the
   hook, asserting on `window.game.state`. Keep the kit's `@boot` test. Headless browsers render
   in software and are slow: step in larger chunks and give polls a 30 s timeout.
9. **Back (kit-owned, identical in every game):** never call `GameHub.on('backButton')`. A scene may
   define `onBack(): boolean` and return true when it handled Back. Play: Back opens the pause
   overlay; with the overlay open, Back resumes. Every other screen defines no handler: the kit
   returns to `home` (default `'title'`), and Back on `home` asks with the hub's own dialog
   ("Leave <game>? Keep playing / Back to hub", `GameHub.askLeave()`; outside the hub or in an older
   hub it leaves directly, which is what the checks see as `exited`). The title shows a small
   back-to-hub button when `inHub()` (a direct `exitToHub()`). The kit's @boot Back tests check it.
   On every phone (Android and iPhone) the hub itself floats a small round hub button over the game (players can
   drag it to either side) that asks the same question, so every game can always be left; the game needs nothing for it.
   **Pause overlay:** Resume and Home are the same width and height (Resume in the main colour, Home in
   the secondary one); sound / music / vibration toggles, if shown, are one row of equal round buttons.
11. **How to play (kit flow, the game's look):** a scene with key **`howto`**: the brief's 2 or 3 "How to
   play" steps, one short line each with a small picture drawn from the game's own sprites, and ONE big
   button (Play / Got it) whose game object is named **`play`** (`setName('play')`) and calls
   `closeHowto(this)`; no `onBack`. The title's Play calls `playOrHowto(this)` (so the screen shows
   before the FIRST round only) and Space on the title does the same; the title has a small **`?`**
   button named **`help`** calling `openHowto(this)`. Add `Howto` to `startGame`'s scenes. The kit's
   @boot test checks it on fresh storage. `npm run shots` includes the how-to screen.
12. **Idle check:** a round where nobody touches the screen must not score or progress by itself. Put
   the round's length in `data/config.json` as **`session_seconds`** (a typical round for untimed
   games). QA's round bot plays a real round well and calls `writeBotScore({ score, seconds, levels? })`
   (`tests/integration/kit.ts`), which writes `production/qa/bot-score.json`. `npm run check`'s `idle`
   step then plays a round with no input for 1.5× `session_seconds` (else the bot's round, else 90 s)
   and passes only if no level was won and either the round was lost (`levelEnd(.., 'lose')`, or it
   ended before 2/3 of the session) or its `state.score` is under 10% of the bot's (0 in a thinking
   game). Result in `production/qa/idle.json`. A failing idle check is a design fault: fix the game.
8. **Art** in `assets/`; each ad-able sprite's file also in `adforge/sprites/`, at exactly its asset type's size (`tools/asset-types.json`; set `asset_type`, and `variant` / `part` when it has them, in `adforge/adforge-game.json`).
   Record every file in `assets/provenance.yaml`.
13. **App icon:** `icon.png` at the project root, the picture the Game Hub shows for the game (its cards, the
   library, its page; without one the hub shows the title's first letter). Drawn in `tools/make-art.py` with
   `tools/icon_kit.py`: 1024 x 1024, opaque, full-bleed (the hub and phones round the corners), the game's hero
   object big on a lit background in the game's palette, recognisable at 60 px, no letters or words. The kit's
   `icon.png` is the Tap Demo's: `npm run check` (step `icon`) fails while a game still has it, and the studio's
   ship step refuses a game without its own. Look at `production/qa/evidence/<id>/icon-preview.png`.

## Core files: do not change

`src/kit/**`, `src/hook.ts`, `vite.config.ts`, `tsconfig.json`, `playwright.config.ts`, the
`@boot` tests in `tests/integration/boot.spec.ts`, `tests/integration/kit.ts` and
`tests/integration/idle.spec.ts`. If a game needs something new that *every* game
would need (a platform or AdForge matter, not a look or feel), log a decision; it is then added
to the kit in `<ADFORGE_ROOT>/studio/kits/base`.

## Commands

```bash
npm ci                 # once
npm run dev            # play while working (http://localhost:5173)
npm run build          # dist/: what the hub packages
npm run test:unit      # the rules
npm run test:e2e       # @boot + the game's scripted run (headless browser)
npm run test:idle      # the idle check (after test:e2e wrote production/qa/bot-score.json)
npm run check          # everything, one line per step
npm run shots          # every screen + sheet.png
node tools/adforge-check.mjs .   # the ad-able sprites
node tools/icon-check.mjs .      # the app icon
```
