// Demo game-over scene: deliberately plain. A real game designs its own, including how it shows
// a new best (and its "New best!" banner, if that is one of its AdForge sprites).
import * as Phaser from 'phaser';
import { H, Store, W } from '../kit';

const progress = new Store('kit-demo.progress', { best: 0 });

export class Over extends Phaser.Scene {
  constructor() { super('over'); }
  create(data: { score: number }) {
    const best = Math.max(progress.load().best, data.score);
    progress.save({ best });
    this.add.text(W / 2, H * 0.4, `Score ${data.score}`, { fontFamily: 'sans-serif', fontSize: '56px', color: '#ffffff' }).setOrigin(0.5);
    this.add.text(W / 2, H * 0.48, `Best ${best}`, { fontFamily: 'sans-serif', fontSize: '32px', color: '#9aa3c7' }).setOrigin(0.5);
    this.add.text(W / 2, H * 0.6, 'tap to play again', { fontFamily: 'sans-serif', fontSize: '32px', color: '#9aa3c7' }).setOrigin(0.5);
    const again = () => this.scene.start('play');
    this.input.once('pointerdown', again);
    this.input.keyboard?.once('keydown-SPACE', again);
  }
}
