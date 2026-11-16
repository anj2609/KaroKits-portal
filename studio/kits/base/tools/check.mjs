#!/usr/bin/env node
// KIT. Every check a game must pass, in one command, with a short summary:
//   type-check, unit tests, build (dist/ for the hub), single-file build, browser tests, the idle check
//   (a round with no input must not score or progress by itself; compares with the score QA's bot wrote
//   to production/qa/bot-score.json during the browser tests), AdForge check, app icon check.
// The full output of each step goes to production/qa/check.log; the screen gets one line per step
// and, for a failed step, its last lines. Exit code 0 only when everything passed.
//   npm run check            all steps
//   npm run check -- e2e     only the steps whose name contains "e2e"
import { spawnSync } from 'node:child_process';
import { appendFileSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';

const STEPS = [
  ['types', 'npx tsc --noEmit'],
  ['unit', 'npx vitest run'],
  ['build', 'npx vite build'],
  ['single', 'npx vite build --mode single'],
  ['e2e', 'npx playwright test --reporter=line --grep-invert @idle'],
  ['idle', 'npx playwright test --reporter=line --grep @idle'],
  ['adforge', 'node tools/adforge-check.mjs .'],
  ['icon', 'node tools/icon-check.mjs .'],
];
const only = process.argv[2];
mkdirSync('production/qa', { recursive: true });
const LOG = 'production/qa/check.log';
writeFileSync(LOG, `check ${new Date().toISOString()}\n`);
let failed = 0;
for (const [name, cmd] of STEPS) {
  if (only && !name.includes(only)) continue;
  if (name === 'e2e') rmSync('production/qa/bot-score.json', { force: true }); // the bot writes it afresh
  const t = Date.now();
  const r = spawnSync(cmd, { shell: true, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  const out = `${r.stdout ?? ''}${r.stderr ?? ''}`;
  appendFileSync(LOG, `\n===== ${name}: ${cmd} (exit ${r.status})\n${out}`);
  const secs = ((Date.now() - t) / 1000).toFixed(0);
  if (r.status === 0) {
    const tail = out.trim().split('\n').filter(Boolean).pop() ?? '';
    console.log(`ok   ${name.padEnd(8)} ${secs}s  ${tail.replace(/\x1b\[[0-9;]*m/g, '').slice(0, 100)}`);
  } else {
    failed++;
    console.log(`FAIL ${name.padEnd(8)} ${secs}s`);
    console.log(out.replace(/\x1b\[[0-9;]*m/g, '').trim().split('\n').slice(-25).map(l => `     ${l}`).join('\n'));
  }
}
console.log(failed ? `\n${failed} step(s) failed; full output in ${LOG}` : `\nall checks passed (details in ${LOG})`);
process.exit(failed ? 1 : 0);
