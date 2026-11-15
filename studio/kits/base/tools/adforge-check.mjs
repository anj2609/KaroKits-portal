#!/usr/bin/env node
// AdForge check: observations about a game's ad-able sprites, never a verdict
// (see CLAUDE.md: helpers in .claude/scripts emit observations).
//
//   node .claude/scripts/adforge-check.mjs [project-dir]
//
// Reads adforge/adforge-game.json and reports, one line each:
//   manifest   whether it parses, its name and engine, how many sprites
//   sprite     each key: its file, pixel size, its asset type, and whether the file is that type's exact size
//   asset_type FAIL when a sprite has no asset_type from tools/asset-types.json (AdForge's catalogue) or isn't its size
//   missing    a listed file that is not there, or not a PNG/JPEG/WebP
//   unloaded   a listed key that no source file loads with load.image('<key>'
//   start      whether src/ awaits window.AdForge.ready() and calls patchPhaser before the game starts
//   network    any request in src/ that is not through window.AdForge (fetch, XHR, sendBeacon, http(s) URLs)
//   adsdk      anything that looks like an ad SDK, ad network or tracker
// Exit code is 0 whenever the manifest was read, 2 when it could not be.
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.argv[2] || '.');
const out = (kind, msg) => console.log(`${kind.padEnd(9)} ${msg}`);

// AdForge's asset type catalogue: every ad sprite is one of these, at exactly its size and shape.
// Backgrounds are never ad slots.
const KINDS = Object.fromEntries(JSON.parse(fs.readFileSync(new URL('./asset-types.json', import.meta.url), 'utf8')).kinds.map(k => [k.key, k]));
const PARTS = ['left_half', 'right_half', 'cracked', 'striped', 'wrapped'];
let failures = 0;

function imageSize(buf) {
  if (buf.length > 24 && buf.readUInt32BE(0) === 0x89504e47) return { fmt: 'png', w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) };
  if (buf.length > 4 && buf[0] === 0xff && buf[1] === 0xd8) {
    let i = 2;
    while (i + 9 < buf.length) {
      if (buf[i] !== 0xff) { i++; continue; }
      const m = buf[i + 1], len = buf.readUInt16BE(i + 2);
      if (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) return { fmt: 'jpeg', h: buf.readUInt16BE(i + 5), w: buf.readUInt16BE(i + 7) };
      i += 2 + len;
    }
  }
  if (buf.length > 30 && buf.toString('ascii', 0, 4) === 'RIFF' && buf.toString('ascii', 8, 12) === 'WEBP') {
    const chunk = buf.toString('ascii', 12, 16);
    if (chunk === 'VP8X') return { fmt: 'webp', w: 1 + buf.readUIntLE(24, 3), h: 1 + buf.readUIntLE(27, 3) };
    if (chunk === 'VP8L') { const b = buf.readUInt32LE(21); return { fmt: 'webp', w: 1 + (b & 0x3fff), h: 1 + ((b >> 14) & 0x3fff) }; }
    if (chunk === 'VP8 ') return { fmt: 'webp', w: buf.readUInt16LE(26) & 0x3fff, h: buf.readUInt16LE(28) & 0x3fff };
  }
  return null;
}

function walk(dir, exts, acc = []) {
  if (!fs.existsSync(dir)) return acc;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (e.name === 'node_modules' || e.name.startsWith('.')) continue;
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, exts, acc); else if (exts.includes(path.extname(e.name))) acc.push(p);
  }
  return acc;
}

const manifestPath = path.join(root, 'adforge', 'adforge-game.json');
let doc;
try {
  doc = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
} catch (e) {
  out('manifest', `cannot read ${path.relative(root, manifestPath)}: ${e.code === 'ENOENT' ? 'not found' : e.message}`);
  process.exit(2);
}
const sprites = Array.isArray(doc.sprites) ? doc.sprites : [];
out('manifest', `name=${JSON.stringify(doc.name ?? null)} engine=${JSON.stringify(doc.engine ?? null)} sprites=${sprites.length}`);
const themes = Array.isArray(doc.themes) ? doc.themes : [];
if (!themes.length) { out('themes', 'FAIL: no "themes" in adforge-game.json (what the game is about, e.g. ["cafe", "party"])'); failures++; }
else out('themes', themes.join(', '));

