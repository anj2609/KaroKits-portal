#!/usr/bin/env node
// Writes the studio's progress for one game to requests/<id>.result.json, which AdForge's
// dashboard reads. Fields merge into what is there; `at` is set each time.
//
//   node .claude/scripts/studio-status.mjs <id> <queued|building|done|failed> [--step "what is happening"]
//        [--error "why it failed"] [--json '{"minutes": 58, "style_card": "styles/x.md"}']
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const STATES = ['queued', 'building', 'done', 'failed'];
const studio = resolve(dirname(fileURLToPath(import.meta.url)), '../..');

export function writeStatus(id, state, extra = {}) {
  if (!/^[a-z][a-z0-9]*(-[a-z0-9]+)*$/.test(id)) throw new Error(`not a kebab-case game id: ${id}`);
  if (state && !STATES.includes(state)) throw new Error(`state must be one of ${STATES.join(', ')}`);
  const dir = join(studio, 'requests');
  mkdirSync(dir, { recursive: true });
  const path = join(dir, `${id}.result.json`);
  const cur = existsSync(path) ? JSON.parse(readFileSync(path, 'utf8')) : {};
  const next = { ...cur, ...extra, id, ...(state ? { state } : {}), at: new Date().toISOString() };
  if (state && state !== 'failed') delete next.error;
  if ((state === 'done' || state === 'failed') && !('step' in extra)) delete next.step;
  writeFileSync(path, JSON.stringify(next, null, 2) + '\n');
  return path;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const opt = (n) => { const i = args.indexOf(n); if (i < 0) return undefined; const v = args[i + 1]; args.splice(i, 2); return v; };
  const step = opt('--step'), error = opt('--error'), json = opt('--json');
  const [id, state] = args;
  if (!id || !state) {
    console.error('usage: node .claude/scripts/studio-status.mjs <id> <queued|building|done|failed> [--step ..] [--error ..] [--json {..}]');
    process.exit(2);
  }
  const extra = { ...(json ? JSON.parse(json) : {}), ...(step !== undefined ? { step } : {}), ...(error ? { error } : {}) };
  console.log(writeStatus(id, state, extra));
}
