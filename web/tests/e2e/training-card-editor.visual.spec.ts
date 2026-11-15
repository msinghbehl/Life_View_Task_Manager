import { test, expect } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockCardEditor } from './cardEditorFixtures';

/** Ticket 153: the Card editor and its Slot sheet at the two phone widths,
 * both themes, each solved on its own ground (LVTM-0036). */
const SIZES = [
  { name: '320', width: 320, height: 640 },
  { name: '390', width: 390, height: 844 },
];

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`card editor, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockCardEditor(page, { sessionOpen: true });
      await page.goto('/train/program?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByRole('button', { name: 'Edit Hack Squat' })).toBeVisible();
      await expect(page).toHaveScreenshot(`card-editor-${theme}-${size.name}.png`, { fullPage: true });
    });

    test(`slot sheet, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockCardEditor(page);
      await page.goto('/train/program?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      await page.getByRole('button', { name: 'Edit Dumbbell Bicep Curl' }).click();
      await expect(page.getByRole('dialog').getByLabel('Opens at (lb)')).toHaveValue('25.0');
      await expect(page).toHaveScreenshot(`slot-sheet-${theme}-${size.name}.png`);
    });
  }
}
