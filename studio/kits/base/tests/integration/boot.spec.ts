// Playwright: the single-file build opened from disk, driven through the kit's hook
// (window.game: scene, state, play, press, tap, tapNamed, swipe, step; ?manual=1 makes step() the only clock).
// The @boot tests are the kit's and hold for every game (boot, Back, the how-to screen). The last
// test is the demo's own round bot: a game replaces it with its own (tests/integration/<id>.spec.ts),
// which also writes production/qa/bot-score.json for the idle check. npm run smoke runs only @boot.
import { expect, test } from '@playwright/test';
import { open, startRound, stepUntil, writeBotScore } from './kit';

test('boots past loading to the first screen with no errors @boot', async ({ page }) => {
  const errors = await open(page, 'manual=1');
  await expect.poll(() => page.evaluate(() => { window.game!.step(10); return window.game!.scene; })).not.toBe('boot');
  const size = await page.locator('#game canvas').boundingBox();
  expect(size && size.width > 0 && size.height > 0).toBe(true);
  expect(errors).toEqual([]);
});

test('Back: off the home screen returns home, on the home screen leaves to the hub @boot', async ({ page }) => {
  const errors = await open(page, 'manual=1');
  await startRound(page);
  await page.evaluate(() => window.game!.back());
  if (await page.evaluate(() => window.game!.scene) === 'play') {
    // play handled Back (its pause overlay): Back again resumes; leave the round to test the home screen
    await page.evaluate(() => window.game!.back());
    await page.evaluate(() => { window.game!.play!.scene.start('title'); window.game!.step(1); });
  }
  await stepUntil(page, 'title');
  expect(await page.evaluate(() => window.game!.exited)).toBe(false);
  await page.evaluate(() => window.game!.back()); // outside the hub there is no askLeave: it leaves directly
  expect(await page.evaluate(() => window.game!.exited)).toBe(true);
  expect(errors).toEqual([]);
});

test("Back on the home screen asks with the hub's own dialog (GameHub.askLeave) @boot", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { GameHub: unknown; askedLeave: number };
    w.askedLeave = 0;
    w.GameHub = { exit() { /* the hub would close the game */ }, askLeave() { w.askedLeave++; }, on() { return Promise.resolve(); } };
  });
  const errors = await open(page, 'manual=1');
  await stepUntil(page, 'title');
  await page.evaluate(() => window.game!.back());
  expect(await page.evaluate(() => (window as unknown as { askedLeave: number }).askedLeave)).toBe(1);
  expect(await page.evaluate(() => window.game!.exited)).toBe(false);
  expect(await page.evaluate(() => window.game!.scene)).toBe('title');
  expect(errors).toEqual([]);
});

test('how to play: shows before the first round only, and from the title help button @boot', async ({ page }) => {
  const errors = await open(page, 'manual=1'); // a fresh browser context: nothing saved yet
  await stepUntil(page, 'title');
  expect(await page.evaluate(() => window.game!.named?.('help') ?? false),
    "the title needs a small '?' button named 'help' (setName('help')) that calls openHowto(this)").toBe(true);
  await page.evaluate(() => window.game!.press('Space'));
  await expect.poll(() => page.evaluate(() => { window.game!.step(10); return window.game!.scene; }),
    { message: "fresh storage: Play (Space) on the title must open the 'howto' scene first (playOrHowto)" }).toBe('howto');
  expect(await page.evaluate(() => window.game!.tapNamed?.('play') ?? false),
    "the how-to screen needs ONE big button named 'play' that calls closeHowto(this)").toBe(true);
  await stepUntil(page, 'play');

  // seen: the next start goes straight to the round
  await page.reload();
  await expect.poll(() => page.evaluate(() => typeof window.game?.step)).toBe('function');
  await stepUntil(page, 'title');
  await page.evaluate(() => window.game!.press('Space'));
  await expect.poll(() => page.evaluate(() => { window.game!.step(10); return window.game!.scene; }),
    { message: 'once closed, the how-to screen must not show again before a round' }).toBe('play');

  // still reachable from the title's help button; its button comes back to the title
  await page.reload();
  await expect.poll(() => page.evaluate(() => typeof window.game?.step)).toBe('function');
  await stepUntil(page, 'title');
  expect(await page.evaluate(() => window.game!.tapNamed!('help'))).toBe(true);
  await stepUntil(page, 'howto');
  expect(await page.evaluate(() => window.game!.tapNamed!('play'))).toBe(true);
  await stepUntil(page, 'title');
  expect(errors).toEqual([]);
});

test('demo bot: plays a whole round tapping the target, writes the bot score', async ({ page }) => {
  test.setTimeout(180_000);
  const errors = await open(page, 'manual=1');
  await startRound(page);
  // tap the target wherever it is, three times a second, until the round ends
  let frames = 0, score = 0;
  for (let guard = 0; guard < 400; guard++) {
    const r = await page.evaluate(() => {
      const g = window.game!;
      const t = (g.play as unknown as { children: { list: { texture?: { key: string }; x: number; y: number }[] } })
        .children.list.find(o => o.texture?.key === 'demo_target');
      if (t) g.tap(t.x, t.y);
      const score = (g.state as { score: number }).score;
      g.step(20);
      return { score, scene: g.scene };
    });
    score = r.score;
    frames += 21;
    if (r.scene !== 'play') break;
  }
  expect(score).toBeGreaterThan(10);
  writeBotScore({ score, seconds: frames / 60 });
  await stepUntil(page, 'over');
  expect(errors).toEqual([]);
});
