#!/usr/bin/env node
// /make-game step 1: a new hub game project = a copy of the kit (Phaser + TypeScript + Vite, the
// kit's AdForge/hub/save/check code, npm run check, npm run shots), named, with `npm ci` done.
//
//   node .claude/scripts/new-hub-game.mjs <game-id> ["Game Title"] [--root DIR] [--no-install]
//
// --root defaults to GAMES_ROOT (paths.mjs).
//
// <game-id> is kebab-case and is also the hub id and the AdForge app id. Refuses to overwrite.
import { cpSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execSync } from 'node:child_process';
import { GAMES_ROOT } from './paths.mjs';

const studio = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const args = process.argv.slice(2);
const flag = (n) => { const i = args.indexOf(n); if (i < 0) return undefined; const v = args[i + 1]; args.splice(i, 2); return v; };
const noInstall = args.includes('--no-install'); if (noInstall) args.splice(args.indexOf('--no-install'), 1);
const root = flag('--root') ?? GAMES_ROOT;
const [id, title = id?.split('-').map((w) => w[0].toUpperCase() + w.slice(1)).join(' ')] = args;

if (!id || !/^[a-z][a-z0-9]*(-[a-z0-9]+)*$/.test(id)) {
  console.error('usage: node .claude/scripts/new-hub-game.mjs <game-id (kebab-case)> ["Game Title"] [--root DIR] [--no-install]');
  process.exit(2);
}
const dest = join(root, id);
if (existsSync(dest)) { console.error(`refusing: ${dest} already exists`); process.exit(1); }

const kit = join(studio, 'kits/base');
const skip = new Set(['node_modules', 'dist', 'dist-single', 'test-results', 'production']);
cpSync(kit, dest, { recursive: true, filter: (src) => !skip.has(src.slice(kit.length + 1).replace(/\\/g, '/').split('/')[0]) });
for (const d of ['design', `production/qa/evidence/${id}`]) mkdirSync(join(dest, d), { recursive: true });

const pkgPath = join(dest, 'package.json');
const pkg = JSON.parse(readFileSync(pkgPath, 'utf8'));
pkg.name = id;
writeFileSync(pkgPath, JSON.stringify(pkg, null, 2) + '\n');
const mainPath = join(dest, 'src/main.ts');
writeFileSync(mainPath, readFileSync(mainPath, 'utf8').replace(/id:\s*'[^']*'/, `id: '${id}'`));
const manPath = join(dest, 'adforge/adforge-game.json');
if (existsSync(manPath)) {
  const man = JSON.parse(readFileSync(manPath, 'utf8'));
  man.name = title;
  writeFileSync(manPath, JSON.stringify(man, null, 2) + '\n');
}
writeFileSync(join(dest, 'index.html'), readFileSync(join(dest, 'index.html'), 'utf8').replace(/<title>[^<]*<\/title>/, `<title>${title}</title>`));

console.log(`created ${dest} (${title}) from the kit`);
if (!noInstall) {
  execSync('npm ci --no-audit --no-fund', { cwd: dest, stdio: 'inherit' });
  console.log('npm ci done');
}
