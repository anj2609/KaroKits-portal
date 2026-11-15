// The demo's screens for npm run shots (a game replaces this with its own screens).
// Each screen starts from fresh storage, so Play on the title opens the how-to screen first.
export default [
  { name: 'title', run: async (g) => { await g.until('title'); } },
  { name: 'howto', run: async (g) => { await g.until('title'); await g.press('Space'); await g.until('howto'); } },
  { name: 'play', run: async (g) => { await g.until('title'); await g.press('Space'); await g.until('howto'); await g.tapNamed('play'); await g.until('play'); await g.frames(60); } },
];
