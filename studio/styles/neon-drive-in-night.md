# Style card: Neon Drive-In Night

**Used by:** Drive-In Convoy (`drive-in-convoy`). Do not reuse for another hub game.

**Mood:** the film just ended and the whole car park wants to go home at once. A plum-black night lot
under a glowing screen, lit only by neon sign tubes and headlights. Warm, retro, a little giddy; the
satisfying part is a row of matching cars rolling out together like a parade.

**Differs from:** cozy-cafe-flat (daylight cream; this is night plum-black), riso-party-print (paper and
grain, no night; this is emissive tube light, no grain), street-court-hivis (asphalt grey + one yellow,
skewed block shadows, condensed caps; this is violet-black with a 5-neon family, round outlined tubes, no
skew, script marquee type), abyss-porthole-glow (blue gradient, soft round bubbles, slow viscous drift;
this is a top-down stall grid, hard neon strokes and flicker, quick convoy glides). Palette, shape, type
and motion all differ; both dark, but plum and neon-tube lit. Hub colour `#C6FF3D`.

## Palette
| Role | Hex | Use |
|---|---|---|
| Night lot | `#120B26` | background asphalt, scrim base |
| Screen glow | `#2A1A55` | the big screen frame fill, panel faces |
| Stall line | `#4A3A7A` | painted parking-bay lines, dividers (decor only) |
| Lime (primary) | `#C6FF3D` | main button face (ink text 14:1), convoy ring, hub colour |
| Lime shade | `#7FB000` | button under-layer, pressed state |
| Neon rose | `#FF3D81` | car colour A, danger/blocked flash (5.6:1 on Night lot) |
| Neon cyan | `#35E6FF` | car colour B, links, popcorn-bonus glint |
| Marquee amber | `#FFB020` | car colour C, coins, score digits |
| Violet | `#9B6BFF` | car colour D, secondary buttons outline |
| Mint white | `#F4FFF0` | car colour E (shown with a double ring), highlights |
| Cream text | `#FFF4E0` | all text on dark (15:1 on Night lot) |
| Ink | `#140A2A` | text on lime / amber / cyan fills |
Car colour is carried by the ring, plate and arrow the game draws, never only by the sprite; each colour
also has a plate mark (rose dot, cyan bar, amber triangle, violet ring, mint star) for colour-blind play.

## Shapes
- **Top-down grid:** bays 150 px square, painted lines 4 px `#4A3A7A`, a dashed lane in the middle.
- **Neon tube stroke:** every outline is a 6 px round-capped stroke in a neon colour, with a 14 px
  same-colour halo at 18% alpha under it. Panels are 24 px rounded rectangles, tube-outlined.
- **Cars:** rounded rectangles 110 x 150 px body inside the bay; a 14 px arrow chevron on the roof shows
  the exit direction. Touch target is the whole bay (150 px), never smaller.
- Screen frame at the top: a 3:2 rounded panel on two short posts, holding the poster; stars as 2 px dots.
- Buttons 460 x 120, icon buttons 100 x 100.

## Type (offline only)
- Marquee/title: `"Brush Script MT", "Segoe Script", "Snell Roundhand", cursive`, weight 700, 96 px,
  used only for the game name and "Convoy x3" call-outs.
- UI and numbers: `"Arial Rounded MT Bold", "Trebuchet MS", "Segoe UI", Roboto, sans-serif`, weight 700,
  caps for buttons with +2 px tracking, 40 px; score 72, combo 56, labels 28.

## UI patterns (Phaser Graphics only)
- **Main button:** lime rounded rect, `#7FB000` 6 px lower layer, ink caps label; press drops the face 6 px
  in 70 ms. **Secondary:** Night lot fill, 4 px violet tube outline plus halo, cream label.
- **Panels:** Screen glow fill, 4 px tube outline in the panel's accent, 18% halo; ticket-stub notch (two
  16 px circles cut at the side edges) on the game-over and pause panels.
- **Cars:** body filled with a darkened neon, 6 px ring in the car colour around the body, plate mark on the
  bonnet, roof arrow in cream. A convoy-ready group (touching, same colour, same way) gets a shared lime
  link line between them so the combo is visible before the tap.
- **HUD:** score top-left in amber digits; cars left as small bay icons top-right; convoy meter under the
  screen as 5 round bulbs that light lime; popcorn tally in a ticket-stub chip.
- **Pause:** scrim Night lot 80%, stub panel with resume / sound / music / home. **Game over:** the empty
  lot dims, "Show's over" in script, panel with cars cleared, best convoy, popcorn, New best amber ribbon, Again, home.

## Motion
- Quick and rolling: cars leave with `Cubic.easeIn` 350 ms to the exit edge; a convoy leaves with 60 ms
  stagger per car so they chain. UI uses `Cubic.easeOut` 200 ms; `Back.easeOut` (1.4) only for combo call-outs.
- Neon flicker: tube halos dip to 60% alpha for 80 ms at random 3 to 6 s intervals (pooled, max 6 lit).
- Blocked tap: car nudges 10 px toward its arrow and back in 140 ms, ring flashes rose, no shake of the camera.
- Convoy: headlight cones (additive, 20% alpha) sweep ahead of the cars; popcorn tub drops from the
  screen with a 2-bounce settle; coins arc to the score.
- Idle: screen poster pulses 1.00 to 1.02 over 3 s, stars twinkle, parked cars idle-hum with a 1 px bob.

## Sound (Web Audio synth)
- **Car out:** sawtooth 90 to 220 Hz sweep, 260 ms, lowpass 700 Hz (engine pull-away), quiet.
- **Convoy:** square arpeggio C5-E5-G5 +1 note per extra car, 70 ms each, plus triangle horn 330 Hz, 200 ms.
- **Blocked:** square 160 Hz, 90 ms, then 120 Hz, 90 ms (dull honk).
- **Popcorn/coin:** triangle 1320 Hz 40 ms blip; coin sine 988 to 1318 Hz, 120 ms.
- **Game over:** sawtooth 400 to 90 Hz, 700 ms, lowpass closing (projector winding down).
- **Music:** 104 bpm surf-rock loop, two detuned triangles for the twang line over a soft sine bass, quiet.

## Ad spots this style suits
- **`car` 256x256:** drawn at 110 px inside the bay with the colour ring, plate mark and roof arrow around
  it, so a brand picture still shows which colour and direction it is; a 30% Night lot scrim sits behind.
- **`poster` 768x512:** fills the big screen inside the 3:2 frame with a tube outline and a soft glow
  spill on the lot below; the screen is the premium spot, never covered by HUD.
- **`popcorn` / `coin` 256x256:** shown on a round Screen glow disc with a thin tube ring, 96 px for the
  reward drop, so bright ads read on the dark lot. The backdrop is never an ad.

## Learned from (principles only, no assets copied)
- [Douglas Auto Theatre sign, c.1955 (The Henry Ford)](https://www.thehenryford.org/collections-and-research/digital-collections/artifact/154823): oversized readable sign lettering as wayfinding and glow against the night.
- [Drive-in marquee illustration (People's Graphic Design Archive)](https://peoplesgdarchive.org/item/18144/a-night-at-the-belmont-drive-in-a-nostalgic-glimpse-into-1950s-cinema): bold marquee framing, bulbs and script.
- [Skylark's drive-in branding (portfolio)](https://brandelledesignscvccagd.myportfolio.com/skylarks): concession packaging and a single pattern tying the identity together.
- [Vintage ticket stub guide (4over4)](https://www.4over4.com/kit/movie-theater-bundle): the stub is the kept half, so it gets its own design; used for the panel notch.
