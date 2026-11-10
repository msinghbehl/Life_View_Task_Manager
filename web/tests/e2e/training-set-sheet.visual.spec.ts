import { test, expect } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockTraining, psIdForSlot, type TrainingScenario } from './trainingFixtures';

/** Ticket 141: the set sheet at the two phone widths it is used at (320 is
 * an SE, 390 an iPhone), both themes -- each solved on its own ground
 * (LVTM-0036), never one inverted into the other. */
const SIZES = [
  { name: '320', width: 320, height: 640 },
  { name: '390', width: 390, height: 844 },
];

const BENCH = psIdForSlot(11);
const LOGGED: TrainingScenario = {
  openSessionId: 501,
  initialLogged: { [BENCH]: [{ reps: 10, load: 1350, rir: 1 }, { reps: 9, load: 1350, rir: 0 }] },
};

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`Set sheet, new set, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockTraining(page, LOGGED);
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();

      await page.getByRole('button', { name: '3', exact: true }).first().click();
      const dialog = page.getByRole('dialog');
      await dialog.getByRole('button', { name: 'Weight', exact: true }).click();
      await dialog.getByRole('radio', { name: '1-2 left' }).click();
      await expect(dialog).toBeVisible();
      await expect(page).toHaveScreenshot(`set-sheet-new-${theme}-${size.name}.png`);
    });

    test(`Set sheet, correcting a finished session, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockTraining(page, { ...LOGGED, startFinished: true });
      await page.goto('/train/sessions/501');
      await setTheme(page, theme);
      await page.reload();

      await page.getByRole('button', { name: /^Edit set 1/ }).click();
      await expect(page.getByRole('dialog')).toBeVisible();
      await expect(page).toHaveScreenshot(`set-sheet-correction-${theme}-${size.name}.png`);
    });
  }

  test(`Finished session, ${theme}, 390px`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockTraining(page, { ...LOGGED, startFinished: true });
    await page.goto('/train/sessions/501');
    await setTheme(page, theme);
    await page.reload();
    await expect(page.getByRole('button', { name: /^Edit set 1/ })).toBeVisible();
    await expect(page).toHaveScreenshot(`finished-session-${theme}-390.png`);
  });
}
