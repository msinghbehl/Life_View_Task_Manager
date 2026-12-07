import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mockTraining } from './trainingFixtures';
import { cardioMock, prescribedIdFor, type CardioScenario } from './cardioFixtures';
import { mockCardEditor } from './cardEditorFixtures';

/**
 * Ticket 176: cardio Slots on a Card, the Bout sheet in a Session, standalone
 * Bouts on /train, and correcting Bouts on a finished Session. Request bodies
 * are asserted because the server folds exactly what is sent: seconds, metres
 * (miles typed, D0), and the Zone you picked, never the prescribed one.
 */

const BIKE = { id: 15, exercise_id: 150, exercise_name: 'Stationary Bike', min_lo: 25, min_hi: 35, zone: 2, notes: 'Easy spin' };
const PACIFIC_TODAY = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Los_Angeles' }).format(new Date());

async function openWithCardio(page: Page, scenario: CardioScenario = { slots: [BIKE] }, finished = false) {
  const cardio = cardioMock(scenario);
  await mockTraining(page, { openSessionId: 501, cardio, startFinished: finished });
  return cardio;
}

const dialog = (page: Page) => page.getByRole('dialog');

async function fillBout(page: Page, values: { min?: string; sec?: string; zone?: number; mi?: string; hr?: string }) {
  const d = dialog(page);
  if (values.min != null) await d.getByLabel('Minutes').fill(values.min);
  if (values.sec != null) await d.getByLabel('Seconds').fill(values.sec);
  if (values.zone != null) await d.getByRole('radio', { name: `Zone ${values.zone}` }).click();
  if (values.mi != null) await d.getByLabel('Distance (mi)').fill(values.mi);
  if (values.hr != null) await d.getByLabel('Avg HR (bpm)').fill(values.hr);
}

