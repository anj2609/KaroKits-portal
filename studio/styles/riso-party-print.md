# Style card: Riso Party Print

**Used by:** Pop Rush (`pop-rush`). Do not reuse for another hub game.

**Mood:** a sunny afternoon party sky, printed as a three-ink risograph poster on warm paper: flat spot
inks, a little grain, layers nudged out of register. Handmade, cheerful, slightly imperfect, never glossy.

**Differs from:** every hub card in palette family (spot-ink teal + grape + tangerine on paper, no hot
pink, no hi-vis, no café cream-walnut), shape language (flat ink shapes with a 6 px offset "misprint"
layer, no bevels, no rounded cartoon panels, no skew), type character (heavy serif, sentence case) and
motion (paper-light drift and flutter, not springy or stamped). Daytime, no lanterns, no festival motifs:
not Lantern Slash. Hub colour `#00897B`.

## Palette (spot inks on paper; overlaps use multiply)
| Role | Hex | Use |
|---|---|---|
| Paper | `#FBF4E4` | page, panel faces, under-layer of the sky |
| Sky ink (light) | `#BFE3E0` | sky flood, halftone fading to paper near the bottom |
| Teal ink (primary) | `#00897B` | main button, title, score, ring colour 1 (white text 4.6:1) |
| Teal deep | `#005F56` | misprint offset of teal objects, pressed button |
| Grape ink (secondary) | `#5B3F8F` | secondary button, headings, ring colour 2 |
| Tangerine ink | `#FF7A33` | ring colour 3, confetti, "+1" pops |
| Mint ink | `#86D6B9` | ring colour 4 (light), clouds' shadow layer |
| Brick red ink | `#D9412F` | ring colour 5, miss marks, danger |
| Gold ink | `#F5B700` / deep `#B98500` | golden balloon ring, halo, "+5", stars, NEW BEST |
| Ink (text) | `#2A2140` | body text, outlines, icons (14:1 on paper) |
| Success | `#2F9E5B` | "new best" ribbon, combo streak tick |
Ring set is chosen by **lightness steps** (mint light, gold light, tangerine mid, teal mid-dark, red
mid-dark, grape dark) so they stay apart in greyscale; ordinary balloons all score 1, so no rule rides
on a ring colour. Gold is identified by halo + "x5" tag + sparkle, never by colour alone.

## Shape language
- **Flat ink shapes, no gradients, no gloss.** Every object is drawn twice: a darker or second-ink copy
  offset **+6 px right, +4 px down** (the misprint), then the main shape. Overlaps tint by multiply.
- Outlines: **4 px ink `#2A2140`** on UI and balloon rings; clouds and decor have no outline.
- Corners: panels are **paper tickets** with 10 px corners and a punched-hole or zigzag (pinking-shears)
  edge on one side; buttons are full pills only for the main action, others 14 px corners.
- Texture: a fixed 1-bit grain/halftone canvas texture (made once at boot, 256 px tile, 6% ink) over
  panels and sky; never per frame. Lighting: none, flat print; "depth" only from the misprint offset.
- Touch targets: main 420 x 112, secondary 300 x 96, icon 96 x 96; balloon hit circle 1.15 x radius.

## Typography (offline only)
- Display stack: `"Rockwell Extra Bold", Rockwell, "Georgia", "Noto Serif", "Droid Serif", serif`,
  weight 900 (Android WebView resolves `serif` to Noto Serif Bold). **Sentence case**, slight +1 px tracking.
- Body/numbers: `"Trebuchet MS", "Segoe UI", Roboto, system-ui, sans-serif`, weight 700, tabular digits.
- Sizes: title 112, score 96, heading 52, button 40, body 28 px.
- Title and score get the misprint: a teal-deep or grape copy offset 5/4 behind, no stroke, no blur.
  Button labels: paper on teal/grape, ink on paper; no strokes anywhere else.

## UI patterns (all Phaser Graphics; no asset pack fits)
- **Main button:** teal pill, 4 px ink outline, teal-deep misprint 6/4; press = face slides onto the
  misprint (translate 6/4, 70 ms) and the grain shifts; release returns with `Sine.easeOut`.
- **Secondary:** paper face, grape 4 px outline, grape label, grape misprint. **Icon:** 96 px paper circle,
  ink outline, glyph drawn in ink lines (pause bars, speaker, house); press = misprint closes.
- **Panels:** paper tickets with a zigzag top edge, ink outline, grain overlay, grape heading.
- **HUD:** score big top-centre in teal serif with misprint; "Best 37" small ink text top-left;
  **3 lives as three little balloon-knot marks** top-right (ink outline, filled teal); a miss turns
  one into a red "x" print that wobbles in. Pause icon under the lives. Top banner sits below HUD.
