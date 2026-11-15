// KIT CORE. Saved progress and settings in localStorage. Each game has its own origin in the hub,
// so keys never collide; prefix keys with the game id anyway. Storage can be missing or full
// (private mode, quota): every call fails soft. What to save is the game's own business.

export class Store<T extends object> {
  constructor(private readonly key: string, private readonly defaults: T) {}

  load(): T {
    try {
      const raw = localStorage.getItem(this.key);
      return raw ? { ...this.defaults, ...(JSON.parse(raw) as Partial<T>) } : { ...this.defaults };
    } catch {
      return { ...this.defaults };
    }
  }

  save(value: T): void {
    try { localStorage.setItem(this.key, JSON.stringify(value)); } catch { /* storage full or blocked */ }
  }

  update(change: Partial<T>): T {
    const next = { ...this.load(), ...change };
    this.save(next);
    return next;
  }
}

/** A short buzz on phones that allow it (the game decides when, and whether the player turned it off). */
export function vibrate(ms: number | number[]): void {
  if ('vibrate' in navigator) {
    try { navigator.vibrate(ms); } catch { /* not allowed */ }
  }
}
