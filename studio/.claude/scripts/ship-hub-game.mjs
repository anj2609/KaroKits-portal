#!/usr/bin/env node
// /make-game step 7: register a finished game in AdForge, add it to the Game Hub's games.json
// (next free port, its icon.png as the hub icon) and sync the hub's packages. Refuses a game without
// its own app icon (tools/icon-check.mjs).
//
//   ADFORGE_PASSWORD=... node .claude/scripts/ship-hub-game.mjs <game dir> "<one-line description>" [--color #RRGGBB]
//
// The game id is the folder name; the title is adforge/adforge-game.json's `name`.
// Env: ADFORGE_PASSWORD (required), ADFORGE_API (default http://localhost:8000),
//      ADFORGE_ROOT (D:/AdForge), HUB_ROOT (D:/games/game-hub).
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { basename, join, resolve } from 'node:path';
import { execFileSync, execSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const args = process.argv.slice(2);
const ci = args.indexOf('--color');
const color = ci >= 0 ? args.splice(ci, 2)[1] : '#888888';
const [dirArg, description] = args;
if (!dirArg || !description) {
  console.error('usage: ADFORGE_PASSWORD=... node .claude/scripts/ship-hub-game.mjs <game dir> "<description>" [--color #RRGGBB]');
  process.exit(2);
}
const dir = resolve(dirArg);
const id = basename(dir);
if (!/^[a-z][a-z0-9]*(-[a-z0-9]+)*$/.test(id)) { console.error(`refusing: folder name "${id}" is not a kebab-case game id`); process.exit(2); }
// The hub shows icon.png on the game's cards; without it the hub falls back to the title's first letter.
// The kit's check, so games made before it existed are checked the same way.
try {
  execFileSync('node', [fileURLToPath(new URL('../../kits/base/tools/icon-check.mjs', import.meta.url)), dir], { stdio: 'inherit' });
} catch {
  console.error('refusing: the game needs its own icon.png (technical-artist, tools/icon_kit.py) before it ships');
  process.exit(1);
}
const man = JSON.parse(readFileSync(join(dir, 'adforge/adforge-game.json'), 'utf8'));
const title = man.name;
const adforge = process.env.ADFORGE_ROOT ?? 'D:/AdForge';
const hub = process.env.HUB_ROOT ?? 'D:/games/game-hub';
const password = process.env.ADFORGE_PASSWORD;
if (!password) { console.error('set ADFORGE_PASSWORD (the AdForge admin password)'); process.exit(2); }

// 1. AdForge: app + one slot per sprite, at the sprite's size.
const py = join(adforge, 'backend/.venv/Scripts/python.exe');
execFileSync(existsSync(py) ? py : 'python', [join(adforge, 'backend/scripts/register_game.py'),
  '--api', process.env.ADFORGE_API ?? 'http://localhost:8000', '--email', process.env.ADFORGE_EMAIL ?? 'admin@adforge.local', '--password', password,
  '--app-key', id, '--name', title, '--dir', join(dir, 'adforge')], { stdio: 'inherit' });

// 2. Hub: add or update the entry, next free port for a new one.
const gamesPath = join(hub, 'games.json');
const reg = JSON.parse(readFileSync(gamesPath, 'utf8'));
const existing = reg.games.find((g) => g.id === id);
const port = existing?.port ?? Math.max(47800, ...reg.games.map((g) => g.port ?? 0)) + 1;
const entry = {
  id, title, description,
  source: { path: dir.replace(/\\/g, '/') },
  build: [['npm', 'run', 'build']],
  output: 'dist', icon: 'icon.png', port, orientation: 'portrait', color,
};
if (existing) Object.assign(existing, entry); else reg.games.push(entry);
writeFileSync(gamesPath, JSON.stringify(reg, null, 2) + '\n');
console.log(`${existing ? 'updated' : 'added'} ${id} in games.json (port ${port})`);

// 3. Build + package into the hub.
// One command string (id is the folder name, checked kebab-case above): with shell:true an args
// array triggers Node's DEP0190 warning. The shell finds dart.bat on Windows.
execSync(`dart tool/sync_games.dart ${id}`, { cwd: hub, stdio: 'inherit' });
console.log(`${title} is in the hub. Rebuild/reinstall the hub app to see it on a device.`);

// 4. Tell App Factory (its dashboard reads requests/<id>.result.json) where the game now lives.
const { writeStatus } = await import(new URL('./studio-status.mjs', import.meta.url).href);
console.log(writeStatus(id, undefined, {
  game_dir: dir.replace(/\\/g, '/'),
  hub: { port, games_json: gamesPath.replace(/\\/g, '/') },
  adforge: { app_key: id, slots: man.sprites.map((s) => s.key) },
}));
