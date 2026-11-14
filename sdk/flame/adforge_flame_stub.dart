import 'package:flame/cache.dart';

/// Not on the web: there is no injected AdForge library, so no ads (the game uses its own pictures).
Future<int> apply(Images images, Iterable<String> keys) async => 0;
