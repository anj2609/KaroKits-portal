# Style card: Cozy Café Flat

**Used by:** Pipe Pour (`pipe-pour`). Do not reuse for another hub game.

**Mood:** a quiet corner table in a warm café at 4 pm. Calm, tactile, satisfying. Nothing shouts.

## Palette
| Role | Hex | Use |
|---|---|---|
| Cream (page) | `#FBF3E6` | background, panels |
| Latte (surface) | `#F1E0C5` | cards, empty board cells |
| Walnut | `#6B4A33` | board tray, titles, icons on light |
| Walnut dark | `#4A3222` | board tray edge, shadows, text |
| Terracotta tile | `#E59A4B` | sliding tiles |
| Terracotta dark | `#B86E2A` | tile bottom edge |
| Groove | `#7A4E2C` | pipe channels cut into tiles |
| Water | `#4FB3D9` / light `#A6E3F7` | water in pipes, cup fill |
| Sage (primary action) | `#8DB48E` / dark `#5F8A61` | main buttons, fixed tiles |
| Gold | `#F4C04E` / dark `#C99526` | stars, coins |
| Ink | `#3B2A1E` | body text |

## Shape language
- Big **rounded squares** (corner radius about 18% of the side), flat fills, one soft top highlight
  (white at 18%), and a solid darker **bottom edge** (6% of height) instead of drop shadows:
  objects feel like chunky wooden or ceramic pieces sitting on a tray.
- The board is an **inset walnut tray** with rounded corners, a 10 px darker rim, cells in latte.
- Pipes are **grooves cut into the tiles** (darker channel with a 2 px lighter lip), not tubes on top.
- No outlines on objects; contrast comes from the edge colour.

## Typography
- Rounded, heavy sans: `"Nunito", "Arial Rounded MT Bold", "Varela Round", system-ui`, weight 800 to 900.
- Titles in walnut with a cream 6 px stroke; numbers big and friendly; body text in ink.

## UI patterns
- **Buttons:** rounded-square or pill, sage for the main action, terracotta for secondary, cream
  for quiet ones. Press = the face sinks onto its bottom edge (4 px) and back. Icons in cream.
- **Top bar:** level name left ("Level 7"), moves counter centre, a 3-star target right.
- **Bottom bar:** round icon buttons: home, levels, restart, hint.
- **Level select:** a grid of latte tiles, 4 per row, each showing its number and 0 to 3 gold stars;
  locked levels are walnut with a small lock; the next playable level gently breathes.
- **Panels:** cream cards with walnut text, a ribbon header in terracotta for wins.

## Motion
- Soft and springy: 160 to 220 ms, `Back.easeOut` (overshoot about 1.2) for things arriving,
  `Sine.easeInOut` for idle loops. Tiles slide in 120 ms with a 2-frame squash on landing.
- Water travels tile to tile at about 0.3 s per tile, the cup fills last, then stars pop in one by one.

## Sound mood
- Wooden: a soft low "tock" for a slide (short sine with a click of filtered noise).
- Water: a gentle gurgle/pour (band-passed noise sweeping down).
- Win: a short warm marimba-like jingle (triangle waves, pentatonic, 4 to 5 notes).
- Music: optional, very quiet lo-fi chord pad; off by default is fine.

## Ad spots this style suits
Drinkware and café items read naturally as products: the cup or glass at the end of the pipe, the
tap/dispenser, a poster on the café wall, a ribbon banner on the win card, the café backdrop.

## Learned from (principles only, no assets copied)
- Cozy café UI kits: warm walnut wood, parchment/cream surfaces, sage and gold accents
  ([Hearthleaf](https://nexavisuals.artstation.com/store/bDNkd/hearthleaf-cozy-cafe-ui-complete-collection),
  [cozy farming kit](https://gamedev.net/forums/topic/720088-cozy-farming-ui-kit-2d-ui-asset-pack-with-interactive-demo)).
- Café design tokens: cream `#fbf6ee` and warm tan surfaces, flat elevation
  ([open-design café](https://open-design.ai/systems/cafe/)).
- Level select: show stars and completion on every tile, make unlocking feel rewarding, keep the UI
  in the game's theme, group levels in sets ([gamedeveloper.com](https://gamedeveloper.com/art/polishing-a-level-select-screen-process-and-implementation),
  [Paint Match](https://itch.io/devlog/540857/paint-match-v6-informative-level-selector.amp),
  [Oceans Away](https://gatorsoup.itch.io/oceans-away/devlog/570375/designing-a-level-select-screen)).
- Reference screenshot from the user: an orange sliding-pipe tile puzzle (chunky tiles on a dark
  tray). Pipe Pour keeps the idea of grooves in tiles but uses its own palette, layout and UI.
