# Style card: Marquee Velvet Gloss

**Used by:** Popcorn Panic (`popcorn-panic`). Do not reuse for another hub game.

The minute before the film in a warm cinema lobby: deep velvet, a ring of marquee bulbs, a hot pan
glowing at the centre. Kernels are wet-looking candy gloss; popcorn bursts are soft, fluffy and cream.

**Differs from:**
- cozy-cafe-flat: dark velvet/ember not cream/walnut (light/dark, palette); glossy domes with specular spots not matte rounded squares (shape); wide-tracked geometric caps not rounded sans (type); bulb chase and burst not soft springs (motion).
- street-court-hivis: burgundy/amber/cream, no hi-vis yellow-on-asphalt (palette); round bulbs and ovals not skewed slabs, no block shadows (shape); geometric deco caps not condensed caps (type); glow pulses not stamps (motion).
- riso-party-print: dark lit room not paper daylight (light/dark); glossy 3D-ish shading not flat misprinted inks, no grain (shape); deco sans not heavy serif (type); bulb flicker not paper drift (motion).

## Palette
| Role | Hex | Use |
|---|---|---|
| Velvet (primary, page) | `#4A0E1C` | background, curtain sides |
| Velvet deep | `#2A0711` | vignette, panel fill, pan rim shadow |
| Carpet plum | `#5E1F4A` | lobby floor band, quiet buttons |
| Pan ember | `#7A2A12` / hot `#E8501E` | pan floor; hot glow as heat rises |
| Marquee gold (action) | `#FFC83D` | main buttons, bulbs lit, score; text on it `#2A0711` (10:1) |
| Bulb off | `#8A5A2B` | unlit bulbs |
| Butter cream | `#FFF1D6` | popcorn fluff, body text on velvet (14:1) |
| Kernel red | `#E5243B` | kernel_red body, glint `#FF9AA5` |
| Kernel gold | `#FFB020` | kernel_gold, glint `#FFE49A` |
| Kernel blue | `#2F7BFF` | kernel_blue, glint `#A9CBFF` |
| Kernel green | `#2FBF71` | kernel_green, glint `#B2F0CE` |

Kernel colours differ by hue AND by a stamped mark (dot, ring, bar, diamond) for colour-blind play.
Gold kernels stay distinct from the gold UI by sitting only inside the pan, never on buttons.

## Shapes
- Kernels: glossy ovals (width 0.85 x height 1.0 of a cell), dark-edge rim 3 px, a white specular
  ellipse at upper left (35% alpha) and a soft darker lower half. Candy-coat look, no outlines.
- Pan: a big round-cornered dark iron tray with an ember glow at the bottom edge; cells are implicit.
- Bulbs: 10 px circles in a rounded-rectangle ring around the HUD and panels (every 24 px).
- Popcorn bursts: clusters of 3 to 5 overlapping cream circles with warm `#F2C14E` shading.
- Panels: scalloped-top ticket shapes (semicircle notches left and right), never plain boxes.

## Type
- Wide geometric caps: `"Futura", "Century Gothic", "Avenir Next", "Trebuchet MS", sans-serif`, weight bold,
  letter-spacing 3 to 6 px for titles. Score 44 px gold; labels 16 to 20 px cream; titles 34 px.
- Numbers in the same face, tabular; floating combo text 28 px with a velvet-deep 5 px stroke.

## UI patterns
- **Buttons:** marquee-gold pill, dark text, a ring of 2 px bulbs dots around the edge via `fillCircle`; press
  dims the bulbs and drops the face 3 px. Secondary: carpet plum pill with cream text.
- **HUD:** top marquee strip (rounded rect, velvet deep, bulb ring) holding score centre, 60 s timer as a row
  of 12 bulbs going dark every 5 s, best score left. Bucket (`popcorn`) bottom-centre fills with cream
  circles; `drink_can` shows combo bonus at right, `ticket` stub slides in per wave, `coin`/`star` on results.
- **Heat:** each group carries a heat ring (arc via `lineStyle`/`arc`) growing from gold to red; at full it self-pops.
- **Pause:** velvet-deep 80% overlay, ticket panel with Resume (gold), Restart, Home (plum).
- **Game over:** ticket stub panel "SHOW'S OVER" with score, stars (gold `fillStar`), best, Play Again.

## Motion
- Tap pop: kernel scale 1 to 1.25 in 70 ms, then burst into fluff that flies to the bucket along an arc, 350 ms `Cubic.easeOut`.
- Neglected group: shake 2 px at 12 Hz as heat rises; self-pop 120 ms flash, chain triggers 90 ms apart.
- Refill: kernels drop with `Bounce.easeOut` 260 ms; bulbs chase left to right at 120 ms steps while idle.
- Combo tiers (x2, x3, x5) brighten the marquee bulbs; screen shake max 3 px, skippable (never block input).

## Sound (Web Audio)
- Pop: triangle 520 Hz to 900 Hz, 80 ms plus 30 ms noise burst; pitch rises one pentatonic step per chain link.
- Self-pop: square 300 Hz to 150 Hz, 100 ms, quieter, dull.
- Bucket drop: sine 660 Hz, 60 ms, soft "plink"; rate scales with group size.
- Combo bonus: three triangle notes 523/659/784 Hz, 90 ms each, drink can fizz noise 150 ms.
- Wave ticket: sawtooth bell 880 Hz decaying 400 ms, filtered.
- Game over: sine 392 to 196 Hz glide, 500 ms.

## Ad spots
Everything sits on dark velvet, so any product reads bright. Frame ads as a poster in a lobby light-box
(bulb ring around a rounded rect), a ticket-stub banner, or as a snack-bar combo item beside the bucket.
Keep kernels and ad away from each other with a 12 px velvet-deep gutter; sprites get a 3 px cream rim.

## Learned from (principles only, no assets copied)
- [Dezeen: 1920s-style cinema](https://www.dezeen.com/?p=2333848): burnt orange, red velvet, dark carpet palette.
- [Curzon Victoria](https://www.onofficemagazine.com/interiors/curzon-victoria-by-afroditi-krassa): framed large bulbs as the lobby light.
- [Retro striped popcorn boxes](https://promotionalproductinc.com/vintage-style-open-top-popcorn-box): scalloped edge, single-word label.
- [Tap-blast app listings](https://apps.apple.com/us/app/-/id6759859679): rising scale per chain link, escalating feedback.
- [Pop Ball Blast](https://kaijo98.itch.io/easy-ball): reward scales with group size, so show group size clearly.
- [Stack & Blast](https://apps.apple.com/us/app/-/id6759009763): colour-blind symbols on pieces, separate sound toggle.
