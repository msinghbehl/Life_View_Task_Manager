import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';
import { serveChangeSet } from './changeSetFixtures';

for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    test(`Change set review, one deselected, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await serveChangeSet(page);
      await page.goto('/changes');
      await setTheme(page, theme);
      await page.reload();
      await page.getByRole('switch', { name: 'Include line 2' }).click();
      await expect(page.getByTestId('cs-count')).toHaveText('3 of 4 lines selected');
      await expect(page).toHaveScreenshot(`changes-review-${theme}-${bp.name}.png`, { fullPage: true });
    });

    test(`Change set review, empty, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await page.goto('/changes');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByText('Nothing awaiting review.')).toBeVisible();
      await expect(page).toHaveScreenshot(`changes-empty-${theme}-${bp.name}.png`);
    });
  }
}
