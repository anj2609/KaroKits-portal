# AdForge game SDKs

Games list their ad-able sprites in an `adforge-game.json` (see `backend/scripts/register_game.py`); AdForge makes
each one a **sprite** slot, and the ad booked on it *replaces* that sprite, fitted inside the sprite's own size.

| Folder | For | How a game uses it |
|---|---|---|
| `js/adforge-game.js` | Phaser 3 / any HTML5 game | `await AdForge.ready(); AdForge.patchPhaser(Phaser);` before `new Phaser.Game(...)`. Or `AdForge.sprite(key, defaultUrl)` by hand. |
| `flame/` | Flutter Flame games (web build) | `await AdForgeFlame.apply(images, ['apple.png', ...]);` at the top of `onLoad`, before any `loadSprite`. |

In the game hub, the hub injects `js/adforge-game.js` (copied to `game-hub/assets/hub/adforge.js`) and
`window.ADFORGE_CONFIG = {server, appId}` into every game page, with the game's hub id as its AdForge app ID.
The Flame adapter reads that same injected library, so it only works inside the hub (or any page that loads it).

Manifest:

```json
{ "name": "Brick Breaker", "engine": "phaser",
  "sprites": [ { "key": "paddle", "label": "Paddle", "group": "Paddle", "file": "sprites/paddle.png" } ] }
```

`key` is the name the game loads the sprite under; `file` is the game's own picture of it (the preview, and the size
the ad is fitted into). Register or re-register (new build) with:

```bash
cd backend && .venv/Scripts/python scripts/register_game.py --app-key brick-breaker --name "Brick Breaker" --dir D:/brick-breaker/adforge --password '<ADMIN_PASSWORD>'
```

Swaps happen when the game loads its sprites (start or restart), not mid-play. Ads are fetched once, checked against
their SHA-256, fitted, and cached in localStorage; "Stop" in AdForge removes them at the next game start.
