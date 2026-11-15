// Demo play scene. Tap the target (an AdForge sprite: drawn with setDisplaySize, so any ad AdForge
// fitted to it lands in the same place) for points; 15 seconds. Placeholder: a real game designs
// its own scene, feedback, sound and pause from its brief. The round's length is data/config.json's
// session_seconds (the kit's idle check reads it too).
import * as Phaser from 'phaser';
import { H, W, adEvent, runEnd, vibrate } from '../kit';
import { makeRng, timeLeft } from './rules';
import config from '../../data/config.json';

const SECONDS = config.session_seconds;

const SLOT = 220;

export class Play extends Phaser.Scene {
  state = { score: 0, over: false };
  constructor() { super('play'); }

  create() {
    this.state = { score: 0, over: false };
    const rng = makeRng(Date.now());
    const score = this.add.text(W / 2, 120, '0', { fontFamily: 'sans-serif', fontSize: '72px', color: '#ffffff' }).setOrigin(0.5);
    const clock = this.add.text(W / 2, 200, String(SECONDS), { fontFamily: 'sans-serif', fontSize: '32px', color: '#9aa3c7' }).setOrigin(0.5);
    const target = this.add.image(W / 2, H / 2, 'demo_target').setDisplaySize(SLOT, SLOT).setInteractive();
    target.on('pointerdown', () => {
      if (this.state.over) return;
      this.state.score += 1;
      score.setText(String(this.state.score));
      vibrate(10);
      adEvent('demo_target', 'tapped'); // measurement: every player interaction with an ad sprite
      target.setPosition(140 + rng() * (W - 280), 340 + rng() * (H - 640));
    });
    let elapsed = 0; // the scene clock does not start at zero, so count our own
    this.time.addEvent({ delay: 100, loop: true, callback: () => {
      elapsed += 100;
      const left = timeLeft(0, elapsed, SECONDS);
      clock.setText(String(Math.ceil(left)));
      if (left <= 0 && !this.state.over) {
        this.state.over = true;
        runEnd(this.state.score, elapsed, 'time'); // measurement: every finished run (or levelEnd per level)
        this.scene.start('over', { score: this.state.score });
      }
    } });
  }
}
