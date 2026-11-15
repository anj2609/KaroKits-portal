// Demo title scene: deliberately plain. A real game designs its own title screen.
// Kit contract (KIT.md 11): Play goes through playOrHowto (the how-to screen before the first round),
// a small '?' button named 'help' opens the how-to screen, and Space plays (the checks press it).
import * as Phaser from 'phaser';
import { H, W, openHowto, playOrHowto } from '../kit';

export class Title extends Phaser.Scene {
  constructor() { super('title'); }
  create() {
    this.add.text(W / 2, H * 0.35, 'Tap Demo', { fontFamily: 'sans-serif', fontSize: '64px', color: '#ffffff' }).setOrigin(0.5);
    const start = () => playOrHowto(this);
    this.add.text(W / 2, H * 0.6, 'Play', { fontFamily: 'sans-serif', fontSize: '48px', color: '#20243a', backgroundColor: '#ffffff', padding: { x: 48, y: 20 } })
      .setOrigin(0.5).setName('play').setInteractive({ useHandCursor: true }).on('pointerup', start);
    this.add.text(W - 72, 72, '?', { fontFamily: 'sans-serif', fontSize: '40px', color: '#ffffff', backgroundColor: '#3a4066', padding: { x: 30, y: 18 } })
      .setOrigin(0.5).setName('help').setInteractive({ useHandCursor: true }).on('pointerup', () => openHowto(this));
    this.input.keyboard?.once('keydown-SPACE', start);
  }
}
