/* AdForge for HTML5 games (Phaser and anything else that loads sprites by name).
 *
 * A game lists its ad-able sprites in adforge-game.json; AdForge turns each into a "sprite" slot. Here, before the game
 * loads its sprites, we ask AdForge which of them carry an ad, download those ads, fit each one into its sprite's size
 * (keeping the ad's shape, transparent around it) and hand the game the ad instead of its own picture.
 *
 *   window.ADFORGE_CONFIG = { server: "https://ads.example.com", appId: "brick-breaker" };   // the hub sets this
 *   await AdForge.ready();              // at most `timeout` ms (default 1500); never rejects
 *   AdForge.patchPhaser(Phaser);        // every this.load.image(key, url) now gets the ad for `key`, if it has one
 *   // or, by hand:  url = AdForge.sprite("paddle", defaultUrl)
 *
 * Rules this file keeps:
 *  - FAIL OPEN. No config, no network, a bad answer, a bad image: the game runs with its own pictures, as if AdForge
 *    did not exist. Nothing here throws into the game.
 *  - Swaps happen when the game loads (start, restart, new level that reloads). Never mid-frame.
 *  - Only ads whose bytes match the sha256 AdForge announced are shown. Last good config and fitted ads are kept in
 *    localStorage, so the next start shows them at once; a config older than max_stale_seconds shows nothing.
 *  - Measurement (docs/analytics-spec.md §2): first-party only, to {server}/api/v1/runtime/{appId}/events. A random
 *    install ID (the hub's, or one kept in localStorage; none for child-directed games), a per-launch session ID, coarse
 *    device facts and game events. No personal data, no advertising IDs. Measurement never throws into the game.
 *
 *   AdForge.track(name, props)  AdForge.adEvent(key, kind, n)  AdForge.screen(name)  AdForge.setPaused(bool)
 *   AdForge.exposure(key, inViewFraction, screenShare, objectId?)  AdForge.exposureEnd(key, objectId?)  AdForge.arm(key) */
