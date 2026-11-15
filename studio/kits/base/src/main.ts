// The game's entry point. The kit (src/kit/) only starts the game: AdForge, the hub, the canvas
// and the checks' hook. Every scene below belongs to the game and is designed from its own brief
// and art bible. This "Tap Demo" is a placeholder to show the wiring: replace all of src/game/.
import { startGame } from './kit';
import { Boot } from './game/boot';
import { Title } from './game/title';
import { Howto } from './game/howto';
import { Play } from './game/play';
import { Over } from './game/over';

void startGame({
  id: 'kit-demo',
  background: '#20243a',
  scenes: [Boot, Title, Howto, Play, Over],
});
