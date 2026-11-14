import 'dart:convert';
import 'dart:js_interop';
import 'dart:ui' as ui;

import 'package:flame/cache.dart';

/// window.AdForge, injected by the game hub (AdForge's sdk/js/adforge-game.js).
@JS('AdForge')
external _AdForge? get _adForge;

extension type _AdForge(JSObject _) implements JSObject {
  external JSPromise<JSAny?> ready();
  external bool has(String key);
  external String? sprite(String key);
}

Future<int> apply(Images images, Iterable<String> keys) async {
  final af = _adForge;
  if (af == null) return 0;
  await af.ready().toDart;
  var shown = 0;
  for (final key in keys) {
    if (!af.has(key)) continue;
    final url = af.sprite(key);
    final comma = url?.indexOf(',') ?? -1;
    if (url == null || !url.startsWith('data:') || comma < 0) continue;
    try {
      final codec = await ui.instantiateImageCodec(base64Decode(url.substring(comma + 1)));
      final frame = await codec.getNextFrame();
      images.add(key, frame.image); // loadSprite(key) now returns the ad (fitted to the sprite's own size)
      shown++;
    } catch (_) {
      // a bad image: this sprite keeps the game's own picture
    }
  }
  return shown;
}
