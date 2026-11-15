// KIT CORE. The checks' hook on window.game (the shape src/hook.ts declares), so the studio's
// browser tests can drive any game the same way:
//   scene         the top running scene's key
//   state         that scene's `state` property (keep the round's public state there), or what
//                 the game registered with exposeState()
//   play          the top running scene object
//   press(code)   / hold(code, on): real key events (Phaser's keyboard and window listeners get them)
//   tap(x, y)     / swipe([[x, y], ...]): pointer events at game coordinates (0..W, 0..H)
//   back()        press Android's back button as the hub would; exited: true once the game asked to leave
//   step(n)       with ?manual=1 the loop sleeps and only step() advances it, n 60 Hz frames
//   named(name)   is a visible game object with that name (setName) in the top scene? (buttons the
//                 checks look for: the title's 'help' and 'play', the how-to screen's 'play')
//   tapNamed(name) tap the middle of that object (false when there is none)
//   measured      every levelEnd / runEnd so far ({ kind, result?, reason?, score, level? })
// Players never see any of it.
import type * as Phaser from 'phaser';
import { manual } from '../hook';
import { measured } from './adforge';
import { pressBack } from './hub';

let stateSource: (() => unknown) | null = null;

/** Optional: tell the checks where the game's state is, if not on the scene's `state`. */
export function exposeState(read: () => unknown): void { stateSource = read; }

export function installHook(g: Phaser.Game): void {
  const FRAME = 1000 / 60;
  let time = 0;
  g.events.once('ready', () => { if (manual) g.loop.sleep(); });
  const top = (): Phaser.Scene | undefined => {
    const running = g.scene.getScenes(true);
    return running[running.length - 1];
  };
  const key = (type: 'keydown' | 'keyup', code: string) => {
    const keyName = code === 'Space' ? ' ' : code.replace(/^Key/, '').replace(/^Digit/, '');
    const codes: Record<string, number> = { Space: 32, Enter: 13, Escape: 27, ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40 };
    const ev = new KeyboardEvent(type, { code, key: keyName, bubbles: true, cancelable: true });
    const kc = codes[code] ?? (code.startsWith('Key') ? code.charCodeAt(3) : 0);
    Object.defineProperty(ev, 'keyCode', { get: () => kc });
    Object.defineProperty(ev, 'which', { get: () => kc });
    window.dispatchEvent(ev);
  };
  const pointer = (type: string, x: number, y: number) => {
    const c = g.canvas, r = c.getBoundingClientRect();
    const w = g.scale.gameSize.width, h = g.scale.gameSize.height;
    const init = { clientX: r.left + (x / w) * r.width, clientY: r.top + (y / h) * r.height, bubbles: true, cancelable: true,
      pointerId: 1, pointerType: 'touch', isPrimary: true, button: 0, buttons: type.endsWith('up') ? 0 : 1 };
    c.dispatchEvent(new PointerEvent(type, init));
    const mouse = type === 'pointerdown' ? 'mousedown' : type === 'pointerup' ? 'mouseup' : 'mousemove';
    c.dispatchEvent(new MouseEvent(mouse, init)); // on the canvas: Phaser's window listener skips canvas events, its canvas listener takes them
  };
  // Continue from Phaser's own clock: timers and tweens are scheduled against it, so restarting
  // from zero would leave every delayedCall and tween waiting forever.
  const step = (n = 1) => { time = Math.max(time, g.loop.now); for (let i = 0; i < n; i++) { time += FRAME; g.step(time, FRAME); } };
  // A game object by name in the top scene, looking inside containers too; only visible, active ones.
  const named = (name: string): { x: number; y: number } | null => {
    const s = top();
    if (!s) return null;
    type Obj = Phaser.GameObjects.GameObject & { visible?: boolean; list?: Obj[]; getBounds?: () => Phaser.Geom.Rectangle };
    const walk = (list: Obj[]): Obj | undefined => {
      for (const o of list) {
        if (!o.active || o.visible === false) continue;
        if (o.name === name && o.getBounds) return o;
        if (Array.isArray(o.list)) { const f = walk(o.list); if (f) return f; }
      }
      return undefined;
    };
    const o = walk(s.children.list as Obj[]);
    if (!o?.getBounds) return null;
    const b = o.getBounds();
    return { x: b.centerX, y: b.centerY };
  };
  const hook = {
    get scene() { return top()?.scene.key ?? 'boot'; },
    get state() { return stateSource ? stateSource() : (top() as unknown as { state?: unknown } | undefined)?.state; },
    get play() { return top(); },
    press(code: string) { key('keydown', code); key('keyup', code); },
    back() { pressBack(); if (manual) step(1); },
    get exited() { return Boolean(window.__hubExited); },
    hold(code: string, on: boolean) { key(on ? 'keydown' : 'keyup', code); },
    step,
    named(name: string) { return named(name) !== null; },
    tapNamed(name: string) { const p = named(name); if (!p) return false; hook.tap(p.x, p.y); return true; },
    get measured() { return measured.slice(); },
    tap(x: number, y: number) { pointer('pointerdown', x, y); if (manual) step(1); pointer('pointerup', x, y); },
    swipe(points: [number, number][]) {
      if (!points.length) return;
      pointer('pointerdown', points[0][0], points[0][1]);
      for (const [x, y] of points.slice(1)) { pointer('pointermove', x, y); if (manual) step(1); }
      const [lx, ly] = points[points.length - 1]; pointer('pointerup', lx, ly);
    },
  };
  window.game = hook as unknown as typeof window.game;
}
