import { test, expect } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockTraining } from './trainingFixtures';
import { cardioMock, prescribedIdFor } from './cardioFixtures';
import { mockCardEditor } from './cardEditorFixtures';

/** Ticket 176: the cardio surfaces at the two phone widths, both themes, each
 * solved on its own ground (LVTM-0036). */
const SIZES = [
  { name: '320', width: 320, height: 640 },
  { name: '390', width: 390, height: 844 },
];

const BIKE = { id: 15, exercise_id: 150, exercise_name: 'Stationary Bike', min_lo: 25, min_hi: 35, zone: 2, notes: 'Easy spin, cadence 90' };
const LOGGED = {
  slots: [BIKE],
  bouts: [
    { id: 7001, prescribed_bout_id: prescribedIdFor(15), duration_s: 1925, distance_m: 5407, zone: 2 as const, avg_hr: 141 },
    { id: 7101, prescribed_bout_id: null, session_id: null, exercise_id: 151, exercise_name: 'Rowing Machine',
      performed_on: '2026-11-07', duration_s: 1200, distance_m: 4023, zone: 3 as const, avg_hr: null },
  ],
};

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test.describe(`${theme}, ${size.name}px`, () => {
      test.beforeEach(async ({ page }) => {
        await page.setViewportSize({ width: size.width, height: size.height });
      });

      test('card editor with cardio', async ({ page }) => {
        await mockCardEditor(page);
        await page.goto('/train/program?program_id=1');
        await setTheme(page, theme);
        await page.reload();
        await page.getByRole('button', { name: 'Add cardio to Full Body A' }).click();
        await page.getByRole('dialog').getByRole('button', { name: /^Stationary Bike/ }).click();
        await page.getByRole('dialog').getByLabel('Notes').fill('Easy spin');
        await page.getByRole('dialog').getByRole('button', { name: 'Add Stationary Bike' }).click();
        await expect(page.getByRole('button', { name: 'Edit Stationary Bike' })).toBeVisible();
        await expect(page).toHaveScreenshot(`cardio-card-editor-${theme}-${size.name}.png`, { fullPage: true });
      });

      test('open session with a cardio block', async ({ page }) => {
        await mockTraining(page, { openSessionId: 501, cardio: cardioMock(LOGGED) });
        await page.goto('/train?program_id=1');
        await setTheme(page, theme);
        await page.reload();
        await expect(page.getByRole('button', { name: /^Edit bout 32:05 min/ })).toBeVisible();
        await expect(page).toHaveScreenshot(`cardio-open-session-${theme}-${size.name}.png`, { fullPage: true });
      });

      test('bout sheet', async ({ page }) => {
        await mockTraining(page, { openSessionId: 501, cardio: cardioMock({ slots: [BIKE] }) });
        await page.goto('/train?program_id=1');
        await setTheme(page, theme);
        await page.reload();
        await page.getByRole('button', { name: 'Log Stationary Bike' }).click();
        const d = page.getByRole('dialog');
        await d.getByLabel('Minutes').fill('32');
        await d.getByLabel('Seconds').fill('5');
        await d.getByLabel('Distance (mi)').fill('3.36');
        await expect(d.getByRole('radio', { name: 'Zone 2' })).toHaveAttribute('aria-checked', 'true');
        await expect(page).toHaveScreenshot(`cardio-bout-sheet-${theme}-${size.name}.png`);
      });

      test('finish receipt with cardio verdicts', async ({ page }) => {
        await mockTraining(page, {
          openSessionId: 501,
          cardio: cardioMock(LOGGED),
          finishCardioGains: [{ exercise_id: 150, name: 'Stationary Bike', duration_s: 2100, distance_m: 9000, zone: 2 }],
          finishCardio: [
            { exercise_id: 150, exercise_name: 'Stationary Bike', status: 'progress', interval: false, min_lo: 30, min_hi: 40, zone: 2 },
            { exercise_id: 151, exercise_name: 'Rowing Machine', status: 'above_zone', interval: false, min_lo: 20, min_hi: 30, zone: 2 },
          ],
        });
        await page.goto('/train?program_id=1');
        await setTheme(page, theme);
        await page.reload();
        const finish = page.getByRole('button', { name: /^Finish/ });
        await finish.click();
        await finish.click();
        await expect(page.locator('.session-cardio')).toHaveCount(2);
        await expect(page.locator('.session-cardio-gain')).toHaveCount(1);
        await expect(page).toHaveScreenshot(`cardio-finish-receipt-${theme}-${size.name}.png`, { fullPage: true });
      });

      test('recent cardio with a gain', async ({ page }) => {
        await mockTraining(page, {
          cardio: cardioMock({
            bouts: [
              { ...LOGGED.bouts[1], id: 7102, performed_on: '2026-11-08', duration_s: 1500, gain: true },
              LOGGED.bouts[1],
            ],
          }),
        });
        await page.goto('/train?program_id=1');
        await setTheme(page, theme);
        await page.reload();
        const recent = page.locator('.cardio-standalone');
        await expect(recent.locator('.cardio-recent__gain')).toHaveCount(1);
        await expect(recent).toHaveScreenshot(`cardio-recent-gain-${theme}-${size.name}.png`);
      });

      test('standalone sheet', async ({ page }) => {
        await mockTraining(page, { cardio: cardioMock(LOGGED) });
        await page.goto('/train?program_id=1');
        await setTheme(page, theme);
        await page.reload();
        await page.getByRole('button', { name: 'Log cardio' }).click();
        await page.getByRole('dialog').getByRole('button', { name: /^Rowing Machine/ }).click();
        await page.getByRole('dialog').getByLabel('Date').fill('2026-11-08');
        await page.getByRole('dialog').getByLabel('Minutes').fill('20');
        await expect(page).toHaveScreenshot(`cardio-standalone-sheet-${theme}-${size.name}.png`);
      });
    });
  }
}
