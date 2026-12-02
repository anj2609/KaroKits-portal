# Game Hub games: the rules every game follows

Every game here is a portrait casual game that runs inside the **Game Hub** (a Flutter app that
serves the game from a local web server and shows it in a WebView) and earns through **AdForge**,
which swaps the game's **named sprites** for advertisers' pictures. Ads live in the art, never as
pop-ups. Quality bar: a brand would be proud to be in it.

## 1. Standards (every game, no exceptions)
- **Start through the kit:** `startGame({ id, scenes, home: 'title' })`. Never `new Phaser.Game`.
- **Back button (kit-owned):** never listen for the back button yourself (`GameHub.on('backButton')`
  is forbidden). A scene that needs Back defines `onBack(): boolean` and returns true when it handled
  it. The standard behaviour, which every game has:
  - **play:** Back opens the pause overlay (returns true);
  - **pause overlay open:** Back resumes (returns true);
  - **any other screen** (game over, settings, level select): no handler; the kit returns to `home`;
  - **home (title):** no handler; the kit asks with the hub's own dialog ("Leave <game>?" Keep playing /
    Back to hub, `GameHub.askLeave()`), the same in every game; outside the hub it leaves directly.
  The title also shows a small **back-to-hub** button (top left) when `inHub()`, calling `exitToHub()`.
  **Leaving is always possible (hub-owned):** on Android and iPhone the hub floats its own small round hub button
  over every game (on the left edge a third of the way down; players can drag it to either side), which asks the
  same "Leave <game>?" question; Android's own Back button works too. A game never needs anything for this and
  never draws its own copy; the canvas starts below the camera.
- **Pause:** on the kit's `'hub-pause'` event the round pauses and shows the pause overlay; nothing
  is lost. The pause overlay has Resume and Home, **the same width and height** (Resume in the main
  colour, Home in the secondary colour); sound / music / vibration toggles, if shown, are **one row of
  equal round buttons**.
- **If the player does nothing, nothing good happens:** a round where nobody touches the screen never
  scores or progresses by itself. Either it is lost (the pan burns, the tower falls, the timer runs out
  with nothing earned) or nothing happens (a thinking game waits). Chains, cascades and combos that a
  player's move starts are fine. The brief says it in **If the player does nothing**; the kit's idle check
  (`npm run check`, step `idle`) enforces it against QA's bot score.
- **How to play:** every game shows a how-to screen (scene `howto`) before the player's FIRST round:
  the brief's 2 or 3 "How to play" steps, one short line each with a small picture from the game's own
  sprites (one step says what ends the round / how you lose), and one big Play / Got it button (named
  `play`). Saved with `Store`, it does not show again by itself; a small `?` button (named `help`) on the
  title opens it any time. Kit flow: `playOrHowto`, `openHowto`, `closeHowto` (KIT.md 11); its look is
  the game's own. Space on the title starts play the same way (the checks press it).
- **Screen edges:** the hub keeps the phone's status bar and navigation buttons outside the game, so
  the canvas is the safe area. Still keep text and buttons at least 24 game units from every edge.
- **Portrait, 720 wide** (`W`), height `H` from the phone's shape (16:9 to 22:10). Lay out from `H`,
  check both 720×1280 and 720×1000. Touch targets at least 88 units. Every action by tap or swipe.
- **Game logic on the scene clock** (`update`, `time.delayedCall`); tweens are visual only.
- **The play scene keeps its public state in `this.state`** for the checks.
- **Offline-safe; saves with the kit's `Store`; relative paths only.**
- **Sound** through Web Audio, with sound and music toggles; vibration toggle.

## 2. AdForge sprites
- Every brand-able object (pieces, collectibles, products, banners, posters) is ONE
  image loaded with `this.load.image('<key>', url)` and drawn from that texture (never Graphics, an
  atlas frame or a spritesheet frame), drawn with `setDisplaySize` to its slot size.
