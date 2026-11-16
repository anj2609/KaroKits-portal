# Hub Studio

This folder builds casual games for the Game Hub that earn through AdForge. It holds only what those
builds need:

- `/make-game` (`.claude/skills/make-game/SKILL.md`): the whole flow, run by AdForge's
  "Build game" or by hand with an idea or `requests/<id>.json`.
- Agents in `.claude/agents/`: style-scout, game-designer, gameplay-programmer, ui-programmer,
  technical-artist, qa-tester.
- The rules every game follows: `.claude/docs/hub-rules.md`.
- `kits/base/`: the shared kit (AdForge, hub plumbing incl. Back, saving, the check hook, `npm run
  check`, `npm run shots`, the app icon tools `tools/icon_kit.py` and `tools/icon-check.mjs`). Each game is a copy of it in `D:/games/games/<id>`.
- `styles/` (one card per game's look), `requests/` (build requests from AdForge and build status),
  `process/` (build logs).
- Scripts in `.claude/scripts/`: new-hub-game, ship-hub-game, studio-status.
