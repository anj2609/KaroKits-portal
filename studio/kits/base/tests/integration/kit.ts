// KIT CORE. Helpers every browser test can import (the kit's own tests use them too):
//   open(page, query)      open the single-file build, collect page and console errors
//   stepUntil(page, scene) run frames until that scene is on top
//   startRound(page)       from the title: Space (Play), through the how-to screen if it shows
//                          (taps its button named 'play'), until the 'play' scene runs
//   writeBotScore({ score, seconds, levels? })   QA's bot writes how well it played a round:
//                          production/qa/bot-score.json, which the idle check (@idle) compares with
// Not a test file itself (Playwright runs *.spec.ts only).
import { expect, type Page } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

export const build = (query: string): string => `${pathToFileURL(resolve('dist-single/index.html')).href}?${query}`;

/** Where QA's round bot writes its result and where the idle check reads it. */
export const BOT_SCORE = resolve('production/qa/bot-score.json');

/** Opens the build and collects every page error and console error. */
export async function open(page: Page, query: string): Promise<string[]> {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(build(query));
  await expect.poll(() => page.evaluate(() => typeof window.game?.step)).toBe('function');
  return errors;
}

/** Runs frames until the hook reports the scene (asset loading is async, so it polls). */
export async function stepUntil(page: Page, scene: string): Promise<void> {
  await expect.poll(() => page.evaluate(s => {
    for (let i = 0; i < 12 && window.game!.scene !== s; i++) window.game!.step(10);
    return window.game!.scene;
  }, scene)).toBe(scene);
}

/** From the title: presses Play (Space), goes through the how-to screen when it shows, ends in 'play'. */
export async function startRound(page: Page): Promise<void> {
  await stepUntil(page, 'title');
  await page.evaluate(() => window.game!.press('Space'));
  await expect.poll(() => page.evaluate(() => {
    for (let i = 0; i < 12 && !['howto', 'play'].includes(window.game!.scene); i++) window.game!.step(10);
    return ['howto', 'play'].includes(window.game!.scene) ? 'ok' : window.game!.scene;
  }), { message: 'Space on the title should start a round (through the how-to screen the first time)' }).toBe('ok');
  if (await page.evaluate(() => window.game!.scene) === 'howto') {
    expect(await page.evaluate(() => window.game!.tapNamed?.('play') ?? false),
      "the how-to screen needs ONE big button named 'play' (setName('play')) that calls closeHowto(this)").toBe(true);
  }
  await stepUntil(page, 'play');
}

/** QA's round bot: how it did in ONE real round, played to its end. `seconds` = scene-clock seconds
 *  the round lasted (frames stepped / 60); `levels` = levels it completed (levelled games). */
export function writeBotScore(r: { score: number; seconds: number; levels?: number }): void {
  mkdirSync(dirname(BOT_SCORE), { recursive: true });
  writeFileSync(BOT_SCORE, JSON.stringify({ ...r, written: new Date().toISOString() }, null, 2));
}
