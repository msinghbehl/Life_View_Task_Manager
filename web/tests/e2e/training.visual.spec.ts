import { test, expect } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockTraining, psIdForSlot } from './trainingFixtures';

/** Visual regression for `/train`'s two data states (ticket 107d), at
 * the sizes the task names explicitly: 390px (the iPhone -- the primary
 * surface this page is built for, used standing up between sets) and
 * 1024px (desktop framing, `.standalone-page`'s bordered card). */
const SIZES = [
  { name: '390', width: 390, height: 844 },
  { name: '1024', width: 1024, height: 900 },
];

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`Train, preview, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockTraining(page);
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();
      await expect(page).toHaveScreenshot(`train-preview-${theme}-${size.name}.png`);
    });

    test(`Train, open session (partly logged), ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockTraining(page, {
        openSessionId: 501,
        initialLogged: {
          [psIdForSlot(11)]: [
            { reps: 10, load: 1350 },
            { reps: 9, load: 1350 },
          ],
        },
        initialRir: { [psIdForSlot(11)]: 1 },
      });
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.locator('.training-exercise')).toHaveCount(2);
      await expect(page).toHaveScreenshot(`train-open-${theme}-${size.name}.png`);
    });
  }
}
