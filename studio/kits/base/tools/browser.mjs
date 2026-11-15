// KIT. The browser every check uses: PAGE_SHOT_BROWSER, else an installed Chrome, Edge or Chromium,
// else Playwright's own (npx playwright install chromium-headless-shell). WebGL runs in software
// (SwiftShader) so a check draws the same with a GPU or none.
import { existsSync } from 'node:fs';
import { join } from 'node:path';

export const BROWSER_ARGS = ['--use-gl=angle', '--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'];

export function findBrowser() {
  if (process.env.PAGE_SHOT_BROWSER && existsSync(process.env.PAGE_SHOT_BROWSER)) return process.env.PAGE_SHOT_BROWSER;
  const pf = process.env.ProgramFiles ?? 'C:\\Program Files';
  const pf86 = process.env['ProgramFiles(x86)'] ?? 'C:\\Program Files (x86)';
  const local = process.env.LOCALAPPDATA ?? '';
  const candidates = process.platform === 'win32'
    ? [join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'), join(pf86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
       join(local, 'Google', 'Chrome', 'Application', 'chrome.exe'), join(pf86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
       join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe')]
    : process.platform === 'darwin'
      ? ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium']
      : ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
  return candidates.find(p => existsSync(p));
}
