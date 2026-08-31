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
      await page.getByRole('button', { name: 'History' }).first().click();
      await expect(page.getByTestId('version-history-strip')).toBeVisible();
      await expect(page).toHaveScreenshot(`version-history-strip-${theme}-${bp.name}.png`);
    });
  }
}
