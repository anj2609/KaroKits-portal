/// AdForge for Flame games.
///
/// The game lists its ad-able sprites in adforge/adforge-game.json, keyed by the file name it loads them under
/// (`apple.png`). Before the game loads any sprite, [AdForgeFlame.apply] puts every sprite that has an ad into Flame's
/// image cache under that same name, so the game's own `loadSprite('apple.png')` returns the ad. Nothing else in the
/// game changes.
///
/// Inside the game hub (a web build in a WebView) the hub injects AdForge's game library (window.AdForge), which
/// fetches the config, downloads and checks each ad and fits it into the sprite's size; this file only reads the
/// result. Elsewhere (no window.AdForge, or not on the web) it does nothing and the game uses its own pictures.
library;

import 'package:flame/cache.dart';

import 'adforge_flame_stub.dart' if (dart.library.js_interop) 'adforge_flame_web.dart' as impl;

class AdForgeFlame {
  /// Waits for AdForge (at most its own timeout, ~1.5 s; instant from cache after the first run), then adds the ad
  /// for each of [keys] that has one to [images]. Returns how many sprites now show an ad. Never throws.
  static Future<int> apply(Images images, Iterable<String> keys) async {
    try {
      return await impl.apply(images, keys);
    } catch (_) {
      return 0; // fail open: the game's own pictures load
    }
  }
}
