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
    baseURL: 'http://localhost:4173',
    // ⚠️ A registered `sw.ts` answers fetches before `page.route` sees them, so
    // the mocks would silently stop applying. `offline.spec.ts` alone opts back
    // in: the service worker is its subject.

    serviceWorkers: 'block',
    trace: 'retain-on-failure',
  },
  // One server: a production build previewed on :4173 (ticket 160). The dev
  // server transforms modules on request and died mid-run inside Node's V8
  // (159 D4b); a built preview just serves files. `sw.ts` is registered only
  // outside dev, so this is also the only place `offline.spec.ts` can run.
  webServer: {
    // ⚠️ Never `npm run build`: that writes web/dist, which the live launchd
    // API serves straight out of this checkout, so an e2e run used to ship
    // the working tree -- WIP included -- to the real app. This preview
    // builds into its own gitignored directory instead.
    // ⚠️ `--config vite.e2e.config.ts`: the default config's preview proxies
    // to :8000, the live app. The e2e one proxies nothing and answers an
    // unmocked API request with a 502 (tests/test_e2e_preview_config.py).
    command:
      'npx tsc -b && npx vite build --outDir dist-e2e --emptyOutDir && npx vite preview --config vite.e2e.config.ts --outDir dist-e2e --port 4173 --strictPort',
    url: 'http://localhost:4173',
    // ⚠️ Never reuse this one. A server already on 4173 can be serving
    // any build: from 2026-10-11 to 11-01 it was a leftover preview of
    // web/dist (the live app), so offline.spec.ts tested that instead
    // of the code under test. Fail loudly on a busy port instead.
    reuseExistingServer: false,
    timeout: 60_000,
  },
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
