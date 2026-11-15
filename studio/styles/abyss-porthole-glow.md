# Style card: Abyss Porthole Glow

**Used by:** Rare Answer Dive (`rare-answer-dive`). Do not reuse for another hub game.

**Mood:** a quiet one-thumb dive in a small yellow sub. The screen is a brass-rimmed porthole onto
water that darkens as you sink; everything friendly is a light source (bubbles, lamp, treasure).
Hushed, curious, a little bit of awe at the bottom, never scary.

**Differs from:** cozy-cafe-flat (warm cream/walnut, flat daylight; this is cold navy and emissive),
riso-party-print (paper, spot inks, grain, serif; this is glass, glow and no grain), street-court-hivis
(asphalt + hi-vis yellow, skewed block shadows, condensed caps; this has yellow only as one small hero
on deep blue, round shapes, no skew, no hard shadows). Also differs from the unnamed bright-cartoon and
Lantern Slash looks in palette (blue-teal, no red/gold festival), light (dark-to-darker, emissive) and
motion (slow viscous drift, sonar pings). Hub colour `#FFD23F`.

## Palette
| Role | Hex | Use |
|---|---|---|
| Shallows | `#1B6FA8` | top of the water gradient at depth 0 |
| Deep | `#0A2A5E` | mid gradient, panel faces |
| Abyss | `#040B1F` | bottom gradient, scrim, backgrounds at depth |
| Sub yellow (primary) | `#FFD23F` | sub body, main button face (ink text 11:1), hub colour |
| Sub shade | `#C98F00` | sub underside, pressed button, rim shadow |
| Bio cyan | `#4FE3E0` | bubble glow, correct tap ring, links, sonar rings |
| Rare violet | `#B58CFF` | rare-answer glow and "RARE" tag (6.9:1 on abyss) |
| Coral | `#FF6B5A` | wrong tap, lives lost, danger (6.8:1 on abyss) |
| Mint | `#6EF2B0` | correct flash, NEW BEST |
| Foam text | `#EAF6FF` | all text on dark (13:1 on Deep) |
| Mist text | `#8FB4D6` | labels, depth numbers (6:1 on Deep) |
| Ink | `#06142E` | text on yellow/cyan buttons |
The gradient is baked once into a canvas texture (3 stops: Shallows, Deep, Abyss) and scrolled; it
darkens by depth, so keep text on panels, never straight on water.

## Shapes
- **Circles and soft ovals everywhere.** Bubbles are circles; buttons are full pills; panels are
  portholes or 28 px rounded glass slabs. No skew, no hard corners, no hatch.
- **Glow, not shadow:** each light is 3 stacked fills (alpha 0.10, 0.18, 0.35) at 1.6x, 1.25x, 1.0x
  radius, additive blend. Panels get a 4 px `#0A2A5E` rim and a 2 px cyan inner line at 40%.
- Depth gauge: a thin vertical ruler on the left edge, ticks every 50 m, small yellow marker.
- Touch targets: main 440 x 116, icon 96 x 96, bubble hit radius 1.2 x visual, min bubble 150 px.

## Type (offline only)
- Display: `"Trebuchet MS", "Segoe UI", "Noto Sans", Roboto, system-ui, sans-serif`, weight 700,
  sentence case, +0.5 px tracking. The trivia prompt is Display, wrapped to 2 lines max.
- Numbers/depth: `"Consolas", "Courier New", "Droid Sans Mono", monospace`, weight 700, reads as a gauge.
- Sizes: title 96, prompt 44, bubble answer 30 (auto-shrink to 22), score 72, depth 32, button 40.

## UI patterns (Phaser Graphics only)
- **Main button:** yellow pill, `#C98F00` 6 px lower layer, ink label; press slides face down 6 px in
  70 ms. **Secondary:** Deep pill, 3 px cyan outline, foam label. **Icon:** 96 px circle, Deep fill,
  cyan ring, glyph in foam lines.
- **Prompt panel:** a wide glass slab at top (Deep at 85%, cyan hairline) holding the question; a
  new prompt wipes in as a sonar ring expanding from the sub.
