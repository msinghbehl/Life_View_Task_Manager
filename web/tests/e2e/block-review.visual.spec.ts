import { test, expect } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockBlockReview } from './blockReviewFixtures';

/** Visual regression for `/block-review`'s three states (ticket 113),
 * at the sizes the task names explicitly: 390px (the iPhone) and
 * 1024px (desktop framing). ⚠️ The refusal state is the PRIMARY state
 * here -- it is what the real database shows for weeks -- so it gets
 * the same screenshot coverage as the generated state, not less. */
const SIZES = [
  { name: '390', width: 390, height: 844 },
  { name: '1024', width: 1024, height: 900 },
];

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`Block review, data-gate refusal, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockBlockReview(page, { due: false, gateOk: false });
      await page.goto('/block-review?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByText('Not enough data yet')).toBeVisible();
      await expect(page).toHaveScreenshot(`block-review-refusal-${theme}-${size.name}.png`);
    });

    test(`Block review, due and ready, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockBlockReview(page, { due: true, gateOk: true });
      await page.goto('/block-review?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByRole('button', { name: 'Generate review' })).toBeVisible();
      await expect(page).toHaveScreenshot(`block-review-due-${theme}-${size.name}.png`);
    });

    test(`Block review, generated note with diff, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockBlockReview(page, { due: true, gateOk: true });
      await page.goto('/block-review?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await page.getByRole('button', { name: 'Generate review' }).click();
      await expect(page.getByTestId('block-review-note')).toBeVisible();
      await expect(page).toHaveScreenshot(`block-review-generated-${theme}-${size.name}.png`);
    });
  }
}
