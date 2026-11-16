#!/usr/bin/env node
// Where the studio's work lives, on any computer. AdForge sets these as environment variables for its runs
// (Build, Find ideas); without them they follow from where this studio folder is, in the usual layout:
//
//   <ADFORGE_ROOT>/studio          this studio (AdForge's repository)
//   <parent>/games/games/<id>      GAMES_ROOT: every game (the games repository, next to AdForge)
//   <parent>/games/game-hub        HUB_ROOT: the Game Hub app
//   ADFORGE_PYTHON                 AdForge's backend Python (its .venv), which has Pillow for the art scripts
//
// On the studio's Windows PC that is D:/AdForge, D:/games/games, D:/games/game-hub; on a Mac, wherever the two
// repositories were cloned side by side.
//
//   node .claude/scripts/paths.mjs        prints NAME=value, one per line (absolute, forward slashes)
//   import { GAMES_ROOT, HUB_ROOT, ADFORGE_ROOT, ADFORGE_PYTHON } from './paths.mjs'
import { existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const slash = (p) => p.replace(/\\/g, '/');
const studio = resolve(dirname(fileURLToPath(import.meta.url)), '../..');

export const ADFORGE_ROOT = slash(process.env.ADFORGE_ROOT || resolve(studio, '..'));
export const GAMES_ROOT = slash(process.env.GAMES_ROOT || resolve(ADFORGE_ROOT, '../games/games'));
export const HUB_ROOT = slash(process.env.HUB_ROOT || resolve(ADFORGE_ROOT, '../games/game-hub'));
export const ADFORGE_PYTHON = slash(process.env.ADFORGE_PYTHON || (() => {
  const venv = join(ADFORGE_ROOT, 'backend/.venv');
  const py = process.platform === 'win32' ? join(venv, 'Scripts/python.exe') : join(venv, 'bin/python');
  return existsSync(py) ? py : 'python';
})());

if (resolve(fileURLToPath(import.meta.url)) === resolve(process.argv[1] ?? '')) {
  for (const [k, v] of Object.entries({ ADFORGE_ROOT, GAMES_ROOT, HUB_ROOT, ADFORGE_PYTHON })) console.log(`${k}=${v}`);
}
