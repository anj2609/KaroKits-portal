# The Studio: game builds and the factory floor

"Build this" on an idea makes the game with the studio's agents (`D:\AdForge\studio`, skill `/make-game`) and ships it to
the Game Hub. AdForge starts the build, and the Studio page shows it as a factory floor. Improving a game after it
ships (feedback, fixes, rebuilds) happens in a Claude chat, not on the web.

Owners:
- **server** (`backend/app/services/studio/`, `backend/app/routers/studio.py`): starting a build, its state, the floor;
- **studio** (`D:\AdForge\studio`): `/make-game` and its agents (unchanged by AdForge);
- **dashboard**: the Studio page (`app/(app)/studio/`, `components/studio/floor.ts`) and "Build this" on the idea card.

## 1. Starting a build
`POST /api/v1/admin/studio/builds {idea_id}` (admin). It refuses when:
- the idea did not pass every check (unless it is your own idea);
- another build is still running (409, one at a time);
- `games_root/<game_id>` already exists, or the idea has no catalogue ad objects (409).

Otherwise:
1. The idea's valid **new objects** (ideas-spec §6) join the catalogue (`asset_kinds`). The studio kit's copy,
   `kits/base/tools/asset-types.json`, is rewritten from the database, so the game's AdForge check knows them.
2. The game request `requests/<game_id>.json` is written: the same shape App Factory wrote. A queued
   `<game_id>.result.json` is written next to it.
3. The idea is marked picked.
4. The build starts in the studio folder, in the background:
   `claude -p "/make-game requests/<game_id>.json" --permission-mode auto --output-format stream-json --verbose --model <studio_model> --add-dir <games> --add-dir <AdForge>`.
   - The environment carries `ADFORGE_EMAIL` / `ADFORGE_PASSWORD` (the admin login) and `ADFORGE_API`, so the ship step registers the game without asking.
   - Its log is `process/<game_id>-<build>.claude.log` in the studio.

`POST /studio/builds/{id}/stop` (admin) stops the whole process tree. A build moves through `queued`, `building`,
`done`, `failed` and `stopped`. When its process ends, the studio's own result file decides: `done`, or `failed`
with the reason.

`scripts/studio.py import <game_id> <log>` records a build made earlier (for example by App Factory) so it shows on
the floor.

## 2. Reading
- `GET /studio/builds`: the latest first.
- `GET /studio/builds/{id}`: the build, plus `rooms` and `claude` (minutes, cost, the lead's current step).

## 3. The floor (`services/studio/floor.py`)
There are seven rooms in build order, one per studio agent; the Ship room is the lead's own ship script.

| Room | Agent |
|---|---|
| Scout | style-scout |
| Designer | game-designer |
| Gameplay | gameplay-programmer |
| Artist | technical-artist |
| UI | ui-programmer |
| QA | qa-tester |
| Ship | the lead's ship script |

Each room is `waiting`, `working`, `done` or `failed`, read only from the stream-json log:
- **Agent events:** `Agent` tool calls and `task_started` / `task_progress` / `task_notification` system events.
- **Files written:** an agent's own tool calls carry its id as `parent_tool_use_id`.
- **The lead's own commands:** `npm run check` and `ship-hub-game.mjs`.

Each room has one short line (at most 44 characters):
- **Working:** the agent's latest progress note.
- **Done:** what it made: "style card written", "game brief written", "N files written", "N pictures drawn" (sprites in the game folder), "checks passed", "in the hub".

When the build has ended, a room still marked working is closed: done if the build shipped, else stopped. Parsed
logs are cached by size and time, so polling stays cheap.

## 4. The page
The page is black and full-bleed, with only the rooms and their robots:
- **Top bar:** a build picker, the build's status and Stop.
- **Room states:** a working room has a warm outline, a WORKING tag and a moving robot; a waiting room's robot is asleep and dimmed; a failed room has a red outline and a STOPPED tag.
- **Refresh:** the page reloads the build every 3 s while it runs.

The Ideas page (the Idea Lab) uses the same drawing with five rooms for a research run:
- **Collect** and **Checks** are code, drawn as machines.
- **Mechanics** and **Ideas** are the research agent, drawn as robots.
- **Top 5** has a scoreboard and podium.
