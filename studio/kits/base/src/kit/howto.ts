// KIT CORE. The how-to-play screen's FLOW, the same in every game (its LOOK is the game's own):
//   - the game has a scene with the key 'howto' (HOWTO): 2 or 3 steps from the brief's "How to play",
//     each one line with a small picture drawn from the game's own sprites, and ONE big button
//     (Play / Got it) whose game object is named 'play' (setName('play')) and which calls closeHowto(this);
//   - the title's Play calls playOrHowto(this): before the player's FIRST round it goes to 'howto'
//     first, then on to the round; once the player has closed it, it never shows by itself again
//     (saved with the kit's Store);
//   - the title has a small '?' button, its game object named 'help', that calls openHowto(this):
//     the how-to screen any time, and its button comes back to the title.
// The how-to scene defines no onBack: Back there returns to the title (kit). The kit's @boot test
// checks all of it on fresh storage.
import type * as Phaser from 'phaser';
import { Store } from './save';
import { currentGameId } from './start';

/** The how-to-play scene's key. */
export const HOWTO = 'howto';

const store = (): Store<{ seen: boolean }> => new Store(`${currentGameId() || 'game'}.howto`, { seen: false });

/** True once the player closed the how-to screen (it then no longer shows before a round). */
export const howtoSeen = (): boolean => store().load().seen;

/** The title's Play: the how-to screen first if the player never closed it, else straight to the round. */
export function playOrHowto(scene: Phaser.Scene, play = 'play', data?: object): void {
  if (!howtoSeen() && scene.game.scene.getScene(HOWTO)) scene.scene.start(HOWTO, { next: play, data });
  else scene.scene.start(play, data);
}

/** The title's '?' button: the how-to screen; its button comes back here. */
export function openHowto(scene: Phaser.Scene): void {
  scene.scene.start(HOWTO, { next: scene.scene.key });
}

/** The how-to screen's big button: remembers it was seen and goes on (to the round, or back to the title). */
export function closeHowto(scene: Phaser.Scene): void {
  store().update({ seen: true });
  const d = (scene.scene.settings.data ?? {}) as { next?: string; data?: object };
  scene.scene.start(d.next ?? 'play', d.data);
}
