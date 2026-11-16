#!/usr/bin/env node
// KIT. The app icon check (hub rules §3): every game ships its own `icon.png`, the picture the Game Hub
// shows on its cards, in the library and on the game's page. Without one the hub shows the title's
// first letter, so a game never ships without it.
//
//   node tools/icon-check.mjs [project-dir]
//
// One line each:
//   icon     the file, its size and colour type
//   FAIL     missing; not a PNG; not square or under 512 px (icon_kit draws 1024); has an alpha channel (the square is full-bleed and opaque:
//            the hub and phones round the corners, transparent corners turn black); still the kit demo's icon;
//            or so small a file that it is almost one flat colour (a letter on a plain square)
//   preview  whether production/qa/evidence/<id>/icon-preview.png exists (icon_kit's save writes it)
// Exit code 1 when anything FAILed.
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.argv[2] || '.');
const id = path.basename(root);
const out = (kind, msg) => console.log(`${kind.padEnd(8)} ${msg}`);
// The kit's Tap Demo icon: a game that still has it has not drawn its own.
const KIT_DEMO_SHA256 = 'ef6d4a7addda3cfc05228b50f17f4c4f4544c8dfb4ac5196cf66e7a059d48ff9';
const COLOUR_TYPES = { 0: 'greyscale', 2: 'RGB', 3: 'palette', 4: 'greyscale + alpha', 6: 'RGBA' };
let failures = 0;
const fail = (msg) => { out('FAIL', msg); failures++; };

const file = path.join(root, 'icon.png');
if (!fs.existsSync(file)) {
  fail('no icon.png at the project root: draw it in tools/make-art.py with tools/icon_kit.py (Icon(...).save(ROOT, id))');
} else {
  const buf = fs.readFileSync(file);
  if (buf.length < 29 || buf.readUInt32BE(0) !== 0x89504e47) fail('icon.png is not a PNG');
  else {
    const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20), type = buf[25];
    out('icon', `icon.png ${w}x${h} ${COLOUR_TYPES[type] ?? `type ${type}`}, ${Math.round(buf.length / 1024)} KB`);
    if (w !== h || w < 512) fail(`icon.png is ${w}x${h}; it must be square, at least 512 px (icon_kit draws 1024x1024)`);
    if (type === 4 || type === 6) fail('icon.png has an alpha channel: it must be an opaque, full-bleed square (icon_kit saves it so)');
    if (createHash('sha256').update(buf).digest('hex') === KIT_DEMO_SHA256) fail("icon.png is still the kit demo's icon: draw this game's own");
    else if (buf.length < 30 * 1024) fail(`icon.png is only ${Math.round(buf.length / 1024)} KB, almost one flat colour: draw the game's hero on a lit background, no letters`);
  }
}
const preview = `production/qa/evidence/${id}/icon-preview.png`;
out('preview', fs.existsSync(path.join(root, preview)) ? `${preview} (look at it once)` : `${preview} not found (icon_kit's save writes it)`);

if (failures) { out('result', `${failures} problem(s) to fix`); process.exit(1); }
out('result', 'ok');
