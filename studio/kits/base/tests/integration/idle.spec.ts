// KIT CORE. The idle check (npm run check's "idle" step, after e2e): a round of the play scene with NO
// input at all, fast-forwarded on the scene clock for 1.5x the game's session length, must not score
// or progress by itself (hub-rules §1, the brief's "If the player does nothing").
//
// Session length: data/config.json "session_seconds", else the seconds QA's bot round lasted, else 90 s
// (idle round = 1.5x that, at least 30 s, at most 300 s).
// It PASSES when no level was won (no levelEnd(.., 'win'), state.level not higher, state.won not true) and
//   - the idle round was LOST: levelEnd(.., 'lose'), or the round ended (runEnd, or the play scene left)
//     before 2/3 of the session length: the game punished doing nothing; or
//   - its score (window.game.state.score) is under 10% of QA's bot score (bot-score.json), e.g. 0 in a
//     thinking game where nothing happens while nobody plays.
// A round that runs out its timer is judged by the 10% bar only. QA's round bot writes
// production/qa/bot-score.json ({ score, seconds, levels? }, writeBotScore in ./kit); without it this fails.
import { expect, test } from '@playwright/test';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { BOT_SCORE, open, startRound } from './kit';

interface Bot { score: number; seconds?: number; levels?: number }

function sessionSeconds(bot: Bot): { seconds: number; from: string } {
  try {
    const cfg = JSON.parse(readFileSync(resolve('data/config.json'), 'utf8')) as Record<string, unknown>;
    const s = Number(cfg.session_seconds ?? cfg.sessionSeconds);
    if (s > 0) return { seconds: s, from: 'data/config.json session_seconds' };
  } catch { /* no config */ }
  if (bot.seconds && bot.seconds > 0) return { seconds: bot.seconds, from: "the bot's round" };
  return { seconds: 90, from: 'default' };
}

test('idle: a round with no input does not score or progress by itself @idle', async ({ page }) => {
  expect(existsSync(BOT_SCORE), 'production/qa/bot-score.json is missing: QA\'s round bot (tests/integration/<id>.spec.ts) must play a '
    + 'whole round properly and write its result with writeBotScore({ score, seconds, levels? }) from ./kit').toBe(true);
  const bot = JSON.parse(readFileSync(BOT_SCORE, 'utf8')) as Bot;
  expect(typeof bot.score === 'number' && (bot.score > 0 || (bot.levels ?? 0) > 0),
    'bot-score.json: the bot must score (or complete a level) for the idle comparison to mean anything').toBe(true);
  const session = sessionSeconds(bot);
  const idleSeconds = Math.min(300, Math.max(30, session.seconds * 1.5));
  test.setTimeout(120_000 + idleSeconds * 3_000);

  const errors = await open(page, 'manual=1&seed=1');
  await startRound(page); // the only input: Play, and the how-to screen's button
  const start = await page.evaluate(() => {
    const s = window.game!.state as { score?: unknown; level?: unknown } | undefined;
    return { score: s?.score, level: typeof s?.level === 'number' ? s.level : null, measured: window.game!.measured?.length ?? 0 };
  });
  expect(typeof start.score, "the play scene's public state needs a numeric `score` (window.game.state.score)").toBe('number');

  const target = Math.round(idleSeconds * 60);
  let frames = 0, score = start.score as number, level = start.level, won = false, endedAt: number | null = null;
  while (frames < target) {
    const r = await page.evaluate(n => {
      const g = window.game!;
      g.step(n);
      const s = g.scene === 'play' ? g.state as { score?: number; level?: number; won?: boolean; result?: string } : undefined;
      return { scene: g.scene, score: s?.score, level: s?.level, won: s?.won === true || s?.result === 'win' };
    }, Math.min(300, target - frames));
    frames += Math.min(300, target - frames);
    if (r.scene !== 'play') { endedAt = frames; break; }
    if (typeof r.score === 'number') score = r.score;
    if (typeof r.level === 'number') level = r.level;
    if (r.won) won = true;
  }
  const measured = (await page.evaluate(() => window.game!.measured ?? [])).slice(start.measured);
  for (const m of measured) if (m.score > score) score = m.score;
  const levelWon = won || measured.some(m => m.kind === 'level' && m.result === 'win')
    || (start.level !== null && level !== null && level > start.level);
  const runEndAt = measured.length && endedAt === null ? frames : endedAt; // ended but stayed on 'play'
  const lost = measured.some(m => m.kind === 'level' && m.result === 'lose')
    || (runEndAt !== null && runEndAt < session.seconds * 60 * (2 / 3));
  const bar = +(bot.score * 0.1).toFixed(2);
  const low = bot.score > 0 ? score < bar : score === 0;
  const pass = !levelWon && (lost || low);
  const result = {
    pass, idle_score: score, bot_score: bot.score, bar_10pct: bar, level_won: levelWon, lost,
    ended_after_s: runEndAt === null ? null : +(runEndAt / 60).toFixed(1), idle_seconds: idleSeconds,
    session_seconds: session.seconds, session_from: session.from,
  };
  writeFileSync(resolve('production/qa/idle.json'), JSON.stringify(result, null, 2));
  expect(levelWon, `idle round completed a level with nobody playing: ${JSON.stringify(result)}`).toBe(false);
  expect(pass, `a round with nobody touching the screen scored ${score} (bot ${bot.score}, must stay under ${bar}): `
    + 'the game plays itself. Fix the design (the brief\'s "If the player does nothing"), not this test. '
    + JSON.stringify(result)).toBe(true);
  expect(errors).toEqual([]);
});
