import { describe, expect, it } from 'vitest';
import { makeRng, timeLeft } from '../../src/game/rules';

describe('kit demo rules', () => {
  it('the seeded rng repeats for the same seed and stays in [0, 1)', () => {
    const a = makeRng(42), b = makeRng(42);
    const xs = Array.from({ length: 100 }, () => a());
    expect(xs).toEqual(Array.from({ length: 100 }, () => b()));
    expect(xs.every(x => x >= 0 && x < 1)).toBe(true);
  });
  it('counts down and stops at zero', () => {
    expect(timeLeft(0, 5000, 15)).toBe(10);
    expect(timeLeft(0, 20000, 15)).toBe(0);
  });
});
