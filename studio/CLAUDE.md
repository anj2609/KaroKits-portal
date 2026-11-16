# Hub Studio

This folder builds casual games for the Game Hub that earn through AdForge. It holds only what those
builds need:

- `/make-game` (`.claude/skills/make-game/SKILL.md`): the whole flow, run by AdForge's
  "Build game" or by hand with an idea or `requests/<id>.json`.
- Agents in `.claude/agents/`: style-scout, game-designer, gameplay-programmer, ui-programmer,
  technical-artist, qa-tester.
- The rules every game follows: `.claude/docs/hub-rules.md`.
- `kits/base/`: the shared kit (AdForge, hub plumbing incl. Back, saving, the check hook, `npm run
  check`, `npm run shots`, the app icon tools `tools/icon_kit.py` and `tools/icon-check.mjs`). Each game is a copy of it in `<GAMES_ROOT>/<id>`.
- `styles/` (one card per game's look), `requests/` (build requests from AdForge and build status),
  `process/` (build logs).
- Scripts in `.claude/scripts/`: new-hub-game, ship-hub-game, studio-status, paths.

**Paths, on any computer:** `<ADFORGE_ROOT>` (AdForge), `<GAMES_ROOT>` (the games), `<HUB_ROOT>` (the Game Hub) and
`<ADFORGE_PYTHON>` (AdForge's Python, with Pillow) in these files are what `node .claude/scripts/paths.mjs` prints.
AdForge also sets them as environment variables for its runs. On the studio PC they are `D:/AdForge`,
`D:/games/games`, `D:/games/game-hub`; elsewhere, wherever the AdForge and games repositories sit side by side.
Use the printed absolute paths, and give them to agents.
