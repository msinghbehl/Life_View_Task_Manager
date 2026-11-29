import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';

for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    test(`Version-history strip, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await page.route('**/allowances/1/versions', (route) =>
        route.fulfill({
          json:
            route.request().method() === 'GET'
              ? [
                  { id: 1, effective_from: '2026-06-01', value: '3000', current: false },
                  { id: 2, effective_from: '2026-09-01', value: '4200', current: true },
                ]
              : { effective_from: '2026-09-01' },
        }),
      );
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      // ⚠️ Ticket 160 D4a. On the built preview the page can re-render after the first
      // paint and remount the row, closing a strip opened a moment earlier (1 in 32).
      // Open it only once the page has stopped loading, and screenshot only once the
      // strip holds its rows and is still open after the network has gone quiet again.
      await page.waitForLoadState('networkidle');
      await page.getByRole('button', { name: 'History' }).first().click();
      const strip = page.getByTestId('version-history-strip');
      await expect(strip).toContainText('2026-09-01');
      await page.waitForLoadState('networkidle');
      await expect(strip).toBeVisible();
      await expect(page).toHaveScreenshot(`version-history-strip-${theme}-${bp.name}.png`);
    });
  }
}
