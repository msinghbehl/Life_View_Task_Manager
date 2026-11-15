import { expect, test } from '@playwright/test';
import { setTheme } from './fixtures';
import { PLAN_TODAY, mockCheckpoints } from './checkpointFixtures';

// Ticket 147b: the planned Goal's block with its Checkpoints, and the plan
// Sheet, at the two phone widths the app is used at, in both themes.

for (const theme of ['light', 'dark'] as const) {
  for (const width of [320, 390]) {
    test(`planned Goal block, ${theme}, ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.clock.setFixedTime(PLAN_TODAY);
      await mockCheckpoints(page);
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      // The floating tab bar would sit over the block's lower rows.
      await page.addStyleTag({ content: 'nav[aria-label="Primary"] { visibility: hidden; }' });
      const goal = page.locator('section.goal', { hasText: 'Lean by spring' });
      await expect(goal.locator('.cp-now')).toBeVisible();
      await expect(goal.locator('.measure-chart__dot').first()).toBeVisible();
      await expect(goal).toHaveScreenshot(`planned-goal-${theme}-${width}.png`);
    });

    test(`plan Sheet, ${theme}, ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.clock.setFixedTime(PLAN_TODAY);
      await mockCheckpoints(page);
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      await page.locator('section.goal', { hasText: 'Get stronger' }).getByRole('button', { name: 'Plan it' }).click();
      const sheet = page.getByRole('dialog');
      await sheet.getByLabel('Target date').fill('2027-04-30');
      await sheet.getByLabel("Today's weight (lb)").fill('215.0');
      await sheet.getByLabel('End weight (lb)').fill('185.0');
      await expect(sheet.locator('.plan-month')).toHaveCount(5);
      await expect(page).toHaveScreenshot(`plan-sheet-${theme}-${width}.png`);
    });
  }
}