- Listed in `adforge/adforge-game.json` with the game's own picture of each in `adforge/sprites/`.
- **Every ad sprite is one asset type** from AdForge's catalogue (`tools/asset-types.json`: balloon, lantern,
  block, brick, paddle, coin, star, gem, crown, mascot, ball, drink_can, drink_bottle, cup, fruit, candy, sneaker,
  handbag, phone, car, banner, poster, sign_plate, floor_logo, and more). The sprite is drawn at **exactly that
  type's size and shape** (most objects 256 × 256 on transparent; brick 384 × 128; block, paddle, sign plate 512 × 128;
  banner and floor logo 1024 × 256; poster 768 × 512). Brands make one picture per type, so a balloon slot gets the
  brand's balloon, a ball slot a real branded ball, an energy-drink power-up the brand's bottle.
  Manifest per sprite: `"asset_type"`, and when it is one of a set `"variant"` (`"red"`, `"gold"`: one picture per
  version), and when it is part of a piece `"part"` (`left_half`, `right_half`, `cracked`, `striped`, `wrapped`: it reuses
  the whole piece's picture, cut to the part's outline). A new kind of object (a skateboard) is added to AdForge's
  catalogue first (Asset types → Catalogue), then to `tools/asset-types.json`.
- **Backgrounds are never ad slots.** The game's backdrop is always its own picture and is never listed.
- **Only things a brand could really become:** products, collectibles, pieces, food and drink, balls, signs,
  banners, posters. Never equipment that does a job in the world (a tap, a pipe, a machine), never a power-up
  whose look tells what it does (a magnet, a shield) unless it IS a product (an energy drink), never HUD or buttons.
- **Rewards and collectibles are always ad slots:** every coin, star, crown, gem or trophy the player collects, wins
  or sees as a piece (coin, star, crown, gem types) is its own ad sprite, so every brand can appear in it. Not when it
  is a score or rating display (the 1 to 3 stars of a level result): that is HUD.
- **Ads take the sprite's shape.** Every ad-able sprite is drawn as its real outline on a transparent
  background (a balloon is a circle, a candy is its candy shape, a lantern its lantern shape). The SDK fills
  that outline with the ad and cuts the ad to it, so a sponsor's picture becomes a round balloon or a
  lantern-shaped lantern, never a square pasted on top. Rectangles (banners, posters) stay rectangles.
- **Pieces that split or come in parts** (a sliced lantern's halves) are drawn in the SAME frame and size
  as the whole piece, each part covering only its part: then the ad splits exactly with them.
- **Words are never inside an ad sprite.** "New best!", "Delicious!", level numbers: the game draws them on
  top of the banner sprite, so they stay when a brand's banner replaces it.
- **Effects stay the game's:** an aura or glow around a power-up, a balloon's string and ring, sparkle: the game draws
  them around the sprite, never inside it, so they stay when a brand's picture replaces it.
- **Themes:** the manifest has `"themes"`: what the game is about, 2 or 3 words (e.g. `["cafe", "party"]`). AdForge
  uses them to sort games for a brand. `node tools/adforge-check.mjs .` fails without themes or asset types, or when a
  sprite isn't its type's exact size.
- **Readability survives any ad:** gameplay meaning lives in what the game draws AROUND the sprite
  (a ring, outline, frame, plate, label), never in the sprite's own pixels and never in a tile behind
  it at the same size (an opaque square ad covers that). Hit areas from the slot, not from alpha.
- **A brand's own picture is swapped in exactly.** When `isBrandPicture(key)` (kit `adforge.ts`) is true, the sprite
  shows a brand's picture made for that object (its own balloon, lantern, fish): the game hides every frame, rim,
  ring or knot it draws ON or AROUND the piece for readability and keeps only what isn't part of the object (a string,
  a glow or halo behind it, sparkles). Never cut or re-outline a brand's picture. Check it when a piece spawns.
- **Measurement:** every game calls the kit's `levelStart` / `levelEnd` (levelled games) or `runEnd` (endless games),
  and `adEvent(key, kind)` for each player interaction with an ad sprite (popped, sliced, collected, stacked, served...).
- No ad SDKs, networks, trackers or requests other than the kit's AdForge ones.
- Placeholder art is script-drawn (`tools/make-art.py`, run with
  `<ADFORGE_PYTHON>`, also `$ADFORGE_PYTHON`), at exactly each asset type's size, in this game's style.

