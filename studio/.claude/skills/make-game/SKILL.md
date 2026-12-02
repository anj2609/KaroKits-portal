---
name: make-game
description: "Builds one Game Hub game end to end with the studio's agents: style, brief, project, rules, art, look, screens, checks, ship to AdForge and the hub. Use when asked to make or build a hub game, or with an App Factory request file."
argument-hint: "<game idea | requests/<id>.json>"
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Agent
---
# Make a hub game

You are the studio lead. **The agents write the game; you coordinate, check and ship.** Read
`.claude/docs/hub-rules.md` once. Do not read the kit or agents' files beyond what a step names.

**Headless:** AdForge runs this with nobody watching. Never ask a question; decide and note it in
the log. The AdForge login is in `ADFORGE_EMAIL` / `ADFORGE_PASSWORD`.

**Paths:** first run `node .claude/scripts/paths.mjs` once; `<GAMES_ROOT>`, `<HUB_ROOT>`, `<ADFORGE_ROOT>` and
`<ADFORGE_PYTHON>` below and in the agents' files are its absolute paths (give them to every agent).

**Input:** an idea, or `requests/<id>.json` from AdForge (its `id` and `title` are fixed; `pitch`,
`core_action`, `win_lose`, `mode`, `session_seconds`, and the idea's own `fun`, `replay`, `idle`, `fantasy`,
`purpose` and `usp` are the game: give them all to the game designer word for word; `genre`/`look` steer the style;
`ad_slots` are the starting ad list). Without a request, pick a title and a kebab-case id. Backgrounds
are never ad slots; every ad sprite is one asset type from AdForge's catalogue (`tools/asset-types.json`) at exactly its size, and the game has themes (hub-rules §2). Every game reports its runs or levels and each player interaction with a branded piece (kit `runEnd`/`levelEnd`, `adEvent`), and shows a brand's own picture exactly (`isBrandPicture`); the AdForge check fails otherwise.

**Resume:** if the arguments end with `resume from "<step>"` (AdForge's Resume button after a build stopped), the
game folder already holds the earlier steps' work. Do not run `new-hub-game.mjs` and do not redo finished steps:
check what exists (`ls`, the brief's Style line for the card, `npm run check`), then continue from that step with
fresh agents, and report progress the same way.

**Progress:** at the start of each step run
`node .claude/scripts/studio-status.mjs <id> building --step "<step>"`; at the end `... done --json
'{"minutes": N, "style_card": "styles/<card>.md", "evidence_dir": "<GAMES_ROOT>/<id>/production/qa/evidence/<id>"}'`;
on giving up `... failed --error "<why>"`.

## Steps (agents in the same step run in parallel: one message, several Agent calls)
1. **Style and brief.** Run `node .claude/scripts/new-hub-game.mjs <id> "<Title>"` (makes
   `<GAMES_ROOT>/<id>` from the kit, `npm ci`). At the same time start `style-scout` (idea, genre,
   look, the candidate sprite keys) and `game-designer` (the request or idea, the same sprite keys,
   write to `<GAMES_ROOT>/<id>/design/game-brief.md`). When the card exists, put its path in the
   brief's Style line yourself (one Edit).
   **Idle gate (before step 2):** read the brief's `**If the player does nothing:**` section (and its
   `**How to play:**` steps). If either is missing, or an idle player would score or progress (things
   pop, clear, match or score on their own; no way to lose and no "nothing happens"), send the brief back
   to a NEW `game-designer` with exactly that problem; do not start step 2 until it is fixed (at most
   twice, then fix the design yourself in the brief and log it).
   **Reason gate (same time):** read `**Fantasy:**`, `**Purpose:**` and `**USP:**` and the theme check (hub-rules §4
   "A reason to play"). Send it back if any is missing, if the pieces and goals are a generic puzzle with the theme
   painted on (the rules would not change with other art), or if it dropped the request's own `fun` and `fantasy`.
   **Depth gate (same time):** read `**Progression:**`, `**Rewards:**` and `**Juice:**` (hub-rules §4 "Depth"). Send
   it back the same way if any is missing or thin: fewer than 30 levels (or 4 endless phases), fewer than 4 new
   elements each with the level where it arrives, no way to lose by level 3, or coins/stars that buy or unlock nothing.
2. **Foundation**, three agents: `gameplay-programmer` (rules job), `technical-artist` (art, the app
   icon `icon.png` and the manifest), `ui-programmer` (style job). Give each the game folder, the brief and the card paths.
3. **Screens**, two NEW agents (fresh context, not the ones from step 2): `gameplay-programmer` (play
   job: boot and play scenes, `session_seconds` in `data/config.json`) and `ui-programmer` (menus job:
   title, the how-to screen, game over, main.ts). Tell both the contract: scene keys `boot`, `title`,
   `howto`, `play`, `over`; `play` gets `{}` and starts `over` with `{ score, best }`; `title` starts
   `play` through the kit's `playOrHowto` (the `howto` scene before the first round; its button named
   `play`, the title's `?` named `help`); `style.ts` exports are shared.
4. **Checks:** `qa-tester`. Then YOU run `npm run check` in the game folder and look at
   `production/qa/evidence/<id>/sheet.png` and `icon-preview.png` (two images). The icon: the game's own
   hero in its palette, clear at the smallest size, no letters (the hub shows it on every card). On the sheet check: the how-to screen (2-3 one-line
   steps, each with a sprite picture, one big button); the pause overlay's Resume and Home are the SAME
   width and height (main / secondary colour) and its toggles, if any, one row of equal round buttons.
5. **One fix round, only if needed:** one NEW agent per area with an exact list (file, what is wrong,
   what right looks like). Then `npm run check` and `npm run shots`, one more look at `sheet.png`.
   Ship even if a cosmetic point remains; note it in the log. **Never ship while the `idle` step of
   `npm run check` fails** (the game scores or progresses with nobody playing): that is a design fault,
   fixed in the game (and the brief), never by weakening the bot or the check. If it still fails after
   the fix round, stop with `failed --error "idle check"`.
6. **Ship:** (refused without the game's own `icon.png`; it becomes the hub icon) `node .claude/scripts/ship-hub-game.mjs <GAMES_ROOT>/<id> "<one-line description>" --color <primary hex from the card>`.
7. **Log:** `process/<id>-log.md`: step, minutes, what happened, what went wrong. Then mark done.

## Rules for you
- Run commands with short output; prefer `npm run check` over separate commands.
- `npm run check` and `npm run shots` take minutes: run each in the foreground in ONE Bash call with a long timeout
  (600000) and `| tail -40`. Never wait with sleep or polling loops, never kill processes.
- Do not re-read files an agent wrote; trust its report and the checks, look only at `sheet.png` and `icon-preview.png`.
- If an agent stops at its turn limit, resume it with SendMessage ("continue: <what is left>").
- Never change `src/kit/`, `playwright.config.ts` or `tools/` in a game; never install packages.
