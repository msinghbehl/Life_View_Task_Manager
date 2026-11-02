import { defineConfig, devices } from '@playwright/test';

/**
 * Visual-regression screenshots run on Chromium only (standard practice
 * -- font/anti-aliasing differences across engines make pixel-diffing
 * across browsers noisy rather than meaningful). Functional,
 * accessibility and keyboard-navigation specs run on all three engines
 * per the workspace testing rule's "minimum: Chrome, Firefox, Safari".
 */
export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: 'http://localhost:5173',
    trace: 'retain-on-failure',
  },
  // Two servers: the dev server (used by every spec) and a production
  // preview build (used only by `offline.spec.ts`'s service-worker
  // test) -- `sw.ts` is registered only outside dev (`devOptions.enabled:
  // false` in vite.config.ts), so the real offline-cache behaviour can
  // only be exercised against a built-and-previewed app.
  webServer: [
    {
      command: 'npm run dev -- --port 5173 --strictPort',
      url: 'http://localhost:5173',
      reuseExistingServer: !process.env.CI,
      timeout: 30_000,
    },
    // ⚠️ Never `npm run build`: that writes web/dist, which the live launchd
    // API serves straight out of this checkout, so an e2e run used to ship
    // the working tree -- WIP included -- to the real app. This preview
    // builds into its own gitignored directory instead.
    {
      command:
        'npx tsc -b && npx vite build --outDir dist-e2e --emptyOutDir && npx vite preview --outDir dist-e2e --port 4173 --strictPort',
      url: 'http://localhost:4173',
      // ⚠️ Never reuse this one. A server already on 4173 can be serving
      // any build: from 2026-10-11 to 11-01 it was a leftover preview of
      // web/dist (the live app), so offline.spec.ts tested that instead
      // of the code under test. Fail loudly on a busy port instead.
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    // ⚠️ Ticket 115. Every project here was a DESKTOP viewport, on an app
    // whose CLAUDE.md says "mobile-first -- the iPhone is a primary
    // viewing surface". The suite had therefore never once rendered the
    // app at phone width, which is why a row overflowing a 390px screen
    // and pushing the `+` button off-screen shipped unnoticed.
    //
    // Scoped to the specs that assert layout rather than every spec, so
    // the run time cost lands only where the viewport is the point.
    {
      name: 'mobile',
      use: { ...devices['iPhone 13'] },
      testMatch: /(mobile|today)\.spec\.ts$/,
    },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] }, testIgnore: /\.visual\.spec\.ts$/ },
    { name: 'webkit', use: { ...devices['Desktop Safari'] }, testIgnore: /\.visual\.spec\.ts$/ },
  ],
  expect: {
    toHaveScreenshot: { maxDiffPixelRatio: 0.02 },
  },
});
