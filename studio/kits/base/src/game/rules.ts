// The demo's rules: plain TypeScript, no Phaser, so Vitest runs them in Node. A game keeps its
// own rules here (cut a block, score a slice...) and tests them in tests/unit/.

/** Seeded random in [0, 1): gameplay never calls Math.random (mulberry32). */
export function makeRng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Seconds left of a round that started at `start` ms and lasts `seconds`. */
export function timeLeft(start: number, now: number, seconds: number): number {
  return Math.max(0, seconds - (now - start) / 1000);
}
