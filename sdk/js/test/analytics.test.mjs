// Headless test of the SDK's measurement (docs/analytics-spec.md §2, §3). No dependencies:
//   node sdk/js/test/analytics.test.mjs
// Loads adforge-game.js into a fresh vm context with a stubbed window (localStorage, fetch, document, navigator) and
// a minimal Phaser-like game whose scene display list holds ad sprites, then drives polls and flushes by hand.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const SRC = readFileSync(fileURLToPath(new URL('../adforge-game.js', import.meta.url)), 'utf8');
const APP = 'test-app';
const SERVER = 'http://adforge.test';

let failures = 0;
async function test(name, fn) {
  try { await fn(); console.log('ok   ' + name); } catch (e) { failures++; console.log('FAIL ' + name + '\n     ' + (e && e.stack || e)); }
}

function fnv1a(s) {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

const creative = (id, extra = {}) => ({
  creative_id: id, version: 1, url: SERVER + '/c/' + id + '.png', sha256: (id + 'aaaaaaaaaaaaaaaa').slice(0, 16),
  format: 'png', campaign_id: 'camp-' + id, exact: false, ...extra,
});
const cacheKey = (key, c) => `adforge:${APP}:ad:${key}:${c.creative_id}:${c.version}:${String(c.sha256).slice(0, 12)}:native:s-:p-:f3`;

const PLACEMENTS = [
  { placement_id: 'p1', integration: 'sprite', asset_path: 'balloon', creative: creative('c1') },
  { placement_id: 'p2', integration: 'sprite', asset_path: 'banner',
    creative: creative('c2', { ab: { test_id: 'test-1', b: creative('c2b'), split: 0.5 } }) },
  { placement_id: 'p3', integration: 'sprite', asset_path: 'poster', creative: creative('c3', { holdout: { bc: 'bc-1', pct: 50 } }) },
];

/* A fresh page: stubs + the SDK, with the given install ID. */
function page({ install = 'install-1', child = false, fetchOk = true } = {}) {
  const storage = new Map();
  const localStorage = {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
    key: (i) => [...storage.keys()][i] ?? null,
    get length() { return storage.size; },
  };
  // A saved config and its fitted ads, so no image work is needed; the config fetch fails (offline).
  localStorage.setItem(`adforge:${APP}:config`, JSON.stringify({ schema_version: 1, config_version: 7, placements: PLACEMENTS }));
  localStorage.setItem(`adforge:${APP}:saved_at`, String(Date.now()));
  for (const p of PLACEMENTS) {
    localStorage.setItem(cacheKey(p.asset_path, p.creative), 'data:image/png;base64,' + p.creative.creative_id);
    if (p.creative.ab) localStorage.setItem(cacheKey(p.asset_path, p.creative.ab.b), 'data:image/png;base64,' + p.creative.ab.b.creative_id);
  }
  const posts = [];
  const winListeners = {}, docListeners = {};
  const ctx = {
    console, setTimeout, clearTimeout, Promise, Blob, Uint8Array, crypto: globalThis.crypto, URL,
    setInterval: () => 0, clearInterval: () => {},  // polls and flushes are driven by hand
    localStorage,
    navigator: { userAgent: 'Mozilla/5.0 (Linux; Android 14; A069 Build/UKQ1; wv) AppleWebKit/537.36', language: 'en-IN', maxTouchPoints: 5, webdriver: false,
      sendBeacon: (url, blob) => { posts.push({ url, beacon: true, blob }); return true; } },
    screen: { width: 412, height: 915 }, devicePixelRatio: 2.625,
    performance: { now: () => 840 },
    document: { hidden: false, addEventListener: (n, f) => { (docListeners[n] = docListeners[n] || []).push(f); } },
    addEventListener: (n, f) => { (winListeners[n] = winListeners[n] || []).push(f); },
    fetch: async (url, opts = {}) => {
      if (String(url).endsWith('/config')) throw new Error('offline');
      posts.push({ url, opts, body: JSON.parse(opts.body) });
      if (!ctx.__fetchOk) throw new Error('network down');
      return { ok: true, status: 202, json: async () => ({}) };
    },
    __fetchOk: fetchOk,
    __T: 1_800_000_000_000,
    ADFORGE_CONFIG: { server: SERVER, appId: APP, install, child, autoStart: false, game_version: '1.2.3', hub_version: '1.0.0' },
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext('Date.now = function () { return globalThis.__T; };', ctx);
  vm.runInContext(SRC, ctx, { filename: 'adforge-game.js' });
  const AF = ctx.AdForge;
  const fire = (n) => (winListeners[n] || []).forEach((f) => f({ target: ctx }));
  const fireDoc = (n) => (docListeners[n] || []).forEach((f) => f({}));
  const tick = (ms = 200) => { ctx.__T += ms; AF.__measure.poll(); };
  return { ctx, AF, posts, storage, fire, fireDoc, tick };
}

/* A minimal Phaser 3/4 shape: Game.prototype.step, LoaderPlugin.prototype.addFile, SceneManager.prototype.bootScene. */
function fakePhaser() {
  function LoaderPlugin() { this.files = []; }
  LoaderPlugin.prototype.addFile = function (f) { this.files.push(f); };
  function SceneManager() {}
  SceneManager.prototype.bootScene = function () {};
  function Game() {
    this.scale = { width: 1000, height: 1000 };
    this.loop = { actualFps: 60 };
    const h = {};
    this.events = { on: (n, f) => { (h[n] = h[n] || []).push(f); }, emit: (n) => (h[n] || []).forEach((f) => f()) };
    this.scene = { scenes: [] };
  }
  Game.prototype.step = function () {};
  return { Game, Loader: { LoaderPlugin }, Scenes: { SceneManager } };
}

function sprite(key, x, y, w, h) {
  return {
    texture: { key }, visible: true, alpha: 1, scrollFactorX: 1, scrollFactorY: 1, x, y, w, h,
    getTopLeft() {},
    getBounds(o) { o.x = this.x; o.y = this.y; o.width = this.w; o.height = this.h; return o; },
  };
}
function scene(list) {
  return { sys: { settings: { status: 5, visible: true, key: 'Play' }, displayList: { list },
    cameras: { main: { x: 0, y: 0, width: 1000, height: 1000, scrollX: 0, scrollY: 0, zoom: 1, originX: 0.5, originY: 0.5 } } } };
}

/* Boots a page and a game with the given display list; loads the three ad keys through the patched loader. */
async function boot(opts, list) {
  const pg = page(opts);
  await pg.AF.ready();
  const P = fakePhaser();
  pg.AF.patchPhaser(P);
  const loader = new P.Loader.LoaderPlugin();
  for (const k of ['balloon', 'banner', 'poster']) loader.addFile({ type: 'image', key: k, url: k + '.png' });
  const game = new P.Game();
  game.scene.scenes.push(scene(list));
  game.step(0, 16);  // the SDK finds the game on its first step
  pg.ctx.__T += 5000;
  pg.AF.__measure.state.lastPoll = 0;
  return { ...pg, P, loader, game };
}

const adEvents = (posts) => posts.flatMap((p) => p.body ? p.body.events : []).filter((e) => e.e === 'ad');
const sumBy = (evs, k, f) => evs.filter((e) => e.k === k).reduce((s, e) => s + e[f], 0);

await test('impression, measured, viewable after 5 polls, in-view ms', async () => {
  const b = sprite('balloon', 100, 100, 200, 200);  // 4% of the canvas, fully inside
  const pg = await boot({}, [b]);
  for (let i = 0; i < 4; i++) pg.tick();
  assert.equal(pg.AF.__measure.state.agg.balloon.vimp, 0, 'not viewable before 5 polls');
  pg.tick();
  pg.tick();
  pg.AF.__measure.flush();
  const ev = adEvents(pg.posts);
  assert.equal(sumBy(ev, 'balloon', 'imp'), 1);
  assert.equal(sumBy(ev, 'balloon', 'meas'), 1);
  assert.equal(sumBy(ev, 'balloon', 'vimp'), 1);
  assert.equal(sumBy(ev, 'balloon', 'ms'), 6 * 200);
  assert.equal(sumBy(ev, 'balloon', 'sms'), Math.round(6 * 200 * 0.04));
  const e = ev.find((x) => x.k === 'balloon');
  assert.equal(e.c, 'c1'); assert.equal(e.cp, 'camp-c1'); assert.equal(e.arm, null);
});

await test('each appearance is one impression; one viewable per impression', async () => {
  const b = sprite('balloon', 100, 100, 200, 200);
  const pg = await boot({}, [b]);
  for (let i = 0; i < 8; i++) pg.tick();
  b.visible = false; pg.tick();
  b.visible = true; for (let i = 0; i < 3; i++) pg.tick();  // second appearance, too short to be viewable
  const a = pg.AF.__measure.state.agg.balloon;
  assert.equal(a.imp, 2); assert.equal(a.vimp, 1);
});

await test('less than 50% in view: impression, no in-view time, not viewable', async () => {
  const b = sprite('balloon', -150, 100, 200, 200);  // 25% inside
  const pg = await boot({}, [b]);
  for (let i = 0; i < 10; i++) pg.tick();
  const a = pg.AF.__measure.state.agg.balloon;
  assert.equal(a.imp, 1); assert.equal(a.ms, 0); assert.equal(a.vimp, 0);
});

await test('below 1.5% of the canvas: in-view time but never viewable', async () => {
  const b = sprite('balloon', 10, 10, 100, 100);  // 1% of the canvas
  const pg = await boot({}, [b]);
  for (let i = 0; i < 10; i++) pg.tick();
  const a = pg.AF.__measure.state.agg.balloon;
  assert.equal(a.vimp, 0); assert.equal(a.ms, 2000);
});

await test('containers are walked; an invisible or transparent container hides its children', async () => {
  const inner = sprite('balloon', 100, 100, 200, 200);
  const box = { visible: true, alpha: 1, list: [inner] };
  const pg = await boot({}, [box]);
  pg.tick();
  assert.equal(pg.AF.__measure.state.agg.balloon.imp, 1);
  box.alpha = 0; pg.tick();
  box.alpha = 1; pg.tick();
  assert.equal(pg.AF.__measure.state.agg.balloon.imp, 2);
});

await test('idle (no input for 30 s), hidden page and pause are never counted', async () => {
  const b = sprite('balloon', 100, 100, 200, 200);
  const pg = await boot({}, [b]);
  pg.fire('pointerdown');
  pg.tick(); pg.tick();
  const a = () => pg.AF.__measure.state.agg.balloon;
  assert.equal(a().ms, 400);
  pg.ctx.__T += 31_000;
  pg.tick(); pg.tick(); pg.tick();
  assert.equal(a().ms, 400, 'idle polls add nothing');
  pg.fire('pointerdown');
  pg.tick();
  assert.equal(a().ms, 600, 'input resumes counting');
  pg.ctx.document.hidden = true; pg.fireDoc('visibilitychange');
  pg.tick(); pg.tick();
  pg.ctx.document.hidden = false; pg.fireDoc('visibilitychange');
  pg.game.events.emit('hub-pause'); pg.tick(); pg.tick();
  pg.game.events.emit('hub-resume');
  pg.AF.setPaused(true); pg.tick(); pg.AF.setPaused(false);
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(a() ? a().ms : 0, 0, 'flushed on hidden; nothing added while away');
  pg.AF.__measure.flush();
  await new Promise((r) => setTimeout(r, 10));
  const evs = pg.posts.flatMap((p) => p.body ? p.body.events : []);
  assert.ok(evs.some((e) => e.e === 'pause') && evs.some((e) => e.e === 'resume'));
  assert.equal(sumBy(adEvents(pg.posts), 'balloon', 'imp'), 1, 'still the same appearance after pauses');
  assert.equal(sumBy(adEvents(pg.posts), 'balloon', 'ms'), 600);
});

await test('flush payload shape, session events, interactions and game events', async () => {
  const pg = await boot({}, [sprite('balloon', 100, 100, 200, 200)]);
  pg.tick();
  pg.AF.adEvent('balloon', 'popped'); pg.AF.adEvent('balloon', 'popped', 2);
  pg.AF.adEvent('not-an-ad', 'popped');
  pg.AF.track('level_start', { level: 3 });
  pg.AF.track('level_end', { level: 3, result: 'win', score: 120, dur_ms: 30000, moves: 14, junk: { a: 1 } });
  pg.AF.screen('Play'); pg.AF.screen('Play');
  pg.ctx.__T += 31_000; pg.tick();  // perf every 30 s
  pg.AF.__measure.flush();
  assert.equal(pg.posts.length, 1);
  const { url, opts, body } = pg.posts[0];
  assert.equal(url, `${SERVER}/api/v1/runtime/${APP}/events`);
  assert.equal(opts.method, 'POST'); assert.equal(opts.keepalive, true); assert.equal(opts.headers['Content-Type'], 'text/plain');
  assert.equal(body.install, 'install-1'); assert.match(body.session, /^[0-9a-f-]{36}$/);
  assert.equal(body.sdk, '2'); assert.equal(body.game_version, '1.2.3'); assert.equal(body.hub_version, '1.0.0');
  assert.deepEqual(body.device, { os: 'android', class: 'phone', screen: '1082x2402', lang: 'en-IN', model: 'A069' });
  assert.deepEqual(body.flags, { webdriver: false, in_hub: true, child: false });
  const ev = body.events;
  assert.equal(ev[0].e, 'session_start'); assert.equal(ev[0].load_ms, 840);
  for (const e of ev) assert.equal(typeof e.t, 'number');
  const ints = ev.filter((e) => e.e === 'ad_int');
  assert.deepEqual(ints.map(({ t, ...r }) => r), [{ e: 'ad_int', k: 'balloon', c: 'c1', cp: 'camp-c1', kind: 'popped', n: 3, arm: null }]);
  assert.deepEqual(ev.find((e) => e.e === 'level_end'), { e: 'level_end', t: ev.find((e) => e.e === 'level_end').t, level: 3, result: 'win', score: 120, dur_ms: 30000, moves: 14 });
  assert.equal(ev.filter((e) => e.e === 'screen' && e.name === 'Play').length, 1);
  const perf = ev.find((e) => e.e === 'perf');
  assert.equal(perf.fps, 60); assert.equal(perf.fps_min, 60);
  const ad = ev.find((e) => e.e === 'ad');
  for (const f of ['k', 'c', 'cp', 'imp', 'vimp', 'meas', 'ms', 'sms', 'arm']) assert.ok(f in ad, 'ad has ' + f);
  // session_end on pagehide, sent with sendBeacon
  pg.fire('pagehide');
  const beacon = pg.posts.find((p) => p.beacon);
  assert.ok(beacon);
  const sent = JSON.parse(await beacon.blob.text());
  assert.equal(sent.events[sent.events.length - 1].e, 'session_end');
  assert.ok(sent.events[sent.events.length - 1].active_ms > 0);
});

await test('failed batches are kept in localStorage and retried', async () => {
  const pg = await boot({ fetchOk: false }, [sprite('balloon', 100, 100, 200, 200)]);
  pg.AF.track('run_end', { score: 9, dur_ms: 1000 });
  pg.AF.__measure.flush();
  await new Promise((r) => setTimeout(r, 10));
  const saved = JSON.parse(pg.storage.get(`adforge:${APP}:outbox`));
  assert.equal(saved.length, 1);
  assert.ok(saved[0].events.some((e) => e.e === 'run_end'));
  pg.ctx.__fetchOk = true;
  pg.AF.__measure.flush();
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(pg.storage.has(`adforge:${APP}:outbox`), false);
  assert.equal(pg.posts.filter((p) => p.body && p.body.events.some((e) => e.e === 'run_end')).length, 2);
});

await test('manual exposure API counts like auto-tracking; exposureEnd ends it', async () => {
  const pg = page();
  await pg.AF.ready();
  pg.AF.sprite('balloon', 'own.png');
  pg.AF.__measure.state.lastPoll = 0;
  for (let i = 0; i < 6; i++) { pg.AF.exposure('balloon', 1, 0.05, 'b1'); pg.AF.exposure('balloon', 1, 0.05, 'b2'); pg.tick(); }
  pg.AF.exposureEnd('balloon', 'b1');
  pg.AF.exposure('balloon', 1, 0.05, 'b2'); pg.tick();
  const a = pg.AF.__measure.state.agg.balloon;
  assert.equal(a.imp, 2); assert.equal(a.vimp, 2); assert.equal(a.ms, 6 * 200 * 2 + 200); assert.equal(a.mx, 2);
});

await test('arm assignment: deterministic, holdout keeps the game picture but is measured', async () => {
  // Find installs that land in each arm by the spec's rule, then check the SDK agrees.
  const holdoutOf = (inst) => fnv1a(inst + 'bc-1') / 2 ** 32 < 0.5;
  const abOf = (inst) => (fnv1a(inst + 'test-1') / 2 ** 32 < 0.5 ? 'b' : 'a');
  let hInst = null, aInst = null, bInst = null;
  for (let i = 0; i < 200 && !(hInst && aInst && bInst); i++) {
    const inst = 'inst-' + i;
    if (holdoutOf(inst)) hInst = hInst || inst;
    if (abOf(inst) === 'a') aInst = aInst || inst; else bInst = bInst || inst;
  }
  for (const inst of [hInst, aInst, bInst]) {
    const one = await boot({ install: inst }, [sprite('poster', 0, 0, 500, 500)]);
    const two = await boot({ install: inst }, []);
    assert.equal(one.AF.arm('banner'), abOf(inst)); assert.equal(two.AF.arm('banner'), abOf(inst), 'same install, same arm');
    assert.equal(one.AF.arm('poster'), holdoutOf(inst) ? 'holdout' : 'a');
    assert.equal(one.AF.arm('balloon'), null);
    const banner = one.loader.files.find((f) => f.key === 'banner');
    assert.equal(banner.url, 'data:image/png;base64,' + (abOf(inst) === 'b' ? 'c2b' : 'c2'), 'picture B for arm b');
    const poster = one.loader.files.find((f) => f.key === 'poster');
    if (holdoutOf(inst)) {
      assert.equal(poster.url, 'poster.png', 'holdout: the game\'s own picture');
      assert.equal(one.AF.has('poster'), false);
    } else assert.match(poster.url, /^data:/);
    for (let i = 0; i < 6; i++) one.tick();
    one.AF.__measure.flush();
    const ev = adEvents(one.posts).find((e) => e.k === 'poster');
    assert.equal(ev.vimp, 1); assert.equal(ev.arm, holdoutOf(inst) ? 'holdout' : 'a'); assert.equal(ev.c, 'c3');
  }
  const kid = await boot({ install: 'whatever', child: true }, []);
  assert.equal(kid.AF.arm('poster'), 'a'); assert.equal(kid.AF.arm('banner'), 'a');
  kid.AF.track('level_start', { level: 1 }); kid.AF.__measure.flush();
  assert.equal(kid.posts[0].body.install, null); assert.equal(kid.posts[0].body.flags.child, true);
});

await test('a throwing game object never breaks the poll', async () => {
  const bad = sprite('balloon', 0, 0, 100, 100);
  bad.getBounds = () => { throw new Error('boom'); };
  const good = sprite('balloon', 200, 200, 200, 200);
  const pg = await boot({}, [bad, good]);
  pg.tick();
  assert.equal(pg.AF.__measure.state.agg.balloon.imp, 1);
});

console.log(failures ? `\n${failures} failing` : '\nall passed');
process.exit(failures ? 1 : 0);
