// Demo how-to-play scene: deliberately plain. A real game draws its own (its style, its sprites),
// with the 2 or 3 steps of its brief's "How to play". Kit contract (KIT.md 11): key 'howto', one big
// button named 'play' that calls closeHowto(this); no onBack (Back returns to the title).
import * as Phaser from 'phaser';
import { H, W, closeHowto } from '../kit';

const STEPS = [
  'Tap the target to score.',
  'It jumps somewhere new: chase it.',
  'The round ends after 15 seconds.',
];

export class Howto extends Phaser.Scene {
  constructor() { super('howto'); }
  create() {
    this.add.text(W / 2, H * 0.14, 'How to play', { fontFamily: 'sans-serif', fontSize: '56px', color: '#ffffff' }).setOrigin(0.5);
    STEPS.forEach((line, i) => {
      const y = H * 0.3 + i * 170;
      // each step has a small picture from the game's own sprites
      this.add.image(130, y, 'demo_target').setDisplaySize(110, 110).setAlpha(i === 2 ? 0.4 : 1);
      this.add.text(220, y, line, { fontFamily: 'sans-serif', fontSize: '32px', color: '#ffffff', wordWrap: { width: W - 260 } }).setOrigin(0, 0.5);
    });
    this.add.text(W / 2, H * 0.82, 'Got it', { fontFamily: 'sans-serif', fontSize: '48px', color: '#20243a', backgroundColor: '#ffffff', padding: { x: 64, y: 24 } })
      .setOrigin(0.5).setName('play').setInteractive({ useHandCursor: true }).on('pointerup', () => closeHowto(this));
  }
}
