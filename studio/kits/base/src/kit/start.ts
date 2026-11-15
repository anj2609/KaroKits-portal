// KIT CORE. Starts a Game Hub game. Only what is the same for every game lives in the kit:
//   - AdForge: wait for window.AdForge (bounded) and patch Phaser's loader, so every
//     this.load.image(key, url) whose key carries an ad loads that ad (adforge.ts)
//   - the Game Hub: pause/resume with the app, exit to the hub (hub.ts)
//   - a portrait canvas sized to the phone's shape, scaled to fit
//   - the checks' hook on window.game (testing.ts)
// Everything a player sees or hears (title, menus, buttons, fonts, sounds, effects, game over)
// belongs to the game itself, designed from its own brief and art bible. See KIT.md.
import * as Phaser from 'phaser';
import { startAdForge } from './adforge';
import { watchBack, watchLifecycle } from './hub';
import { installHook } from './testing';

/** Game width in game units. Every game is portrait and 720 wide; draw in these units. */
export const W = 720;
/** Game height: follows the phone's shape (16:9 to 22:10 portrait), so FIT leaves no bars. */
export const H = Math.round(W * Math.min(2.2, Math.max(1.6, (window.innerHeight || 1280) / (window.innerWidth || 720))));

export interface GameSetup {
  /** The game's hub id, which is also its AdForge app ID (e.g. "slice"). */
  id: string;
  /** The game's own scenes, first one starts. Name them as you like. */
  scenes: Phaser.Types.Scenes.SceneType[];
  /** The game's home scene (normally the title). Back there returns to the hub; Back anywhere else
   *  comes back here unless the scene handles it with onBack(). Default 'title' (else the scene after boot). */
  home?: string;
  /** Page/canvas colour behind the game while it loads. */
  background?: string;
  /** Extra Phaser config (physics, render options...). */
  phaser?: Partial<Phaser.Types.Core.GameConfig>;
}

let gameId = '';
/** The running game's id (for save keys and the like). */
export const currentGameId = (): string => gameId;

/** Waits for AdForge (at most ~1.5 s), then starts Phaser with the game's scenes. */
export async function startGame(setup: GameSetup): Promise<Phaser.Game> {
  gameId = setup.id;
  await startAdForge();
  const game = new Phaser.Game({
    type: Phaser.AUTO,
    parent: 'game',
    width: W,
    height: H,
    backgroundColor: setup.background ?? '#000000',
    scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH },
    input: { activePointers: 2 },
    ...setup.phaser,
    scene: setup.scenes,
  });
  watchLifecycle(game);
  watchBack(game, setup.home ?? 'title');
  installHook(game);
  return game;
}
