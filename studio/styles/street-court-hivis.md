# Style card: Street Court Hi-Vis

**Used by:** Bounce Court (`bounce-court`). Do not reuse for another hub game.

**Mood:** a floodlit concrete court at night, a fresh spray-paint mural, a match-day poster taped to
the fence. Loud, confident, high contrast. Black and hi-vis yellow own the screen; nothing is cute.

**Differs from:** Cozy Cafe Flat (light cream vs dark asphalt; rounded vs hard angular; rounded type
vs condensed caps; springy vs stamped motion), the bright rounded cartoon of Stack Tower, the warm
lantern glow of Lantern Slash, and the pink/orange hubs of Fruit Match and Brick Breaker.
**Not Alley Parkour:** that game is a blue city alley you run *through*; this is a black-and-yellow
sports poster you *play on*. No blue anywhere, no running scenery: one fixed court, flat poster
graphics, scoreboard numerals. Hub colour `#FFE814`.

## Palette
| Role | Hex | Use |
|---|---|---|
| Asphalt (background) | `#111111` | page, panels, text on yellow |
| Night concrete (surface) | `#262624` | cards, court floor, button faces (secondary) |
| Concrete mid | `#5E5D58` | wall blocks, disabled, stencil shadows |
| Chalk white (text) | `#F2F0E8` | body text, court lines, backboard frame (17:1 on asphalt) |
| Hi-vis yellow (primary) | `#FFE814` | main action, title, score, ball ring (16:1 vs asphalt text) |
| Yellow deep | `#C9B400` | yellow button bottom edge, pressed face |
| Rubber orange | `#F25A1D` | ball placeholder, combo heat level 2 |
| Rim red | `#FF3B1F` | hoop rim, danger, "MISS" stamp |
| Acid green (success) | `#7CFF4F` | SWISH callout, new best |
| Net white | `#FFFFFF` at 85% | net strings, swish streak trail |
| Spray stencil | `#3A3936` | mural drips, halftone dots, floor wear |
Rules: yellow is the only big bright colour on screen at a time; orange/red/green are small signals.
Never put chalk text on yellow; text on yellow is always asphalt.

## Shape language
- **Hard and angular:** corners 0 to 4 px, never pills. Main panels and buttons are **parallelograms
  skewed 8 degrees** (slash shapes), with **thick 6 px asphalt outlines** and a solid **offset block
  shadow** (asphalt, 8 px right, 8 px down) like a sticker or screen print. No gradients, no gloss.
- Accents: slashes, brackets `[ ]`, thick rules, tape strips at panel corners, halftone dot fields,
  spray drips hanging off edges (3 to 5 drips, drawn as thin rects with round ends).
- Touch targets: main button 440 x 112, secondary 300 x 96, icon buttons 96 x 96 (720-wide canvas).

## Typography
- Stack: `Impact, Haettenschweiler, "Arial Narrow Bold", "sans-serif-condensed", "Roboto Condensed", "Arial Black", sans-serif`
  (all system; Android WebView resolves `sans-serif-condensed`). Weight 900, **ALL CAPS**, tight letter spacing.
- If the resolved face is wide (Arial Black), apply `scaleX 0.86` to titles so they stay condensed.
- Sizes: title 120 px, score 140 px tabular, heading 56 px, button 44 px, body 28 px.
- Titles: yellow fill, 8 px asphalt stroke, plus a hard asphalt shadow copy offset 6/6 (no blur).
  Body text chalk on asphalt with no stroke. Callouts (SWISH, x5) slightly rotated -6 degrees.

## UI patterns (all drawn with Phaser Graphics; no asset pack)
- **Main button:** yellow parallelogram, 6 px asphalt outline, 8 px block shadow; press = face slides
  onto the shadow (translate 6/6, 60 ms) and back. Label asphalt.
- **Secondary:** night-concrete face, 4 px chalk outline, chalk label. **Icon:** 96 px square,
  asphalt with 4 px yellow outline, chalk glyph drawn from lines (pause bars, speaker, home roof).
- **Panels/cards:** asphalt card skewed 4 degrees, 6 px yellow top rule, two tape strips (concrete mid,
  45 degrees) at the top corners.
- **HUD:** score huge and centred at top in a black scoreboard box with yellow digits; best score
  small left ("BEST 42"); pause icon right. **Combo meter** a slanted bar under the score, filled with
  diagonal yellow/asphalt hazard stripes that scroll; heat colour steps yellow, orange, rim red.
- **Level select:** none (endless). The title screen is the poster: big stacked title, best score
  on a taped card, "PLAY" main button, settings icon. A tutorial ghost-hand flicks once on first run.
- **Game over:** a match-day poster card slams in: "FINAL" heading, score huge, swish count and best
  streak as stat rows, "NEW BEST" green stamp, "RUN IT BACK" main button, home secondary.
