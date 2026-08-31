import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';

for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    test(`Inbox, queued, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page, {
        unclassified: [{ id: 1, raw_text: 'raw captured text', captured_at: '2026-08-30' }],
        unsorted: { items: [{ id: 2, kind: 'item', body: 'Unsorted item', area_id: null, status: 'unsorted', due_date: null, created_at: '2026-08-29' }], empty: null },
      });
      await page.goto('/inbox');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByTestId('inbox-page')).toBeVisible();
      await expect(page).toHaveScreenshot(`inbox-queued-${theme}-${bp.name}.png`);
    });

    test(`Inbox, drained (win), ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await page.goto('/inbox');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByText('Inbox drained')).toBeVisible();
      await expect(page).toHaveScreenshot(`inbox-drained-${theme}-${bp.name}.png`);
    });
  }
}
