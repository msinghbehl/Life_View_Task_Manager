import { test, expect } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockTraining, psIdForSlot } from './trainingFixtures';

/** Ticket 148: the top bar with a rest running (the largest figure on the
 * page), and Finish armed at the end of the list. */
const SIZES = [
  { name: '320', width: 320, height: 640 },
  { name: '390', width: 390, height: 844 },
];

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`Train, rest running in the top bar, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await page.clock.setFixedTime(new Date('2026-11-12T18:00:00'));
      await mockTraining(page, { openSessionId: 501 });
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await page.locator('.training-chip', { hasText: '1' }).first().click();
      await page.getByRole('button', { name: 'Log set' }).click();
      await expect(page.getByRole('timer')).toHaveText('Rest 1:30');
      await expect(page).toHaveScreenshot(`train-rest-running-${theme}-${size.name}.png`);
    });
  }

  test(`Train, Finish armed, ${theme}, 390px`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockTraining(page, {
      openSessionId: 501,
      initialLogged: { [psIdForSlot(11)]: [{ reps: 10, load: 1350 }] },
    });
    await page.goto('/train?program_id=1');
    await setTheme(page, theme);
    await page.reload();
    await page.getByRole('button', { name: 'Finish', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Finish with 5 sets not logged? Tap again' })).toBeVisible();
    await expect(page).toHaveScreenshot(`train-finish-armed-${theme}-390.png`, { fullPage: true });
  });
}
