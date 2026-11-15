// Demo boot scene: loads the game's images. Ad-able sprites are loaded with this.load.image under
// the same key as adforge/adforge-game.json; the kit has already told Phaser to load AdForge's ad
// for any key that has one.
import * as Phaser from 'phaser';
import target from '../../assets/sprites/demo_target.png';

export class Boot extends Phaser.Scene {
  constructor() { super('boot'); }
  preload() { this.load.image('demo_target', target); }
  create() { this.scene.start('title'); }
}
