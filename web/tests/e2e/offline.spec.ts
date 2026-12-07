import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

/**
 * ⚠️ The offline cache is deliberately narrow: `Today` and the app-shell
 * chrome only. `Growth` and every Area page stay dark without Tailscale
 * (ticket 28's own instruction, `src/sw.ts`'s docstring).
 */

test.describe('unreachable gating (service worker blocked)', () => {
  test('Growth shows the unreachable state, naming Tailscale, when /health fails', async ({ page }) => {
    await mockApi(page);
    await page.route('**/health', (route) => route.abort());
    await page.goto('/growth');
    await expect(page.locator('[data-empty-kind="unreachable"]')).toContainText('Tailscale');
  });

  test('an Area page shows the unreachable state when /health fails', async ({ page }) => {
    await mockApi(page);
    await page.route('**/health', (route) => route.abort());
    await page.goto('/areas/1');
    await expect(page.locator('[data-empty-kind="unreachable"]')).toBeVisible();
  });

  test('Today itself is never gated by reachability -- it has no unreachable check at all', async ({ page }) => {
    await mockApi(page);
    await page.route('**/health', (route) => route.abort());
    await page.goto('/');
    await expect(page.getByTestId('today-page')).toBeVisible();
    await expect(page.locator('[data-empty-kind="unreachable"]')).toHaveCount(0);
  });
});

test.describe('service-worker cache (production preview build)', () => {
  // Every other spec blocks service workers (playwright.config.ts); this one is about them.
  test.use({ serviceWorkers: 'allow' });

  // ⚠️ Chromium/Firefox only: WebKit's Playwright automation has a known
  // limitation forcing `context.setOffline(true)` and then reloading a
  // page still controlled by a real, active service worker -- it
  // reliably throws "WebKit encountered an internal error" rather than
  // exercising the SW's offline fetch handler, a driver-level gap rather
  // than a real product bug. Documented here rather than silently
  // skipped.
  test.skip(({ browserName }) => browserName === 'webkit', 'WebKit + offline + SW reload is a known Playwright automation gap');

  test('Today renders from the service-worker cache when the network is cut', async ({ page, context }) => {
    // Today's data is fixture data, so what the worker caches is too (an unmocked
    // request would be a 502 from the preview, never the live app).
    await mockApi(page);
    // First load registers `sw.ts` and lets it precache the app shell
    // plus Today's own data routes (see sw.ts's `TODAY_DATA_ALLOWLIST`).
    await page.goto('/');
    await expect(page.getByTestId('today-page')).toBeVisible();
    await page.waitForFunction(() => navigator.serviceWorker?.controller != null, null, { timeout: 15_000 }).catch(() => {
      // Best-effort: SW activation timing can vary under a fresh preview
      // build in CI. The assertions below still run and report the real
      // result rather than silently skipping.
    });

    // Firefox sends every navigation past the service worker while any Playwright route is
    // registered, so the mocks come off before the offline reload that tests the worker.
    await page.unrouteAll({ behavior: 'wait' });
    await context.setOffline(true);
    await page.reload();
    await expect(page.getByTestId('today-page')).toBeVisible({ timeout: 10_000 });
    // Reconnecting refetches Today; answer that from the fixtures again, not from the preview.
    await mockApi(page);
    await context.setOffline(false);
    await page.waitForLoadState('networkidle');
  });
});
