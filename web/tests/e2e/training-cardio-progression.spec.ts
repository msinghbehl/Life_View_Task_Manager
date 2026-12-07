import { test, expect, type Page } from '@playwright/test';
import { mockTraining } from './trainingFixtures';
import { cardioMock } from './cardioFixtures';
import { mockCardEditor } from './cardEditorFixtures';
import type { CardioVerdict } from '../../src/lib/cardioApi';

/**
 * Ticket 177 D4/D5: the finish receipt names each cardio verdict and the next
 * range, the preview shows the range the server will freeze, and a Card may
 * keep only cardio.
 */

const BIKE = { id: 15, exercise_id: 150, exercise_name: 'Stationary Bike', min_lo: 25, min_hi: 35, zone: 2, notes: null };
const verdict = (v: Partial<CardioVerdict>): CardioVerdict => ({
  exercise_id: 150, exercise_name: 'Stationary Bike', status: 'progress', interval: false, min_lo: 30, min_hi: 40, zone: 2, ...v,
});

async function finish(page: Page) {
  await page.goto('/train?program_id=1');
  const button = page.getByRole('button', { name: /^Finish/ });
  await button.click();
  if (await button.isVisible()) await button.click();
}

test('the receipt says each cardio verdict in one line', async ({ page }) => {
  await mockTraining(page, {
    openSessionId: 501,
    cardio: cardioMock({ slots: [BIKE] }),
    finishCardio: [
      verdict({}),
      verdict({ exercise_id: 151, exercise_name: 'Rowing Machine', status: 'above_zone', min_lo: 25, min_hi: 35 }),
      verdict({ exercise_id: 152, exercise_name: 'Assault Bike', status: 'hold', interval: true, min_lo: 20, min_hi: 20, zone: 4 }),
      verdict({ exercise_id: 153, exercise_name: 'Elliptical', status: 'hold', min_lo: 25, min_hi: 35 }),
    ],
  });
  await finish(page);
  const lines = page.locator('.session-cardio');
  await expect(lines).toHaveText([
    'Stationary Bike: top reached in Zone 2 — next 30–40 min',
    'Rowing Machine: held — above Zone 2',
    'Assault Bike: interval, holds at 20 min',
    'Elliptical: held at 25–35 min',
  ]);
  await expect(lines.first().locator('.session-gain__figure')).toHaveText(['2', '30–40 min']);
});

test('a strength-only receipt has no cardio line', async ({ page }) => {
  await mockTraining(page, { openSessionId: 501 });
  await finish(page);
  await expect(page.getByText(/sets recorded/)).toBeVisible();
  await expect(page.locator('.session-cardio')).toHaveCount(0);
});

test('the preview shows the range the next Session opens at', async ({ page }) => {
  await mockTraining(page, { cardio: cardioMock({ slots: [{ ...BIKE, min_lo: 30, min_hi: 40 }] }) });
  await page.goto('/train?program_id=1');
  const rows = page.getByRole('region', { name: 'Next up' }).getByRole('listitem');
  await expect(rows.last()).toHaveText('Stationary BikeZone 2 · 30–40 min');
});

test("a Card's last strength exercise can go when the Card has cardio, and its last cardio stays", async ({ page }) => {
  const calls = await mockCardEditor(page);
  await page.goto('/train/program?program_id=1');
  await page.getByRole('button', { name: 'Add cardio to Full Body C' }).click();
  const d = page.getByRole('dialog');
  await d.getByLabel('Search exercises').fill('bike');
  await d.getByRole('button', { name: /^Stationary Bike/ }).click();
  await d.getByRole('button', { name: 'Add Stationary Bike' }).click();
  await expect(d).toHaveCount(0);

  await page.getByRole('button', { name: /^Edit Hack Squat/ }).click();
  await d.getByRole('button', { name: 'Remove Hack Squat' }).click();
  await d.getByRole('button', { name: 'Remove Hack Squat' }).click();
  await expect(d).toHaveCount(0);
  expect(calls.removes).toEqual([31]);

  await page.getByRole('button', { name: 'Edit Stationary Bike' }).click();
  await expect(d.getByRole('button', { name: /^Remove/ })).toHaveCount(0);
  await expect(d.getByText('Full Body C needs at least one exercise, so this one stays.')).toBeVisible();
});

test.describe('the open bar of a cardio-only Session counts Bouts', () => {
  const ROWER = { ...BIKE, id: 16, exercise_id: 151, exercise_name: 'Rowing Machine', position: 1 };

  test('one cardio Slot: 0 of 1 bout, then 1 of 1 once logged', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501, slots: [], cardio: cardioMock({ slots: [BIKE] }) });
    await page.goto('/train?program_id=1');
    const bar = page.locator('.training-bar__count');
    await expect(bar).toHaveText('0 of 1 bout');
    await page.getByRole('button', { name: 'Log Stationary Bike' }).click();
    await page.getByRole('dialog').getByLabel('Minutes').fill('30');
    await page.getByRole('dialog').getByRole('button', { name: 'Log bout' }).click();
    await expect(bar).toHaveText('1 of 1 bout');
  });

  test('two cardio Slots read in the plural', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501, slots: [], cardio: cardioMock({ slots: [BIKE, ROWER] }) });
    await page.goto('/train?program_id=1');
    await expect(page.locator('.training-bar__count')).toHaveText('0 of 2 bouts');
  });

  test('a Session with sets still counts sets', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501, cardio: cardioMock({ slots: [BIKE] }) });
    await page.goto('/train?program_id=1');
    await expect(page.locator('.training-bar__count')).toHaveText('0 of 6 sets');
  });
});