## 3. Identity
Every game looks and sounds like itself: its own style card (`styles/<card>.md`), its own `style.ts`
(palette, type, buttons, panels, sounds), its own screens. Never copy another game's style or UI code.
Only the kit (AdForge, hub, save, checks) is shared.
- **App icon:** every game ships its own `icon.png` at the project root, the picture the hub shows on the
  game's cards, in the library and on its page (without it the hub shows the title's first letter). Drawn by
  the technical artist in `tools/make-art.py` with the kit's `tools/icon_kit.py`: 1024 x 1024, an opaque
  full-bleed square (the hub and phones round the corners), the game's hero object big and centred on a lit
  background in the card's palette, 2 or 3 pieces at most, recognisable at 60 px. Never letters, words or the
  title, never a brand's logo, never the kit demo's icon. `npm run check` (step `icon`) and the ship step
  refuse a game without it.

## 4. A complete game
Title (best score or progress, play, `?` how-to button, sound/music/vibration toggles, back-to-hub), the
how-to screen, a first-play hint (show, don't tell), play with juice (tap feedback, particles, score
pop-ups, short shake on big moments, ease-out tweens), pause overlay (equal Resume / Home), game over or
win card (score, best, retry, home).

**A reason to play: a role, a goal and something new.** A board to clear is not a game people care about.
- **The player has a role in the theme's world** (a perfumer, a baker, a florist, a stadium groundskeeper) and every
  level is a task in that role: a customer's order, a delivery, a show to prepare. The level says it in words and
  pictures before play ("Mira wants something fresh and sweet").
- **The theme makes the rules.** Pieces, goals and new elements are things of that world with their own logic
  (perfume: top, heart and base notes, customers' wishes, rare essences, a scent that must balance), never a
  generic puzzle (screws, boxes, shelves) with the theme painted on. If you swap the art for another theme and the
  game is unchanged, the theme is paint: redesign.
- **A purpose across sessions** that the levels build: a shop that grows and gets visitors, a collection of your
  creations to complete (each with its own name and picture), a place restored piece by piece. The player sees it grow.
- **A USP in the first minute**: the one thing this game does that its similar games don't, shown in level 1.

**Depth: a game people come back to, not a one-minute toy.** A player must have something new to see after ten
minutes and something to chase tomorrow:
- **Real stakes.** Every round can be lost or failed (a timer, limited moves, lives, a filling board), at the latest
  from level 3 or the first 30 s of an endless run. "No way to lose, mistakes only cost a star" is not enough.
- **Content that changes.** Levelled: at least 30 levels from a level table (hand-made or generated from parameters),
  in 3 or more worlds of 10. Endless: at least 4 phases that change how it plays (speed, new hazards, new piece
  types). Either way at least 4 **new elements** introduced over time (an obstacle, a special piece, a modifier, a
  booster), one at a time, each first shown in a level built to teach it. Level 10 must play differently from level 2.
- **A skill ceiling.** Combos, streaks or chains that a good player earns on purpose, with feedback that grows with
  them (bigger pop, rising pitch, multiplier on screen); 1 to 3 stars per level for a clear, harder goal.
- **Rewards that are spent.** Coins, stars or points buy or unlock something the player sees: new worlds (by stars),
  boosters, or looks for the play piece. Never coins that do nothing. The title shows the next unlock and how far
  away it is; the end card shows the progress this round made toward it.
- **A fast first minute.** Level 1 teaches the core action in under 10 s; by level 3 the player has met the twist;
  "Retry" and "Next" are one tap, with no waiting.

## 5. Done means
`npm run check` passes (types, unit, build, single build, browser tests incl. the kit's Back and how-to
tests, the idle check against QA's bot score,
AdForge check: asset types at their exact sizes, themes, no backgrounds, and measurement: `runEnd`/`levelEnd` and
`adEvent` on every branded piece; the icon check), `npm run shots` makes every screen and `sheet.png`, the lead looked
at `sheet.png` and `icon-preview.png`,
and the game is shipped to AdForge and the hub. A person then plays it on a phone.

## 6. Working cheaply (the studio pays per token)
- Write whole files in one Write; run `npm run check` (one summary) instead of separate commands.
- Read only the files you need; never re-read a file you just wrote.
- Look at screenshots only through `sheet.png` and `icon-preview.png` (small images), not one by one.
- Report back in a few lines: what you made, what passed, anything left.