const sources = walk(path.join(root, 'src'), ['.ts', '.js', '.mjs', '.tsx']).map(f => ({ f, text: fs.readFileSync(f, 'utf8') }));
const allSrc = sources.map(s => s.text).join('\n');
const kitLoadsList = /for \(const s of def\.sprites\) this\.load\.image\(s\.key, s\.url\)/.test(allSrc);
if (kitLoadsList) out('kit', 'base kit found: sprites listed in the GameDef are loaded by the kit');
const seen = new Set();
for (const sp of sprites) {
  const key = String(sp?.key ?? '');
  if (!key || seen.has(key)) { out('sprite', `invalid or repeated key ${JSON.stringify(key)}`); continue; }
  seen.add(key);
  const file = path.join(root, 'adforge', String(sp.file ?? ''));
  if (!sp.file || !fs.existsSync(file)) { out('missing', `${key}: file ${JSON.stringify(sp.file ?? null)} not found`); continue; }
  const size = imageSize(fs.readFileSync(file));
  if (!size) { out('missing', `${key}: ${sp.file} is not PNG, JPEG or WebP`); continue; }
  const bgKey = /(^|[^a-z])(bg|background|backdrop)([^a-z]|$)/i.test(key);
  if (bgKey || (size.h >= 1700 && size.w / size.h >= 0.45 && size.w / size.h <= 0.65)) {
    out('background', `FAIL: ${key} looks like a full background (${size.w}x${size.h}); backgrounds are never ad slots, remove it from the list`);
    failures++;
  }
  const kind = KINDS[sp.asset_type];
  if (!kind) {
    out('asset_type', `FAIL: ${key} needs "asset_type" from tools/asset-types.json${sp.asset_type ? ` (unknown: ${sp.asset_type}; a new object is added to AdForge's catalogue first)` : ''}`);
    failures++;
  } else {
    if (kind.width !== size.w || kind.height !== size.h) {
      out('asset_type', `FAIL: ${key} is a ${kind.name}, which is ${kind.width}x${kind.height}; its file is ${size.w}x${size.h}`);
      failures++;
    }
    if (sp.variant !== undefined && !/^[a-z0-9_]+$/.test(String(sp.variant))) { out('asset_type', `FAIL: ${key}: variant must be lower_case`); failures++; }
    if (sp.part !== undefined && !PARTS.includes(sp.part)) { out('asset_type', `FAIL: ${key}: part must be one of ${PARTS.join(', ')}`); failures++; }
  }
  out('sprite', `${key}: ${sp.file} ${size.w}x${size.h} ${size.fmt}`
    + (kind ? ` (${kind.name}${sp.variant ? `, ${sp.variant}` : ''}${sp.part ? `, ${sp.part}` : ''}: ${kind.shape}${kind.shape === 'rect' ? '' : ', transparent'})` : '')
    + (sp.label ? '' : ', no label') + (sp.group ? '' : ', no group'));
  const esc = key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const literal = new RegExp(`load\\.image\\(\\s*['"\`]${esc}['"\`]`).test(allSrc);
  // The base kit loads every GameDef sprite with this.load.image(s.key, s.url): a key listed as
  // { key: '<key>', url: ... } in src/ is loaded that way.
  const viaKit = kitLoadsList && new RegExp(`key:\\s*['"\`]${esc}['"\`]\\s*,\\s*url:`).test(allSrc);
  if (!literal && !viaKit) {
    if (!new RegExp(`['"\`]${esc}['"\`]`).test(allSrc)) out('unloaded', `${key}: no source file in src/ mentions this key`);
    else out('unloaded', `${key}: mentioned in src/ but not as load.image('${key}', ...) or a kit sprites entry (fine only if loaded through another list)`);
  }
}

// Measurement (hub rules §2): every game reports its results and every player interaction with a branded piece.
const gameSrc = sources.filter(x => !/[\\/]kit[\\/]/.test(x.f)).map(x => x.text).join('\n');
if (!/\b(runEnd|levelEnd)\s*\(/.test(gameSrc)) {
  out('measure', 'FAIL: no runEnd(...) or levelEnd(...) in the game code (kit adforge.ts): report every finished run or level');
  failures++;
}
const pieces = sprites.filter(sp => KINDS[sp.asset_type] && KINDS[sp.asset_type].role !== 'surface').map(sp => String(sp.key));
if (pieces.length && !/\badEvent\s*\(/.test(gameSrc)) {
  out('measure', `FAIL: no adEvent(key, kind) in the game code: report each player interaction with ${pieces.join(', ')}`);
  failures++;
} else if (pieces.length) out('measure', `results and interactions reported (pieces: ${pieces.join(', ')})`);
const brandAware = /\bisBrandPicture\s*\(/.test(gameSrc);
out('measure', brandAware ? 'isBrandPicture used' : 'isBrandPicture not used (fine if the game draws nothing over or around its pieces)');

const ready = /AdForge[\s\S]{0,200}\.ready\(\)/.test(allSrc), patched = /patchPhaser\(/.test(allSrc);
out('start', `awaits AdForge.ready(): ${ready ? 'yes' : 'no'}; calls patchPhaser(): ${patched ? 'yes' : 'no'}`);

for (const { f, text } of sources) {
  const rel = path.relative(root, f);
  text.split('\n').forEach((line, i) => {
    if (/\bfetch\(|XMLHttpRequest|sendBeacon|new WebSocket|EventSource\(/.test(line) && !/AdForge/.test(line)) out('network', `${rel}:${i + 1}: ${line.trim().slice(0, 140)}`);
    for (const m of line.matchAll(/https?:\/\/[^\s'"`)]+/g)) if (!/localhost|127\.0\.0\.1|example\.(com|org)|w3\.org|phaser\.io/.test(m[0])) out('network', `${rel}:${i + 1}: URL ${m[0]}`);
    if (/admob|googlesyndication|doubleclick|applovin|unityads|ironsource|facebook\.net|gtag\(|google-analytics|firebase\/analytics|advertisingId|IDFA/i.test(line)) out('adsdk', `${rel}:${i + 1}: ${line.trim().slice(0, 140)}`);
  });
}
const pkg = path.join(root, 'package.json');
if (fs.existsSync(pkg)) {
  const deps = Object.keys({ ...(JSON.parse(fs.readFileSync(pkg, 'utf8')).dependencies || {}) });
  out('deps', `runtime dependencies: ${deps.join(', ') || 'none'}`);
}

if (failures) { out('result', `${failures} problem(s) to fix`); process.exit(1); }
out('result', 'ok');
