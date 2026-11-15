#!/usr/bin/env node
// KIT. Screenshots of every screen of the game, plus ONE small contact sheet of all of them, which is
// the image to look at in a review (one image instead of many full-size ones).
// The game lists its screens in tools/shots.config.mjs (written once by QA):
//
//   export default [
//     { name: 'title', run: async (g) => { await g.until('title'); } },
//     { name: 'play',  run: async (g) => { await g.until('title'); await g.tap(360, 900); await g.until('play'); await g.frames(120); } },
//     { name: 'pause', run: async (g) => { ...; await g.back(); await g.settle(); } },
//   ];
//
// Each screen starts from a fresh page (?manual=1&seed=1). Helpers on g:
//   until(scene)  step until that scene is on top     frames(n)  step n frames
//   tap(x, y)     tap in game units (720 wide)         back()     Android's back button
//   press(code)   a key                                settle()   let tweens finish (they run on real time)
//   tapNamed(n)   tap the game object named n (the title's 'help', the how-to screen's 'play')
//   eval(fn)      run fn(window.game) in the page
// Output: production/qa/evidence/<game id>/<name>.png at 720x1280, and sheet.png (all, 240 px wide each).
//   npm run shots            all screens       npm run shots -- pause    only screens whose name contains "pause"
import { chromium } from '@playwright/test';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { basename, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { BROWSER_ARGS, findBrowser } from './browser.mjs';

const id = basename(process.cwd());
const OUT = `production/qa/evidence/${id}`;
const page_url = `${pathToFileURL(resolve('dist-single/index.html')).href}?manual=1&seed=1`;
if (!existsSync('dist-single/index.html')) { console.error('build first: npx vite build --mode single'); process.exit(1); }
const screens = (await import(pathToFileURL(resolve('tools/shots.config.mjs')).href)).default;
const only = process.argv[2];
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ executablePath: findBrowser(), args: BROWSER_ARGS });
const made = [];
for (const s of screens) {
  if (only && !s.name.includes(only)) continue;
  const page = await browser.newPage({ viewport: { width: 720, height: 1280 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(page_url);
  await page.waitForFunction(() => typeof window.game?.step === 'function', null, { timeout: 30000 });
  const g = {
    eval: (fn, arg) => page.evaluate(fn, arg),
    frames: (n = 60) => page.evaluate(k => window.game.step(k), n),
    until: async (scene, max = 600) => {
      for (let i = 0; i < max; i += 10) {
        if (await page.evaluate(sc => { window.game.step(10); return window.game.scene === sc; }, scene)) return;
      }
      throw new Error(`screen "${s.name}": never reached scene "${scene}"`);
    },
    tap: (x, y) => page.evaluate(([a, b]) => window.game.tap(a, b), [x, y]),
    back: () => page.evaluate(() => window.game.back()),
    press: code => page.evaluate(c => window.game.press(c), code),
    tapNamed: async name => { if (!(await page.evaluate(n => window.game.tapNamed?.(n) ?? false, name))) throw new Error(`screen "${s.name}": no game object named "${name}"`); },
    settle: async (ms = 900) => { for (let t = 0; t < ms; t += 100) { await page.waitForTimeout(100); await page.evaluate(() => window.game.step(6)); } },
  };
  try {
    await s.run(g);
    await g.settle(300);
    await page.screenshot({ path: `${OUT}/${s.name}.png` });
    made.push(s.name);
    console.log(`shot ${s.name}${errors.length ? `  (page errors: ${errors.join(' | ').slice(0, 160)})` : ''}`);
  } catch (e) {
    console.log(`FAIL ${s.name}: ${String(e.message ?? e).slice(0, 200)}`);
  }
  await page.close();
}

// The contact sheet: every screen side by side, small, labelled.
const all = screens.map(s => s.name).filter(n => existsSync(`${OUT}/${n}.png`));
const cells = all.map(n => `<figure><img src="data:image/png;base64,${readFileSync(`${OUT}/${n}.png`).toString('base64')}"><figcaption>${n}</figcaption></figure>`).join('');
const sheet = await browser.newPage({ viewport: { width: Math.min(all.length, 5) * 250 + 10, height: 600 } });
await sheet.setContent(`<style>body{margin:0;padding:5px;background:#222;display:flex;flex-wrap:wrap;gap:10px;font:13px sans-serif;color:#eee}
figure{margin:0;width:240px}img{width:240px;display:block}figcaption{padding:3px 0}</style>${cells}`);
await sheet.screenshot({ path: `${OUT}/sheet.png`, fullPage: true });
await browser.close();
console.log(`\n${made.length} screen(s) in ${OUT}; review ${OUT}/sheet.png`);