- **Answer bubbles:** circles with a radial highlight (white 30% arc top-left), cyan glow; the answer
  text sits in the middle on a Deep disc at 70% so any ad behind stays readable. Rare answers get
  violet glow and a tiny diamond mark, shown only after the tap (the player must not see rarity first).
- **HUD:** score top-right in mono; 3 lives as three small porthole rings top-left (cyan, a miss turns
  one coral with a crack line); prompt counter "2/5" as five dots under the prompt; depth gauge left.
- **Title:** sub bobbing over dark water, title, Play pill, best depth. **Pause:** abyss scrim 80%, a
  porthole-ring panel with resume / sound / music / home. **Game over:** the sub settles on the sea
  floor, panel shows depth reached, score, rare count, gem tally, "New best" mint ribbon, Again, home.

## Motion
- Viscous and slow: `Sine.easeInOut` for drift, `Cubic.easeOut` 220 ms for UI, `Back.easeOut` (1.2)
  only for the correct-pop and gem reveal. Nothing snaps; nothing bounces hard.
- Bubbles rise with a 6 px sine wobble (period 2 to 3 s), 1.0 to 1.03 breathing. Wrong-answer bubbles
  get no hint.
- **Correct pop:** bubble swells 1.0 to 1.15 in 70 ms, bursts to 8 small cyan micro-bubbles that
  float up; mint ring 220 ms. **Rare:** same plus the sub dives 90 px in 600 ms `Sine.easeInOut`,
  lamp cone widens, background gradient scrolls darker, camera shake 0.
- **Wrong:** bubble pops into coral specks, screen vignettes coral 8% for 120 ms, 5 px shake, life ring cracks.
- Idle: sub bobs 4 px/3 s, plankton specks drift (pooled, 24 max), light shafts sway at 4% alpha.

## Sound (Web Audio synth)
- **Correct:** sine 520 to 880 Hz glide, 140 ms, soft attack, plus bubble "blip" (sine 1200 Hz, 30 ms).
- **Rare correct:** triangle arpeggio E5-G#5-B5-E6, 70 ms each, 250 ms lowpassed echo; then low sine 110 Hz sub-boom 400 ms.
- **Wrong:** sine 300 to 140 Hz, 260 ms, with 7 Hz vibrato, quiet.
- **Sonar ping (new prompt):** sine 1000 Hz, 600 ms exponential decay, 180 ms delay tap.
- **Game over:** sawtooth 180 to 70 Hz, 700 ms, lowpass 800 Hz closing.
- **Music:** slow 76 bpm pad (two detuned triangles, A minor to F), faint filtered-noise water bed; deeper = lower lowpass cutoff.

## Ad spots this style suits
- **`balloon` 256x256 (the answer bubble):** game draws a glow and a thin cyan ring at 0.7 x display
  size, round-masked so any ad reads as an object inside a bubble; answer text goes on a Deep disc
  beneath the ad's lower third, never on it. The ad's own transparency is kept.
- **`mascot` (sub pilot):** shown in the sub's porthole circle (yellow rim, glass shine arc on top).
- **`lantern` (sub lamp):** placed at the sub's nose with an additive light cone behind it.
- **`gem` (treasure):** appears on a small seabed rock with a 3-layer cyan/violet glow behind it.
- Any square ad is framed with a 4 px cyan ring and 30% abyss scrim behind, so bright ads stay readable.

## Learned from (principles only, no assets copied)
- [Bioluminescence palette (ihatecolors)](https://ihatecolors.pages.dev/palette/bioluminescence): near-black navy water with teal glow as the one accent family.
- [In Other Waters interview (AV Club)](https://www.avclub.com/in-other-waters-developer-interview): a two-colour palette (sea turquoise + saturated gold) makes a game recognisable.
- [Underwater HUD concept (Notion)](https://app.notion.com/p/HUD-Under-Water-Immersive-UX-Concept-2e4ba50a6ad481bf84d2d99982212a7e): UI embedded in glass, edge fade for stress.
- [Bathysphere dives (Slate)](https://www.slate.com/blogs/the_eye/2015/09/02/the_bathysphere_and_the_discovery_of_deep_sea_marine_life_on_99_percent.html): the porthole view and depth-as-wonder framing, from 1930s dive history.
