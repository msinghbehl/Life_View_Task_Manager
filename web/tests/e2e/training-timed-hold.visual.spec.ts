import { test, expect } from '@playwright/test';
import { setTheme } from './fixtures';
import { DEFAULT_SLOTS, PLANK_EXERCISE_ID, mockTraining, psIdForSlot } from './trainingFixtures';

/** Ticket 155: a Plank block and its seconds sheet at the two phone widths,
 * both themes, each solved on its own ground (LVTM-0036). */
const SIZES = [
  { name: '320', width: 320, height: 640 },
  { name: '390', width: 390, height: 844 },
];

const PLANK_SLOT = {
  ...DEFAULT_SLOTS[0],
  id: 15,
  exercise_id: PLANK_EXERCISE_ID,
  position: 1,
  target_sets: 3,
  rep_lo: 30,
  rep_hi: 60,
  load: 0,
  bodyweight: true,
};
const SCENARIO = {
  openSessionId: 501,
  slots: [PLANK_SLOT],
  initialLogged: { [psIdForSlot(PLANK_SLOT.id)]: [{ reps: 43, load: 0 }, { reps: 65, load: 0 }] },
};

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`Plank block, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockTraining(page, SCENARIO);
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByRole('button', { name: 'Edit set 2: 1:05 at 0.0 lb' })).toBeVisible();
      await expect(page).toHaveScreenshot(`plank-block-${theme}-${size.name}.png`);
    });

    test(`Seconds sheet, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockTraining(page, SCENARIO);
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await page.getByRole('button', { name: '3', exact: true }).first().click();
      await expect(page.getByRole('dialog').getByRole('button', { name: 'Seconds', exact: true })).toHaveText('1:05');
      await expect(page).toHaveScreenshot(`seconds-sheet-${theme}-${size.name}.png`);
    });
  }
}
