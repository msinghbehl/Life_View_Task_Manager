import { test, expect } from '@playwright/test';
import { mockApi, setTheme } from './fixtures';
import { mockCoverage } from './coverageFixtures';
import { mockTraining } from './trainingFixtures';
import { mockEquipment, mockExerciseEquipment } from './trainingRampInFixtures';
import { mockAvailability } from './availabilityFixtures';

/** Ticket 123's visual pass -- 390/1024, both themes. */
const VIEWPORTS = [
  { name: '390', width: 390, height: 900 },
  { name: '1024', width: 1024, height: 900 },
];
const ROWS = [
  { exercise_id: 101, name: 'Lying Leg Curl', equipment: 'machine', noted_on: '2026-10-12', note: null },
  { exercise_id: 12, name: 'Cable Crossover', equipment: 'cable', noted_on: '2026-10-13', note: null },
  { exercise_id: 13, name: 'Barbell Back Squat', equipment: 'barbell', noted_on: '2026-10-13', note: null },
];

for (const theme of ['light', 'dark'] as const) {
  for (const vp of VIEWPORTS) {
    test(`Not-at-my-gym list, ${theme}, ${vp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await mockApi(page);
      await mockCoverage(page);
      await mockAvailability(page, { rows: ROWS });
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      const list = page.locator('.unavailable-exercises');
      await expect(list).toBeVisible();
      await expect(list).toHaveScreenshot(`unavailable-list-${theme}-${vp.name}.png`);
    });

    test(`/train flagged exercise, ${theme}, ${vp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await mockTraining(page, { openSessionId: 501 });
      await mockExerciseEquipment(page, { 101: { name: 'Lying Leg Curl', equipment: 'machine' } });
      await mockEquipment(page);
      await mockAvailability(page, { rows: ROWS });
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      const block = page.locator('.training-exercise', { has: page.getByText('Lying Leg Curl') });
      await expect(block.getByRole('button', { name: /is marked unavailable/ })).toBeVisible();
      await block.getByRole('button', { name: /is marked unavailable/ }).click();
      await block.getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }).click();
      await expect(block.getByText(/marked unavailable here/)).toBeVisible();
      await expect(block).toHaveScreenshot(`train-flagged-${theme}-${vp.name}.png`);
    });
  }
}