- **Pause:** screen dimmed to asphalt 70%, a yellow slash band across the middle with "PAUSED",
  resume / sound / music / vibration / home buttons below.

## Motion
- **Mechanical, stamped, fast:** `Quart.easeOut` / `Expo.easeOut`, 80 to 180 ms. UI never overshoots
  (no `Back` easing). Arrivals are **stamps** (scale 1.25 to 1.0 in 90 ms plus a 3 px, 80 ms shake)
  or **slanted wipes** (panel slides in along its 8-degree skew, 160 ms).
- Tap pop (house rule) 1.0 to 1.1 to 1.0 in 120 ms with `Quad`, not springy.
- **Only physical things bounce:** the ball (squash 0.85 on floor/board hits), the net (strings
  stretch down 18 px and settle), the rim (wobbles 2 degrees on a rim hit).
- Score counts up rapidly (flip counter, 300 ms). Swish: green "SWISH" stamp, white trail, 6 px shake.
- Idle: floodlight cone flickers 2% every few seconds, combo stripes scroll, hoop chain sways.
- Hoop relocation: hoop wipes out sideways (120 ms) and stamps in at its new spot (90 ms).

## Sound mood (Web Audio synth)
- **Bounce:** sine 120 to 55 Hz drop in 110 ms + 15 ms noise click (low-passed 2 kHz): rubber on concrete.
- **Rim:** two detuned triangles 620 + 931 Hz, 280 ms exponential decay, slight vibrato: steel clang.
- **Swish:** white noise band-passed 3 to 6 kHz sweeping down, 220 ms, soft attack.
- **Net/score:** shorter noise brush 120 ms + 90 Hz sine thump 80 ms.
- **Combo step:** square-wave blip rising one semitone per streak (start 440 Hz, 70 ms).
- **Miss / game over:** sawtooth 110 Hz buzzer 550 ms through a 900 Hz low-pass (arena horn).
- **Crowd (ambient, optional):** pink noise band-pass 400 to 1200 Hz, slow 0.2 Hz swell; swells up
  for 1 s on swish streaks of 3+. Music: a sparse 90 bpm kick/hat loop, off by mute.

## Ad spots this style suits (placeholder look + readability under an opaque square ad)
- **`ball` 256x256:** rubber-orange ball, black seams, 8 px asphalt outline, transparent corners. The
  game draws a **4 px yellow ring at radius 0.74 x display size** (encloses even a full square ad) plus
  a floor shadow and trail; hit circle from the slot, not alpha.
- **`hoop_sign` 512x128:** sponsor plate hung under the net, moving with the hoop: asphalt with a
  yellow stencil wordmark placeholder. The game draws its chalk frame and brackets, and draws the
  backboard, rim and net itself, so the hoop reads whatever the plate shows. (Was `backboard`.)
- **`mural_wall` 768x512:** flat spray mural: yellow and concrete blocks, hard stencil edges, drips,
  halftone dots. Game draws a 10 px asphalt frame plus tape strips around it; decor only.
- **`court_logo` 1024x256 (floor banner):** stencilled centre-court paint in chalk/yellow on concrete;
  game draws the chalk court lines on top at the edges so it stays "painted on the floor".
- **`court_bg` 1080x1920:** night concrete wall, chain-link pattern, floodlight cone, low brightness.
  The game lays an asphalt scrim at 45% over it, so any bright ad stays behind the play.

## Learned from (principles only, no assets copied)
- [daisyUI trend: Urbling](https://trends.daisyui.com/trend/urbling/): asphalt/concrete base with
  warning yellow, grit and stencil, solid high-contrast blocks behind calls to action, stamped/wiped motion.
- [daisyUI trend: Sports Brutalism](https://trends.daisyui.com/trend/sports-brutalism/): black/white
  plus a fluorescent reserved for live/win states, condensed caps, oversized numerals, slashes and hard wipes.
- [The Finals graphic art](https://ava.ead.domalberto.edu.br/finals-game-graphic-art): yellow as
  hi-vis vest / warning sign, not sunshine.
- [NBA 2K18 court design (Behance)](https://www.behance.net/gallery/58321249/NBA-2K18-Legendary-Court-Design):
  court art that reads as painted on concrete by a graffiti artist.
- [NBA Street (retro-replay)](https://retro-replay.com/db/gamecube/nba-street): tagged walls, chain-link,
  floodlit night courts as the street-ball setting.
- [Creative sports posters](https://graphicdesignjunction.com/2026/09/creative-sports-posters-experimental-typography/)
  and [ScoreVision trends](https://blog.scorevision.com/top-4-trends-for-sports-graphics-2025-2026):
  condensed type as the hero, numerals as design objects, poster layouts.
- [Playgama basketball roundup](https://playgama.com/blog/top-games/top-basketball-games-april-2026/):
  flick-to-shoot casual hoops keep one clear gesture and a visible trajectory hint.
- Asset library: Kenney UI Pack (rounded, glossy, blue) does not match; draw everything.
