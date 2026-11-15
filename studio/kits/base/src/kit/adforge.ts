// KIT CORE. AdForge: the only way ads reach a game. In the Game Hub, window.AdForge is injected
// (AdForge's sdk/js/adforge-game.js) with this game's app ID. startAdForge() waits for it (at
// most ~1.5 s; instant from cache after the first run) and patches Phaser's loader, so every
// this.load.image(key, url) whose key has an ad loads that ad, fitted to the sprite's own size.
// Without window.AdForge (dev server, tests) it returns at once and the game uses its own art.
import * as Phaser from 'phaser';

export interface AdForgeApi {
  ready(opts?: { timeout?: number }): Promise<unknown>;
  patchPhaser(phaser: unknown): boolean;
  has(key: string): boolean;
  isBrandPicture?(key: string): boolean;
  sprite(key: string, fallback?: string): string | undefined;
  readonly state: { status: string; ads: number; swapped?: string[] };
  // Measurement (AdForge docs/analytics-spec.md). Optional: an older SDK may not have them.
  track?(name: string, props?: Record<string, string | number | boolean | null>): void;
  adEvent?(key: string, kind: string, n?: number): void;
  screen?(name: string): void;
  setPaused?(paused: boolean): void;
  exposure?(key: string, inViewFraction: number, screenShare: number, objectId?: string | number): void;
  exposureEnd?(key: string, objectId?: string | number): void;
  arm?(key: string): 'a' | 'b' | 'holdout' | null;
}

declare global {
  interface Window { AdForge?: AdForgeApi }
}

export async function startAdForge(): Promise<AdForgeApi | null> {
  const af = window.AdForge;
  if (!af) return null;
  try {
    await af.ready();
    af.patchPhaser(Phaser);
  } catch {
    // fail open: the game's own art loads
  }
  return af;
}

/** True when this sprite key is showing an ad right now (for e.g. a tiny "Ad" mark, if a game wants one). */
export const hasAd = (key: string): boolean => Boolean(window.AdForge?.has(key));

/** True when this sprite shows a brand's picture made for this very object (a brand's own lantern, balloon, bottle).
 *  The picture IS the object, so hide frames or rims the game draws IN FRONT of the sprite for readability; glows
 *  and plates BEHIND it stay. Check it when a piece spawns. */
export const isBrandPicture = (key: string): boolean => Boolean(window.AdForge?.isBrandPicture?.(key));

// ---- Measurement. AdForge measures ad sprites (impressions, viewable, in-view time), screens, pauses, errors and
// fps by itself. The game adds only these few calls. All are safe no-ops without window.AdForge and never throw.

/** What the player did to an ad sprite: 'popped', 'sliced', 'broke', 'collected', 'stacked', 'served', 'tapped',
 *  'used'. `key` is the sprite key the piece was loaded with (the whole piece's key for a part, e.g. a lantern half).
 *  Counted only when that key carries an ad; call it for every interaction, it is cheap. */
export function adEvent(key: string, kind: string, n = 1): void {
  try { window.AdForge?.adEvent?.(key, kind, n); } catch { /* measurement never breaks the game */ }
}

/** Any game event by name (level_start, level_end, run_end use the helpers below). Numbers, short strings, booleans. */
export function track(name: string, props: Record<string, string | number | boolean | null> = {}): void {
  try { window.AdForge?.track?.(name, props); } catch { /* ignore */ }
}

/** Every levelEnd / runEnd of this page, for the checks (window.game.measured): the idle check reads
 *  from it whether a round was won, lost or ended. Players never see it. */
export const measured: { kind: 'level' | 'run'; result?: string; reason?: string; score: number; level?: number }[] = [];

/** A level (numbered from 1) begins. */
export const levelStart = (level: number): void => track('level_start', { level });

/** A level ends: won, lost, or left (quit). `durMs` is the time played (paused time left out, when the game knows it). */
export function levelEnd(level: number, result: 'win' | 'lose' | 'quit', score: number, durMs: number, moves?: number): void {
  const props: Record<string, number | string> = { level, result, score, dur_ms: Math.round(durMs) };
  if (moves !== undefined) props.moves = moves;
  measured.push({ kind: 'level', result, score, level });
  track('level_end', props);
}

/** An endless game's run ends (game over). `reason` e.g. 'crash', 'missed', 'quit'. */
export function runEnd(score: number, durMs: number, reason?: string): void {
  const props: Record<string, number | string> = { score, dur_ms: Math.round(durMs) };
  if (reason) props.reason = reason;
  measured.push({ kind: 'run', reason, score });
  track('run_end', props);
}
