// Playwright runs tests/integration/ against dist-single/index.html, opened from
// disk: no dev server and no port (npm run test:e2e builds it first).
// The browser is found by tools/browser.mjs (an installed Chrome or Edge), with WebGL in software.
import { defineConfig } from '@playwright/test';
// @ts-expect-error plain ESM helper shared with tools/shots.mjs
import { BROWSER_ARGS, findBrowser } from './tools/browser.mjs';

export default defineConfig({
  testDir: 'tests/integration',
  forbidOnly: !!process.env.CI,
  // Headless rendering in software is slow: generous timeouts, one worker so runs don't fight.
  timeout: 60_000,
  expect: { timeout: 30_000 },
  workers: 1,
  use: {
    viewport: { width: 720, height: 1280 },
    launchOptions: { executablePath: findBrowser() as string | undefined, args: BROWSER_ARGS as string[] },
  },
});
