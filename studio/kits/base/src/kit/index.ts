// KIT CORE. Everything a game imports from the kit.
export { startGame, currentGameId, W, H, type GameSetup } from './start';
export { hasAd, isBrandPicture, adEvent, track, levelStart, levelEnd, runEnd, type AdForgeApi } from './adforge';
export { inHub, exitToHub, type BackAware } from './hub';
export { HOWTO, playOrHowto, openHowto, closeHowto, howtoSeen } from './howto';
export { Store, vibrate } from './save';
export { exposeState } from './testing';