(function (global) {
  'use strict';
  if (global.AdForge) return;

  var exact = {};          // sprite key -> true when its ad is a brand picture made for that object
  var MAX_SIDE = 1024;     // longest side of a fitted ad, in pixels
  var FIRST_START_TIMEOUT = 8000;  // ready() on a first start (nothing saved yet) waits up to this long for the ads
  var cfg = null;          // { server, appId, timeout }
  var sprites = {};        // sprite key -> fitted ad (data: URL), for the current config
  var state = { status: 'idle', configVersion: null, adsEnabled: false, error: null, placements: 0, ads: 0, swapped: [] };
  var readyPromise = null;
  var log = [];

  function note(msg) {
    log.push(new Date().toISOString().slice(11, 19) + ' ' + msg);
    if (log.length > 60) log.shift();
    if (cfg && cfg.verbose) try { console.log('[AdForge] ' + msg); } catch (e) { /* ignore */ }
  }

  function store() { try { return global.localStorage; } catch (e) { return null; } }
  function sget(k) { var s = store(); try { return s ? s.getItem(k) : null; } catch (e) { return null; } }
  function sset(k, v) { var s = store(); try { if (s) s.setItem(k, v); return true; } catch (e) { return false; } }
  function sdel(k) { var s = store(); try { if (s) s.removeItem(k); } catch (e) { /* ignore */ } }
  function prefix() { return 'adforge:' + cfg.appId + ':'; }

  function configure(c) {
    c = c || global.ADFORGE_CONFIG || {};
    if (!c.server || !c.appId) { cfg = null; return false; }
    cfg = { server: String(c.server).replace(/\/+$/, ''), appId: String(c.appId), timeout: c.timeout || 1500, verbose: !!c.verbose,
      install: c.install ? String(c.install) : null, child: !!c.child,
      game_version: c.game_version != null ? String(c.game_version) : null, hub_version: c.hub_version != null ? String(c.hub_version) : null };
    return true;
  }

  function withTimeout(promise, ms) {
    return new Promise(function (resolve) {
      var done = false;
      var t = setTimeout(function () { if (!done) { done = true; resolve({ timedOut: true }); } }, ms);
      promise.then(function (v) { if (!done) { done = true; clearTimeout(t); resolve(v); } },
                   function (e) { if (!done) { done = true; clearTimeout(t); resolve({ error: e }); } });
    });
  }

  async function fetchConfig() {
    var etag = sget(prefix() + 'etag');
    var headers = { Accept: 'application/json' };
    if (etag && sget(prefix() + 'config')) headers['If-None-Match'] = etag;
    var res = await fetch(cfg.server + '/api/v1/runtime/' + encodeURIComponent(cfg.appId) + '/config', { headers: headers, cache: 'no-store' });
    if (res.status === 304) return { unchanged: true };
    if (res.status === 404) return { unknownApp: true };
    if (!res.ok) throw new Error('AdForge answered ' + res.status);
    var body = await res.json();
    if (!body || body.schema_version !== 1 || !Array.isArray(body.placements)) throw new Error('unexpected config');
    sset(prefix() + 'config', JSON.stringify(body));
    sset(prefix() + 'saved_at', String(Date.now()));
    var tag = res.headers.get('ETag');
    if (tag) sset(prefix() + 'etag', tag); else sdel(prefix() + 'etag');
    return { config: body };
  }

  function storedConfig() {
    try { return JSON.parse(sget(prefix() + 'config') || 'null'); } catch (e) { return null; }
  }

  function clearAll() {
    var s = store(); if (!s) return;
    var drop = [];
    for (var i = 0; i < s.length; i++) { var k = s.key(i); if (k && k.indexOf(prefix()) === 0) drop.push(k); }
    drop.forEach(sdel);
  }

  async function sha256Hex(buf) {
    if (!global.crypto || !global.crypto.subtle) return null;  // not a secure context: can't check, so don't show
    var d = await global.crypto.subtle.digest('SHA-256', buf);
    return Array.prototype.map.call(new Uint8Array(d), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }

  function loadImage(url) {
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () { resolve(img); };
      img.onerror = function () { reject(new Error('image decode failed')); };
      img.src = url;
    });
  }

  /* The most common solid colour of an ad (its brand colour, usually), from a small copy of it. */
  function mainColour(img) {
    var c = document.createElement('canvas');
    c.width = 32; c.height = 32;
    var x = c.getContext('2d');
    x.drawImage(img, 0, 0, 32, 32);
    var d = x.getImageData(0, 0, 32, 32).data, count = {}, best = null, n = 0;
    for (var i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 200) continue;
      var key = (d[i] >> 4) + ',' + (d[i + 1] >> 4) + ',' + (d[i + 2] >> 4);
      count[key] = (count[key] || 0) + 1;
      if (count[key] > n) { n = count[key]; best = key; }
    }
    if (!best) return '#ffffff';
    var p = best.split(',').map(function (v) { return Number(v) * 16 + 8; });
    return 'rgb(' + p[0] + ',' + p[1] + ',' + p[2] + ')';
  }

  /* The game's own picture of the sprite, used as the ad's outline: only when it really has a shape (transparent
     around it, like a balloon, a lantern or a candy). A rectangle (banner, poster) gives null: the ad stays a rectangle. */
  async function shapeOf(url) {
    if (!url) return null;
    var res = await fetch(url, { cache: 'force-cache' });
    if (!res.ok) return null;
    var blobUrl = URL.createObjectURL(await res.blob());
    try {
      var img = await loadImage(blobUrl);
      var probe = document.createElement('canvas');
      probe.width = 48; probe.height = 48;
      var pc = probe.getContext('2d');
      pc.drawImage(img, 0, 0, 48, 48);
      var a = pc.getImageData(0, 0, 48, 48).data, clear = 0;
      for (var i = 3; i < a.length; i += 4) if (a[i] < 200) clear++;
      return clear > 48 * 48 * 0.04 ? img : null;  // at least 4% see-through: it has an outline worth following
    } finally {
      URL.revokeObjectURL(blobUrl);
    }
  }

  /* The ad, fitted to the sprite's own size, so a game that scales its sprites by their texture size draws the ad
     exactly where and as big as its own sprite.
     - A sprite with a shape (see shapeOf): the ad fills it (cover) and is cut to its outline, so it takes the
       sprite's shape and acts like it: a round balloon gets a round ad, each half of a sliced lantern its half.
     - A rectangular sprite: the whole ad fits inside (contain), transparent around it if its shape differs.
     - A brand-kit picture made for the slot's asset type (creative.exact): drawn as it is, in the sprite's size and
       kept in proportion, never filled or cut; only a PART of a piece (a lantern half: part set) cuts the whole
       piece's picture to the part's outline, so the brand's lantern splits exactly with the game's halves. */
  async function fitted(creative, size, shapeUrl, part) {
    var res = await fetch(creative.url, { cache: 'no-store' });
    if (!res.ok) throw new Error('ad download ' + res.status);
    var buf = await res.arrayBuffer();
    var hex = await sha256Hex(buf);
    if (hex !== creative.sha256) throw new Error('ad failed its integrity check');
    var blobUrl = URL.createObjectURL(new Blob([buf], { type: 'image/' + (creative.format || 'png') }));
    try {
      var img = await loadImage(blobUrl);
      var shape = null;
      var exact = !!creative.exact;
      if (!exact || part) {
        try { shape = await shapeOf(shapeUrl); } catch (e) { note('shape for ad skipped: ' + e.message); }
      }
      var w = (size && size[0]) || img.naturalWidth, h = (size && size[1]) || img.naturalHeight;
      // Same shape as the sprite, but never huge: a 3800 px source sprite would make a multi-MB image to keep in
      // localStorage. Games that size sprites by texture size draw at most this big anyway.
      var cap = MAX_SIDE / Math.max(w, h);
      if (cap < 1) { w = Math.round(w * cap); h = Math.round(h * cap); }
      var canvas = document.createElement('canvas');
      canvas.width = w; canvas.height = h;
      var ctx = canvas.getContext('2d');
      ctx.imageSmoothingQuality = 'high';
      // A cut-out ad (a product on a transparent background) in a shaped sprite: fill the whole shape with the ad's
      // main colour first and put the product inside, so the shape reads as the sprite (a red lantern carrying the
      // can) instead of a clipped product. An opaque ad simply fills the shape.
      var cutOut = !exact && shape && creative.has_transparency;
      if (cutOut) {
        ctx.fillStyle = mainColour(img);
        ctx.fillRect(0, 0, w, h);
      }
      var k = exact ? Math.min(w / img.naturalWidth, h / img.naturalHeight)
        : shape && !cutOut ? Math.max(w / img.naturalWidth, h / img.naturalHeight) : Math.min(w / img.naturalWidth, h / img.naturalHeight);
      if (cutOut) k *= 0.82;
      var dw = img.naturalWidth * k, dh = img.naturalHeight * k;
      ctx.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
      if (shape) {
        ctx.globalCompositeOperation = 'destination-in';  // keep the ad only where the sprite itself is drawn
        ctx.drawImage(shape, 0, 0, w, h);
        ctx.globalCompositeOperation = 'source-over';
      }
      return canvas.toDataURL('image/png');
    } finally {
      URL.revokeObjectURL(blobUrl);
    }
  }

  function cacheKeyFor(p, creative) {
    var c = creative || p.creative;
    return prefix() + 'ad:' + p.asset_path + ':' + c.creative_id + ':' + c.version + ':' + String(c.sha256).slice(0, 12) +
      ':' + (p.sprite_size ? p.sprite_size.join('x') : 'native') + ':s' + (p.shape_url ? String(p.shape_url).slice(-24) : '-') + ':p' + (p.part || '-') + ':f3';  // f3: exact brand pictures (bump when fitting changes)
  }

  function stillValid(c) {
    return !c.valid_until || Date.parse(c.valid_until) > Date.now();
  }

  /* Builds `sprites` from a config: cached fitted ads first, downloading what's missing. Prunes everything else. */
  async function apply(config, savedAt) {
    sprites = {};
    exact = {};
    adKeys = Object.create(null);
    state.configVersion = config.config_version;
    state.adsEnabled = config.ads_enabled !== false;
    var stale = config.max_stale_seconds && savedAt && (Date.now() - savedAt) / 1000 > config.max_stale_seconds;
    var wanted = (!state.adsEnabled || stale) ? [] : config.placements.filter(function (p) {
      return p.integration === 'sprite' && p.asset_path && p.creative && p.creative.url && p.creative.sha256 && stillValid(p.creative);
    });
    state.placements = config.placements.filter(function (p) { return p.integration === 'sprite'; }).length;
    if (stale) note('config is older than max_stale_seconds: showing no ads');
    var keep = {};
    await Promise.all(wanted.map(async function (p) {
      // A/B picture test and holdout (spec §3): the arm picks picture B, or no ad at all (the game's own picture),
      // and is reported with every measurement of this key.
      var arm = null;
      try { arm = armFor(p.creative); } catch (e) { arm = null; }
      var cr = p.creative;
      if (arm === 'b') {
        cr = p.creative.ab.b;
        if (!stillValid(cr)) return;
      }
      var meta = { c: cr.creative_id || null, cp: cr.campaign_id || null, arm: arm, live: false };
      if (arm === 'holdout') { adKeys[p.asset_path] = meta; return; }
      var ck = cacheKeyFor(p, cr);
      keep[ck] = true;
      var url = sget(ck);
      if (!url) {
        try {
          url = await fitted(cr, p.sprite_size, p.shape_url, p.part);
          if (!sset(ck, url)) note('could not cache the ad for ' + p.asset_path + ' (storage full?)');
        } catch (e) {
          note('ad for ' + p.asset_path + ' skipped: ' + e.message);
          return;
        }
      }
      sprites[p.asset_path] = url;
      adKeys[p.asset_path] = meta;
      if (cr.exact) exact[p.asset_path] = true;
    }));
    var s = store();
    if (s) {
      var drop = [];
      for (var i = 0; i < s.length; i++) {
        var k = s.key(i);
        if (k && k.indexOf(prefix() + 'ad:') === 0 && !keep[k]) drop.push(k);
      }
      drop.forEach(sdel);
    }
    state.ads = Object.keys(sprites).length;
    note('config v' + config.config_version + ': ' + state.ads + ' ad(s) on ' + state.placements + ' sprite slot(s)' + (state.adsEnabled ? '' : ' (ads stopped)'));
  }

  async function run() {
    if (!configure(cfg || undefined)) { state.status = 'off'; note('no ADFORGE_CONFIG: AdForge is off'); return; }
    state.status = 'loading';
    var fresh = null;
    try {
      var r = await fetchConfig();
      if (r.unknownApp) { clearAll(); sprites = {}; state.status = 'unknown_app'; note('AdForge does not know ' + cfg.appId); return; }
      fresh = r.config || null;
      state.status = 'online';
    } catch (e) {
      state.status = 'offline'; state.error = String(e && e.message || e);
      note('could not reach AdForge (' + state.error + '): using the last known ads');
    }
    var config = fresh || storedConfig();
    if (!config) { note('no config yet: showing the game\'s own sprites'); return; }
    await apply(config, Number(sget(prefix() + 'saved_at')) || Date.now());
  }

  function ready(opts) {
    if (opts && (opts.server || opts.appId)) configure(Object.assign({}, global.ADFORGE_CONFIG || {}, opts));
    var timeout = (opts && opts.timeout) || (cfg && cfg.timeout) || (global.ADFORGE_CONFIG && global.ADFORGE_CONFIG.timeout) || 1500;
    // The very first start has nothing saved, so a short wait would always start the game without its ads (they would
    // only show from the second start): wait longer once, while the first ads download. Later starts use the saved ones.
    var first = false;
    try { first = configure(cfg || undefined) && !storedConfig(); } catch (e) { /* no storage: keep the short wait */ }
    if (first) timeout = Math.max(timeout, FIRST_START_TIMEOUT);
    if (!readyPromise) {
      try { if (cfg || configure()) startAnalytics(); } catch (e) { /* measurement never blocks the game */ }
      readyPromise = run().catch(function (e) { note('error: ' + e); });
    }
    return withTimeout(readyPromise, timeout).then(function (r) {
      if (r && r.timedOut) note('still loading after ' + timeout + ' ms: starting with what is ready');
      try { readySoon(); } catch (e) { /* ignore */ }
      return api;
    });
  }

  /* The ad for this sprite (a data: URL), or the game's own `fallback`. */
  function sprite(key, fallback) {
    markLive(key);
    return Object.prototype.hasOwnProperty.call(sprites, key) ? sprites[key] : fallback;
  }

  /* Phaser 3: every file a scene loads goes through LoaderPlugin.prototype.addFile (this.load.image(...) is installed
     per loader instance, so it can't be patched on the prototype). Image files whose key has an ad get the ad's URL
     before they are fetched. Safe to call twice. */
  function patchPhaser(Phaser) {
    var P = Phaser || global.Phaser;
    try { hookPhaserGame(P); } catch (e) { /* measurement is optional */ }
    var proto = P && P.Loader && P.Loader.LoaderPlugin && P.Loader.LoaderPlugin.prototype;
    if (!proto || !proto.addFile || proto.addFile.__adforge) return false;
    var original = proto.addFile;
    var swap = function (f) {
      try {
        // Measured only when the FIRST load of this key happened with the ad known (a late config leaves the game's own
        // texture in place, and a reload of an existing key keeps the first texture).
        if (f && f.type === 'image' && typeof f.key === 'string' && !loadedOnce[f.key]) { loadedOnce[f.key] = true; markLive(f.key); }
        if (f && f.type === 'image' && typeof f.key === 'string' && Object.prototype.hasOwnProperty.call(sprites, f.key)) {
          f.url = sprites[f.key];
          if (state.swapped.indexOf(f.key) < 0) state.swapped.push(f.key);
          // A data: URL is decoded by an <img>, not fetched. Phaser picks that path when the file is created (from
          // its original URL), so switch it here the same way ImageFile's constructor would have.
          if ('base64' in f) f.base64 = true;
          if (typeof f.loadImage === 'function' && typeof f.onProcessImage === 'function') {
            f.useImageElementLoad = true;
            f.load = f.loadImage;
            f.onProcess = f.onProcessImage;
          }
        }
      } catch (e) { /* fail open */ }
    };
    var patched = function (file) {
      if (Array.isArray(file)) file.forEach(swap); else swap(file);
      return original.apply(this, arguments);
    };
    patched.__adforge = true;
    proto.addFile = patched;
    return true;
  }

  /* ======================= Measurement (docs/analytics-spec.md §2, §3) =======================
     Every entry point is wrapped in try/catch; per-poll work is a walk over the running scenes' display lists with no
     allocation per object (one record object per ad sprite object, created when it first shows). */
  var POLL_MS = 200, FLUSH_MS = 15000, PERF_MS = 30000, IDLE_MS = 30000, START_FALLBACK_MS = 3000;
  var VIEW_FRAC = 0.5, VIEW_SHARE = 0.015, VIEW_POLLS = 5;
  var MAX_BATCH = 200, OUTBOX_CAP = 2000, MAX_ERROR_KINDS = 20, MAX_STR = 120;
  var adKeys = Object.create(null);      // sprite key -> { c, cp, arm, live } for keys showing an ad, and holdout keys
  var loadedOnce = Object.create(null);  // sprite keys Phaser's loader has seen
  var A = {
    on: false, install: null, session: null, device: null, pageStart: 0,
    started: false, ended: false, queue: [], outbox: [], sending: false, inflight: null,
    agg: Object.create(null), ints: Object.create(null), errs: Object.create(null), errKinds: 0,
    games: [], manual: Object.create(null), poll: 0, lastPoll: 0,
    hidden: false, hubPaused: false, gamePaused: false, away: false, idle: false, lastInput: 0,
    activeMs: 0, fpsSum: 0, fpsN: 0, fpsMin: 0, lastPerf: 0, lastScreen: null, hubHooked: false,
  };
  var V = { W: 0, H: 0, x0: 0, y0: 0, x1: 0, y1: 0, cam: null, dt: 0 };  // the scene being walked
  var BOUNDS = { x: 0, y: 0, width: 0, height: 0 };                      // reused by getBounds

  function now() { return Date.now(); }
  function perfNow() { try { return global.performance && global.performance.now ? global.performance.now() : 0; } catch (e) { return 0; } }

  function fnv1a(s) {
    var h = 0x811c9dc5;
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }

  function uuid() {
    var c = global.crypto, b = [], i;
    try { if (c && typeof c.randomUUID === 'function') return c.randomUUID(); } catch (e) { /* fall through */ }
    try {
      var u = new Uint8Array(16); c.getRandomValues(u);
      for (i = 0; i < 16; i++) b.push(u[i]);
    } catch (e) { b = []; for (i = 0; i < 16; i++) b.push(Math.floor(Math.random() * 256)); }
    b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
    var h = '';
    for (i = 0; i < 16; i++) { h += (b[i] + 0x100).toString(16).slice(1); if (i === 3 || i === 5 || i === 7 || i === 9) h += '-'; }
    return h;
  }

  /* The hub's install ID; else one kept in localStorage; none for child-directed games. */
  function installId() {
    if (!cfg || cfg.child) return null;
    if (cfg.install) return cfg.install;
    var id = sget('adforge:install');
    if (!id) { id = uuid(); sset('adforge:install', id); }
    return id;
  }

  /* §3: holdout first (inside pct: the game's own picture, still measured), then the picture test (split = share of B).
     Deterministic per install. No install (child-directed) -> always 'a'. Neither test nor holdout -> null. */
  function armFor(cr) {
    if (!cr || (!cr.ab && !cr.holdout)) return null;
    var inst = A.install;
    if (!inst) return 'a';
    var ho = cr.holdout;
    if (ho && ho.bc && Number(ho.pct) > 0 && fnv1a(inst + ho.bc) / 4294967296 < Number(ho.pct) / 100) return 'holdout';
    var ab = cr.ab;
    if (ab && ab.b && ab.b.url && ab.b.sha256) {
      var split = ab.split == null ? 0.5 : Number(ab.split);
      return fnv1a(inst + String(ab.test_id || '')) / 4294967296 < split ? 'b' : 'a';
    }
    return 'a';
  }

  function markLive(key) { var m = adKeys[key]; if (m) m.live = true; }

  function deviceInfo() {
    var n = global.navigator || {}, ua = String(n.userAgent || ''), s = global.screen || {}, dpr = global.devicePixelRatio || 1;
    var os = /Android/i.test(ua) ? 'android' : /iPhone|iPad|iPod/i.test(ua) ? 'ios' : /Windows/i.test(ua) ? 'windows'
      : /Mac OS X/i.test(ua) ? 'mac' : /Linux/i.test(ua) ? 'linux' : 'other';
    var w = Number(s.width) || 0, h = Number(s.height) || 0, shortSide = Math.min(w, h);
    var touch = (Number(n.maxTouchPoints) || 0) > 0 || os === 'android' || os === 'ios';
    var m = /Android[^;)]*;\s*([^;)]+?)(?:\s+Build\/[^;)]*)?\s*(?:;|\))/.exec(ua);
    return {
      os: os, 'class': !touch ? 'desktop' : shortSide >= 600 ? 'tablet' : 'phone',
      screen: Math.round(w * dpr) + 'x' + Math.round(h * dpr), lang: n.language || null, model: m ? m[1].slice(0, 40) : null,
    };
  }

  function str(v) { return String(v).slice(0, MAX_STR); }

  function push(ev) {
    if (!A.on) return;
    ev.t = now();
    A.queue.push(ev);
    if (A.queue.length > OUTBOX_CAP) A.queue.splice(0, A.queue.length - OUTBOX_CAP);
  }

  /* session_start goes first in the queue, whenever the game is first seen running. */
  function ensureStarted(loadMs) {
    if (!A.on || A.started) return;
    A.started = true;
    A.queue.unshift({ e: 'session_start', t: now(), load_ms: Math.max(0, Math.round(loadMs != null ? loadMs : perfNow())) });
  }

  var readyTimer = false;
  function readySoon() {
    if (!A.on || A.started || readyTimer) return;
    readyTimer = true;
    var at = perfNow();
    setTimeout(function () { try { ensureStarted(at); } catch (e) { /* ignore */ } }, START_FALLBACK_MS);
  }

  function endSession() {
    if (!A.on || !A.started || A.ended) return;
    A.ended = true;
    drain();  // the last measurements before the end
    push({ e: 'session_end', dur_ms: Math.max(0, Math.round(now() - A.pageStart)), active_ms: Math.round(A.activeMs) });
  }

  function updateAway() {
    var doc = global.document;
    A.hidden = !!(doc && doc.hidden);
    var away = A.hidden || A.hubPaused || A.gamePaused;
    if (away !== A.away) {
      A.away = away;
      if (A.started) push({ e: away ? 'pause' : 'resume' });
    }
  }

  function onInput() { A.lastInput = now(); }

  function hookHub() {
    var gh = global.GameHub;
    if (A.hubHooked || !gh) return;
    A.hubHooked = true;
    if (typeof gh.on === 'function') {
      gh.on('pause', function () { try { A.hubPaused = true; updateAway(); flush(false); } catch (e) { /* ignore */ } });
      gh.on('resume', function () { try { A.hubPaused = false; A.lastInput = now(); updateAway(); } catch (e) { /* ignore */ } });
    }
    var leaving = function () { try { endSession(); flush(true); } catch (e) { /* ignore */ } };
    var wrapExit = function (obj, name) {
      if (!obj || typeof obj[name] !== 'function' || obj[name].__adforge) return;
      var orig = obj[name];
      var w = function () { leaving(); return orig.apply(this, arguments); };
      w.__adforge = true;
      obj[name] = w;
    };
    try { wrapExit(gh, 'exit'); } catch (e) { /* ignore */ }
    try { var cap = global.Capacitor && global.Capacitor.Plugins && global.Capacitor.Plugins.App; wrapExit(cap, 'exitApp'); } catch (e) { /* ignore */ }
  }

  function startAnalytics() {
    if (A.on || !cfg) return;
    A.on = true;
    A.install = installId();
    A.session = uuid();
    A.device = deviceInfo();
    A.pageStart = now() - perfNow();
    A.lastInput = now();
    A.lastPerf = now();
    try { A.outbox = JSON.parse(sget(prefix() + 'outbox') || '[]') || []; } catch (e) { A.outbox = []; }
    if (!Array.isArray(A.outbox)) A.outbox = [];
    var doc = global.document;
    var opts = { capture: true, passive: true };
    try {
      ['pointerdown', 'touchstart', 'mousedown', 'keydown', 'wheel'].forEach(function (n) { global.addEventListener(n, onInput, opts); });
      global.addEventListener('error', function (e) {
        try { if (!e || e.target && e.target !== global) return; onError(e.message || (e.error && e.error.message)); } catch (x) { /* ignore */ }
      });
      global.addEventListener('unhandledrejection', function (e) {
        try { var r = e && e.reason; onError('unhandled: ' + (r && r.message ? r.message : String(r))); } catch (x) { /* ignore */ }
      });
      global.addEventListener('pagehide', function () { try { endSession(); flush(true); } catch (x) { /* ignore */ } });
      if (doc && doc.addEventListener) {
        doc.addEventListener('visibilitychange', function () {
          try { updateAway(); if (A.hidden) flush(false); else A.lastInput = now(); } catch (x) { /* ignore */ }
        });
      }
    } catch (e) { /* no DOM events: polls still run */ }
    hookHub();
    setInterval(safePoll, POLL_MS);
    setInterval(function () { try { flush(false); } catch (e) { /* ignore */ } }, FLUSH_MS);
  }

  function onError(msg) {
    if (!A.on || !msg) return;
    var m = String(msg).replace(/(?:https?|file|blob|data):[^\s)]*/g, '').replace(/\s+/g, ' ').trim().slice(0, MAX_STR);
    if (!m) return;
    if (!A.errs[m]) { if (A.errKinds >= MAX_ERROR_KINDS) return; A.errKinds++; A.errs[m] = 0; }
    A.errs[m]++;
  }

  /* ---- Phaser: find running games, report scene starts ---- */
  function hookPhaserGame(P) {
    var G = P && P.Game && P.Game.prototype;
    if (G && typeof G.step === 'function' && !G.step.__adforge) {
      var ostep = G.step;
      var step = function () {
        if (!this.__adforge) registerGame(this);
        return ostep.apply(this, arguments);
      };
      step.__adforge = true;
      G.step = step;
    }
    var SM = P && P.Scenes && P.Scenes.SceneManager && P.Scenes.SceneManager.prototype;
    if (SM && typeof SM.bootScene === 'function' && !SM.bootScene.__adforge) {
      var oboot = SM.bootScene;
      var boot = function (scene) {
        var r = oboot.apply(this, arguments);
        try { var k = scene && scene.sys && scene.sys.settings && scene.sys.settings.key; if (k) screen(k); } catch (e) { /* ignore */ }
        return r;
      };
      boot.__adforge = true;
      SM.bootScene = boot;
    }
  }

  function registerGame(g) {
    try {
      g.__adforge = true;
      A.games.push(g);
      var ev = g.events;
      if (ev && typeof ev.on === 'function') {
        ev.on('hub-pause', function () { try { A.hubPaused = true; updateAway(); } catch (e) { /* ignore */ } });
        ev.on('hub-resume', function () { try { A.hubPaused = false; A.lastInput = now(); updateAway(); } catch (e) { /* ignore */ } });
        ev.on('destroy', function () { try { var i = A.games.indexOf(g); if (i >= 0) A.games.splice(i, 1); } catch (e) { /* ignore */ } });
      }
      ensureStarted();
    } catch (e) { /* ignore */ }
  }

  function aggFor(key) {
    var a = A.agg[key];
    if (!a) a = A.agg[key] = { imp: 0, vimp: 0, meas: 0, ms: 0, sms: 0, mx: 0, cur: 0, at: 0 };
    return a;
  }

  /* One poll of one object: impression, viewable, in-view time (spec §2). frac = part of its bounds inside the canvas,
     share = its visible area / canvas area. */
  function account(rec, frac, share, dt) {
    if (!(frac > 0) || !(share > 0)) { rec.rendered = false; rec.streak = 0; return; }
    if (A.away) return;  // hidden or paused: nothing counts, the object keeps its state
    var a = aggFor(rec.key);
    if (!rec.rendered) { rec.rendered = true; rec.viewed = false; rec.streak = 0; a.imp++; a.meas++; }
    if (A.idle || frac < VIEW_FRAC) { rec.streak = 0; return; }
    a.ms += dt;
    a.sms += share * dt;
    if (a.at !== A.poll) { a.at = A.poll; a.cur = 0; }
    if (++a.cur > a.mx) a.mx = a.cur;
    if (share >= VIEW_SHARE) {
      if (++rec.streak >= VIEW_POLLS && !rec.viewed) { rec.viewed = true; a.vimp++; }
    } else rec.streak = 0;
  }

  function measureObject(o, key) {
    var rec = o.__afRec;
    if (!rec || rec.key !== key) {
      rec = { key: key, rendered: false, viewed: false, streak: 0, seen: -1 };
      o.__afRec = rec;
    }
    if (rec.seen !== A.poll - 1) { rec.rendered = false; rec.streak = 0; }  // not drawn last poll: a new appearance
    rec.seen = A.poll;
    o.getBounds(BOUNDS);
    var cam = V.cam, z = cam.zoom || 1;
    var sfx = o.scrollFactorX == null ? 1 : o.scrollFactorX, sfy = o.scrollFactorY == null ? 1 : o.scrollFactorY;
    var ox = (cam.width || 0) * (cam.originX == null ? 0.5 : cam.originX), oy = (cam.height || 0) * (cam.originY == null ? 0.5 : cam.originY);
    var x0 = (cam.x || 0) + ox + (BOUNDS.x - (cam.scrollX || 0) * sfx - ox) * z;
    var y0 = (cam.y || 0) + oy + (BOUNDS.y - (cam.scrollY || 0) * sfy - oy) * z;
    var w = BOUNDS.width * z, h = BOUNDS.height * z, area = w * h, frac = 0, share = 0;
    if (area > 0) {
      var ix = Math.min(x0 + w, V.x1) - Math.max(x0, V.x0), iy = Math.min(y0 + h, V.y1) - Math.max(y0, V.y0);
      if (ix > 0 && iy > 0) { var vis = ix * iy; frac = vis / area; share = vis / (V.W * V.H); if (frac > 1) frac = 1; }
    }
    account(rec, frac, share, V.dt);
  }

  function walkList(list, depth) {
    for (var i = 0; i < list.length; i++) {
      var o = list[i];
      if (!o || o.visible === false || o.alpha <= 0) continue;  // invisible parents hide their children
      var tx = o.texture;
      if (!tx) {
        if (o.list && o.list.length && depth < 8) walkList(o.list, depth + 1);  // Container / Layer
        continue;
      }
      var key = tx.key, m = key && adKeys[key];
      if (m && m.live && typeof o.getBounds === 'function' && typeof o.getTopLeft === 'function') {  // GetBounds component (not emitters)
        try { measureObject(o, key); } catch (e) { /* skip this object */ }
      }
    }
  }

  function walkGame(g) {
    var sc = g && g.scene && g.scene.scenes;
    if (!sc) return;
    var W = (g.scale && g.scale.width) || (g.config && g.config.width) || 0;
    var H = (g.scale && g.scale.height) || (g.config && g.config.height) || 0;
    if (!(W > 0 && H > 0)) return;
    V.W = W; V.H = H;
    for (var i = 0; i < sc.length; i++) {
      var sys = sc[i] && sc[i].sys, st = sys && sys.settings;
      if (!st || (st.status !== 5 && st.status !== 6) || st.visible === false) continue;  // RUNNING or PAUSED (still drawn)
      var cam = sys.cameras && sys.cameras.main, dl = sys.displayList;
      if (!cam || !dl || !dl.list) continue;
      V.cam = cam;
      V.x0 = Math.max(0, cam.x || 0); V.y0 = Math.max(0, cam.y || 0);
      V.x1 = Math.min(W, (cam.x || 0) + (cam.width || W)); V.y1 = Math.min(H, (cam.y || 0) + (cam.height || H));
      walkList(dl.list, 0);
    }
  }

  function pollOnce() {
    if (!A.on) return;
    var t = now();
    var dt = A.lastPoll ? Math.min(Math.max(t - A.lastPoll, 0), 1000) : POLL_MS;
    A.lastPoll = t;
    A.poll++;
    if (!A.hubHooked) hookHub();
    updateAway();
    A.idle = t - A.lastInput > IDLE_MS;
    if (!A.away && !A.idle) A.activeMs += dt;
    V.dt = dt;
    for (var i = 0; i < A.games.length; i++) {
      var g = A.games[i];
      try { walkGame(g); } catch (e) { /* ignore this game this poll */ }
      if (!A.away && i === 0 && g.loop && g.loop.actualFps > 0) {
        var f = g.loop.actualFps;
        A.fpsSum += f; A.fpsN++;
        if (A.fpsN === 1 || f < A.fpsMin) A.fpsMin = f;
      }
    }
    for (var id in A.manual) {
      var r = A.manual[id];
      if (t - r.at > 1000) { delete A.manual[id]; continue; }  // no exposure call for a second: it is gone
      account(r, r.frac, r.share, dt);
    }
    if (t - A.lastPerf >= PERF_MS) {
      if (A.fpsN) push({ e: 'perf', fps: Math.round(A.fpsSum / A.fpsN), fps_min: Math.round(A.fpsMin) });
      A.fpsSum = 0; A.fpsN = 0; A.fpsMin = 0; A.lastPerf = t;
    }
  }

  function safePoll() { try { pollOnce(); } catch (e) { /* never into the game */ } }

  /* ---- Sending ---- */
  function drain() {
    var k, t = now();
    for (k in A.agg) {
      var a = A.agg[k], m = adKeys[k] || {};
      if (a.imp || a.vimp || a.meas || a.ms >= 1) {
        A.queue.push({ e: 'ad', t: t, k: k, c: m.c || null, cp: m.cp || null, imp: a.imp, vimp: a.vimp, meas: a.meas,
          ms: Math.round(a.ms), sms: Math.round(a.sms), mx: a.mx, arm: m.arm || null });
      }
    }
    A.agg = Object.create(null);
    for (k in A.ints) {
      var it = A.ints[k], mm = adKeys[it.k] || {};
      A.queue.push({ e: 'ad_int', t: t, k: it.k, c: mm.c || null, cp: mm.cp || null, kind: it.kind, n: it.n, arm: mm.arm || null });
    }
    A.ints = Object.create(null);
    for (k in A.errs) A.queue.push({ e: 'error', t: t, msg: k, n: A.errs[k] });
    A.errs = Object.create(null);
  }

  function body(events) {
    return {
      install: A.install, session: A.session, sdk: '2', game_version: cfg.game_version, hub_version: cfg.hub_version,
      device: A.device,
      flags: { webdriver: !!(global.navigator && global.navigator.webdriver), in_hub: !!global.GameHub || !!cfg.install, child: !!cfg.child },
      events: events,
    };
  }

  function saveOutbox() {
    var total = 0, i;
    for (i = A.outbox.length - 1; i >= 0; i--) {
      total += (A.outbox[i].events || []).length;
      if (total > OUTBOX_CAP) { A.outbox.splice(0, i + 1); break; }
    }
    if (A.outbox.length) sset(prefix() + 'outbox', JSON.stringify(A.outbox)); else sdel(prefix() + 'outbox');
  }

  function eventsUrl() { return cfg.server + '/api/v1/runtime/' + encodeURIComponent(cfg.appId) + '/events'; }

  /* true when the batch is done with (sent, or refused for good); false to keep it for a retry. */
  function post(b) {
    return fetch(eventsUrl(), { method: 'POST', keepalive: true, body: JSON.stringify(b), headers: { 'Content-Type': 'text/plain' } })
      .then(function (r) { return r.ok || (r.status >= 400 && r.status < 500 && r.status !== 408 && r.status !== 429); },
            function () { return false; });
  }

  function sendNext() {
    if (A.sending || !A.outbox.length) return;
    A.sending = true;
    var b = A.inflight = A.outbox[0];
    var done = function (ok) {
      A.sending = false;
      A.inflight = null;
      if (ok) {
        var i = A.outbox.indexOf(b);
        if (i >= 0) A.outbox.splice(i, 1);
        saveOutbox();
        sendNext();
      } else saveOutbox();
    };
    try { post(b).then(done, function () { done(false); }); } catch (e) { done(false); }
  }

  function flush(beacon) {
    if (!A.on || !cfg) return;
    drain();
    if (A.queue.length) ensureStarted();
    while (A.queue.length) A.outbox.push(body(A.queue.splice(0, MAX_BATCH)));
    if (!A.outbox.length) return;
    var nav = global.navigator;
    if (beacon && nav && typeof nav.sendBeacon === 'function' && typeof Blob === 'function') {
      var left = [];
      for (var i = 0; i < A.outbox.length; i++) {
        if (A.outbox[i] === A.inflight) { left.push(A.outbox[i]); continue; }  // already on its way (keepalive fetch)
        var ok = false;
        try { ok = nav.sendBeacon(eventsUrl(), new Blob([JSON.stringify(A.outbox[i])], { type: 'text/plain' })); } catch (e) { ok = false; }
        if (!ok) left.push(A.outbox[i]);
      }
      A.outbox = left;
      saveOutbox();
      return;
    }
    saveOutbox();
    sendNext();
  }

  /* ---- Public measurement API ---- */
  function track(name, props) {
    if (!A.on || !name) return;
    ensureStarted();
    var ev = { e: String(name).slice(0, 40) };
    if (props && typeof props === 'object') {
      for (var k in props) {
        if (!Object.prototype.hasOwnProperty.call(props, k) || k === 'e' || k === 't') continue;
        var v = props[k];
        if (typeof v === 'number') { if (isFinite(v)) ev[k] = v; }
        else if (typeof v === 'string') ev[k] = str(v);
        else if (typeof v === 'boolean' || v === null) ev[k] = v;
      }
    }
    push(ev);
  }

  function adEvent(key, kind, n) {
    if (!A.on || !adKeys[key] || !kind) return;
    n = n == null ? 1 : Math.floor(Number(n));
    if (!(n > 0)) return;
    ensureStarted();
    kind = String(kind).slice(0, 24);
    var id = key + '\u0001' + kind, it = A.ints[id];
    if (!it) it = A.ints[id] = { k: key, kind: kind, n: 0 };
    it.n += n;
  }

  function screen(name) {
    if (!A.on || !name) return;
    name = str(name);
    if (name === A.lastScreen) return;
    A.lastScreen = name;
    push({ e: 'screen', name: name });
  }

  function clamp01(v) { v = Number(v); return v > 0 ? (v > 1 ? 1 : v) : 0; }

  function exposure(key, frac, share, objectId) {
    if (!A.on || !adKeys[key]) return;
    ensureStarted();
    var id = key + '\u0001' + (objectId == null ? '' : String(objectId)), r = A.manual[id];
    if (!r) r = A.manual[id] = { key: key, rendered: false, viewed: false, streak: 0, frac: 0, share: 0, at: 0 };
    r.frac = clamp01(frac); r.share = clamp01(share); r.at = now();
  }

  function exposureEnd(key, objectId) {
    if (!A.on) return;
    delete A.manual[key + '\u0001' + (objectId == null ? '' : String(objectId))];
  }

  function guard(fn) {
    return function () { try { return fn.apply(null, arguments); } catch (e) { return undefined; } };
  }

  var api = {
    track: guard(track),
    adEvent: guard(adEvent),
    screen: guard(screen),
    setPaused: guard(function (p) { A.gamePaused = !!p; if (!p) A.lastInput = now(); updateAway(); }),
    exposure: guard(exposure),
    exposureEnd: guard(exposureEnd),
    arm: guard(function (key) { var m = adKeys[key]; return m ? m.arm || null : null; }),
    // For the SDK's own tests: run one poll / one flush now.
    __measure: { poll: safePoll, flush: guard(flush), get state() { return A; } },
    configure: configure,
    ready: ready,
    // (measurement API above)
    sprite: sprite,
    patchPhaser: patchPhaser,
    has: function (key) { return Object.prototype.hasOwnProperty.call(sprites, key); },
    // True when the sprite shows a brand's picture made for this object (a FizzCo lantern): the picture IS the object,
    // so a game drops frames or rims it draws IN FRONT of the sprite for readability (glows behind it stay).
    isBrandPicture: function (key) { return Object.prototype.hasOwnProperty.call(exact, key); },
    get state() { return Object.assign({ appId: cfg && cfg.appId, server: cfg && cfg.server }, state); },
    get log() { return log.slice(); },
  };
  global.AdForge = api;
  if (global.ADFORGE_CONFIG && global.ADFORGE_CONFIG.autoStart !== false) ready();  // start fetching at once
})(typeof window !== 'undefined' ? window : this);