- **Endless, no level select.** Title = party poster: stacked title, best score on a ticket, Play pill,
  settings icon; a ghost finger taps a slow balloon once on first run.
- **Game over:** ticket card drifts down: "Party's over" heading, score huge, golden pops count,
  gold "New best" stamp, "Again" main, home secondary. **Pause:** paper scrim 80%, ticket with
  resume / sound / music / vibration / home.

## Motion
- **Light paper personality:** `Sine.easeInOut` drift, `Cubic.easeOut` arrivals 180 to 260 ms,
  `Back.easeOut` (1.4) only for score pops and the golden burst. UI panels drift in, never bounce.
- Balloons rise with a 2 to 4 px sideways sine sway (period 1.6 to 2.4 s) and the string trails.
- **Pop:** balloon scales 1.0 to 1.18 in 60 ms, vanishes into 10 to 14 confetti scraps (pooled, ink
  colours, flutter rotate + fall), a ring "ink splash" circle expands and fades 200 ms, 3 px shake.
- **Score fly:** "+1" (tangerine) or "+5" (gold, larger) rises then curves to the score in 380 ms
  `Quad.easeIn`; score punches 1.0 to 1.12 to 1.0 in 120 ms.
- **Miss:** escaping balloon fades at the top, a life mark flips to red "x", 6 px horizontal shake
  150 ms, sky tints red ink 8% for 120 ms. Transitions: a paper sheet wipes down (280 ms `Cubic.easeInOut`).
- Idle: clouds slide 4 px/s, misprint offset breathes +-1 px on the title every 3 s.

## Sound mood (Web Audio synth)
- **Pop:** 20 ms white noise burst high-passed 1.5 kHz + sine 900 to 300 Hz drop in 60 ms; pitch +-8% random.
- **Golden pop:** the pop plus a triangle arpeggio C6-E6-G6-C7, 50 ms each, light delay 120 ms.
- **Miss:** slide whistle down, sine 700 to 250 Hz over 350 ms with 6 Hz vibrato, soft.
- **Game over:** party-horn deflate: sawtooth 220 to 110 Hz, 600 ms, low-pass 1.2 kHz closing.
- **Button:** paper tick, 12 ms band-passed noise at 3 kHz + 8 ms sine 1.2 kHz.
- **Music loop:** 112 bpm ukulele-ish plucks (triangle, short decay) on I-V-vi-IV, a soft kick on 1
  and 3, hand-clap noise on 2 and 4; tempo steps up 4 bpm every 15 s of a run; mutable.

## Ad spots this style suits
- **`balloon` 256x256:** placeholder is a flat ink balloon with misprint and a small highlight dot.
  The game draws **around** it, never behind: a 5 px ring-colour outline at radius 0.72 x display size
  (encloses a full square ad), the knot triangle below the ring and the wavy string in ink. Golden:
  the same plus a dashed gold starburst halo at 0.9 x size that slowly rotates, and an "x5" ticket tag.
- **`top_banner` 1024x256:** a pennant/ticket strip across the sky; the game draws its ink frame, a
  zigzag bottom edge and two pegs/strings holding it, so any ad reads as a printed party banner.
- **`sky_backdrop` 1080x1920:** sky ink halftone, clouds, paper grain. The game draws a paper scrim at
  35% plus its own cloud layer on top, so a bright ad stays behind balloons and HUD.

## Learned from (principles only, no assets copied)
- [Risograph design system (ggprompts)](https://ggprompts.github.io/htmlstyleguides/styles/risograph.html):
  2 to 3 spot inks with multiply overlap, bold borders and offset shadows as the UI depth.
- [Riso Club (uxpilot)](https://uxpilot.ai/labs/creative-direction-playground/riso-club): one layer
  nudged out of register as the signature, halftone screen on flat shapes.
- [Oxford Green Print, Design for Riso](https://oxfordgreenprint.com/home/design-for-riso/): keep
  misregistration small or it looks wrong, so text stays crisp and only the offset copy moves.
- [Pixune casual game art](https://pixune.com/blog/casual-game-art/): instant readability, warm accents
  for targets on a cool, calm field.
- [Balloon Pop on the App Store](https://apps.apple.com/app/id6759221947): balloon poppers rely on clear
  special balloons and speed-up as a run goes on; the golden one must shout through shape, not hue.
- Asset library: Kenney-style glossy UI packs clash with flat ink print; draw everything.