test.describe('an open Session', () => {
  test('renders the cardio block after the strength blocks', async ({ page }) => {
    await openWithCardio(page);
    await page.goto('/train?program_id=1');
    const blocks = page.locator('.training-exercise');
    await expect(blocks.last()).toContainText('Stationary Bike');
    await expect(blocks.last().locator('.training-exercise__target')).toHaveText('Zone 2 · 25–35 min');
    await expect(blocks.last()).toContainText('Easy spin');
    await expect(page.locator('.training-bar__count')).toHaveText('0 of 6 sets');
  });

  test('the Bout sheet sends seconds, metres and the picked Zone, then shows the Bout', async ({ page }) => {
    const cardio = await openWithCardio(page);
    await page.goto('/train?program_id=1');
    await page.getByRole('button', { name: 'Log Stationary Bike' }).click();
    await expect(dialog(page).getByRole('radio', { name: 'Zone 2' })).toHaveAttribute('aria-checked', 'true');
    await fillBout(page, { min: '32', sec: '5', zone: 3, mi: '3.36', hr: '141' });
    await dialog(page).getByRole('button', { name: 'Log bout' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(cardio.calls.logs).toEqual([
      { prescribed_bout_id: prescribedIdFor(15), duration_s: 1925, zone: 3, distance_m: 5407, avg_hr: 141 },
    ]);
    await expect(page.getByRole('button', { name: 'Edit bout 32:05 min · 3.36 mi · Zone 3 · 141 bpm' })).toBeVisible();
  });

  test('distance and heart rate are optional; a zero duration is refused before it is sent', async ({ page }) => {
    const cardio = await openWithCardio(page);
    await page.goto('/train?program_id=1');
    await page.getByRole('button', { name: 'Log Stationary Bike' }).click();
    await fillBout(page, { min: '0', sec: '0' });
    await expect(dialog(page).getByRole('button', { name: 'Log bout' })).toBeDisabled();
    await expect(dialog(page).getByText('How long did it take?')).toBeVisible();
    await fillBout(page, { min: '30' });
    await dialog(page).getByRole('button', { name: 'Log bout' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(cardio.calls.logs).toEqual([
      { prescribed_bout_id: prescribedIdFor(15), duration_s: 1800, zone: 2, distance_m: null, avg_hr: null },
    ]);
  });

  test('the sheet has no effort control and passes axe', async ({ page }) => {
    await openWithCardio(page);
    await page.goto('/train?program_id=1');
    await page.getByRole('button', { name: 'Log Stationary Bike' }).click();
    await expect(dialog(page).getByRole('radiogroup', { name: 'How many reps were left' })).toHaveCount(0);
    const results = await new AxeBuilder({ page }).include('[role="dialog"]').analyze();
    expect(results.violations).toEqual([]);
  });

  test('the preview lists the Card cardio after its strength Slots', async ({ page }) => {
    await mockTraining(page, { cardio: cardioMock({ slots: [BIKE] }) });
    await page.goto('/train?program_id=1');
    const rows = page.getByRole('region', { name: 'Next up' }).getByRole('listitem');
    await expect(rows.last()).toHaveText('Stationary BikeZone 2 · 25–35 min');
  });
});

test.describe('a finished Session', () => {
  const logged = { slots: [BIKE], bouts: [{ id: 7001, prescribed_bout_id: prescribedIdFor(15), duration_s: 1925, distance_m: 5407, zone: 2 as const, avg_hr: 141 }] };

  test('corrects a Bout with all four measures', async ({ page }) => {
    const cardio = await openWithCardio(page, logged, true);
    await page.goto('/train/sessions/501');
    await page.getByRole('button', { name: /^Edit bout 32:05/ }).click();
    await expect(dialog(page).getByRole('note')).toContainText('Correction');
    await expect(dialog(page).getByLabel('Distance (mi)')).toHaveValue('3.36');
    await fillBout(page, { min: '30', sec: '0', mi: '' });
    await dialog(page).getByRole('button', { name: 'Save' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(cardio.calls.corrections).toEqual([
      { id: 7001, body: { duration_s: 1800, zone: 2, distance_m: null, avg_hr: 141 } },
    ]);
    await expect(page.getByRole('button', { name: 'Edit bout 30 min · Zone 2 · 141 bpm' })).toBeVisible();
  });

  test('Save stays off until something changes', async ({ page }) => {
    await openWithCardio(page, logged, true);
    await page.goto('/train/sessions/501');
    await page.getByRole('button', { name: /^Edit bout 32:05/ }).click();
    await expect(dialog(page).getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  test('voids a Bout on the second tap', async ({ page }) => {
    const cardio = await openWithCardio(page, logged, true);
    await page.goto('/train/sessions/501');
    await page.getByRole('button', { name: /^Edit bout 32:05/ }).click();
    await dialog(page).getByRole('button', { name: 'Remove bout' }).click();
    expect(cardio.calls.voids).toEqual([]);
    await dialog(page).getByRole('button', { name: 'Tap again to remove' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(cardio.calls.voids).toEqual([7001]);
    await expect(page.getByRole('button', { name: /^Edit bout/ })).toHaveCount(0);
  });

  test('adding a Bout is a Backfill on its own route', async ({ page }) => {
    const cardio = await openWithCardio(page, logged, true);
    await page.goto('/train/sessions/501');
    await page.getByRole('button', { name: 'Add a Stationary Bike bout' }).click();
    await expect(dialog(page).getByRole('note')).toContainText('Backfill');
    await fillBout(page, { min: '10' });
    await dialog(page).getByRole('button', { name: 'Add bout' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(cardio.calls.logs).toEqual([]);
    expect(cardio.calls.backfills).toEqual([
      { prescribed_bout_id: prescribedIdFor(15), duration_s: 600, zone: 2, distance_m: null, avg_hr: null },
    ]);
  });
});

test.describe('standalone cardio', () => {
  test('logs a Bout dated today by default and lists it under Recent cardio', async ({ page }) => {
    const cardio = cardioMock();
    await mockTraining(page, { cardio });
    await page.goto('/train?program_id=1');
    await page.getByRole('button', { name: 'Log cardio' }).click();
    await dialog(page).getByLabel('Search exercises').fill('row');
    await dialog(page).getByRole('button', { name: /^Rowing Machine/ }).click();
    await expect(dialog(page).getByLabel('Date')).toHaveValue(PACIFIC_TODAY);
    await fillBout(page, { min: '20', zone: 4, mi: '2.5' });
    await dialog(page).getByRole('button', { name: 'Log bout' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(cardio.calls.standalone).toEqual([
      { exercise_id: 151, performed_on: PACIFIC_TODAY, duration_s: 1200, zone: 4, distance_m: 4023, avg_hr: null },
    ]);
    const recent = page.getByRole('list', { name: 'Recent cardio' });
    await expect(recent.getByRole('button')).toHaveCount(1);
    await expect(recent).toContainText('Rowing Machine');
    await expect(recent).toContainText(/\w{3}, \w{3} \d{1,2} · 20 min · 2\.50 mi · Zone 4/);
  });

  test('a past date is sent as picked', async ({ page }) => {
    const cardio = cardioMock();
    await mockTraining(page, { cardio });
    await page.goto('/train?program_id=1');
    await page.getByRole('button', { name: 'Log cardio' }).click();
    await dialog(page).getByRole('button', { name: /^Stationary Bike/ }).click();
    await dialog(page).getByLabel('Date').fill('2026-11-01');
    await fillBout(page, { min: '45' });
    await dialog(page).getByRole('button', { name: 'Log bout' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(cardio.calls.standalone[0]).toMatchObject({ exercise_id: 150, performed_on: '2026-11-01', duration_s: 2700 });
  });
});

test.describe('the Card editor', () => {
  test('adds a cardio Slot after the strength Slots', async ({ page }) => {
    const calls = await mockCardEditor(page);
    await page.goto('/train/program?program_id=1');
    await page.getByRole('button', { name: 'Add cardio to Full Body C' }).click();
    await dialog(page).getByLabel('Search exercises').fill('bike');
    await dialog(page).getByRole('button', { name: /^Stationary Bike/ }).click();
    await expect(dialog(page).getByLabel('Minutes low')).toHaveValue('25');
    await dialog(page).getByRole('radio', { name: 'Zone 3' }).click();
    await dialog(page).getByLabel('Step (min)').fill('0');
    await dialog(page).getByLabel('Notes').fill('4 x 4 min hard');
    await dialog(page).getByRole('button', { name: 'Add Stationary Bike' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(calls.cardioAdds).toEqual([
      { cardId: 3, body: { exercise_id: 150, min_lo: 25, min_hi: 35, zone: 3, increment: 0, notes: '4 x 4 min hard' } },
    ]);
    const card = page.getByRole('region', { name: /^Full Body C/ });
    await expect(card.getByRole('button', { name: /^Edit / })).toHaveText([/^Hack Squat/, 'Stationary BikeZone 3 · 25–35 min']);
  });

  test('Add your own creates a cardio Exercise and picks it', async ({ page }) => {
    const calls = await mockCardEditor(page);
    await page.goto('/train/program?program_id=1');
    await page.getByRole('button', { name: 'Add cardio to Full Body A' }).click();
    await dialog(page).getByLabel('Name').fill('Outdoor Run');
    await dialog(page).getByRole('button', { name: 'Add Outdoor Run' }).click();
    await expect(dialog(page).getByRole('button', { name: 'Change exercise (Outdoor Run)' })).toBeVisible();
    expect(calls.ownExercises).toEqual([{ name: 'Outdoor Run', equipment: null }]);
  });

  test('an edit sends only what changed', async ({ page }) => {
    const calls = await mockCardEditor(page);
    await page.goto('/train/program?program_id=1');
    await page.getByRole('button', { name: 'Add cardio to Full Body A' }).click();
    await dialog(page).getByRole('button', { name: /^Stationary Bike/ }).click();
    await dialog(page).getByRole('button', { name: 'Add Stationary Bike' }).click();
    await page.getByRole('button', { name: 'Edit Stationary Bike' }).click();
    await expect(dialog(page).getByRole('button', { name: 'Save' })).toBeDisabled();
    await dialog(page).getByLabel('Minutes high').fill('40');
    await dialog(page).getByRole('button', { name: 'Save' }).click();
    await expect(dialog(page)).toHaveCount(0);
    expect(calls.cardioEdits).toEqual([{ slotId: 950, body: { min_hi: 40 } }]);
  });
});
