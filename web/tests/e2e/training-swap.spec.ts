import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { setTheme } from './fixtures';
import { DEFAULT_SLOTS, mockTraining, psIdForSlot, type SlotFixture, type TrainingScenario } from './trainingFixtures';
import { mockSwap, type SwapScenario } from './swapFixtures';

/**
 * Ticket 150 -- swap an exercise for good, from an open Session or a finished
 * one. Offered only on a block with no live sets; the sheet names old, new
 * and the calibration line before anything is written.
 */

const BENCH = psIdForSlot(11);
const SQUAT = psIdForSlot(12);
const SENTENCE =
  "From now on Push day does Incline Press instead of Back Squat. This session's slot becomes " +
  'Incline Press too. Its weight starts over at what you lift.';

const block = (page: Page, name: string) =>
  page.locator('.training-exercise', { has: page.locator('.training-exercise__name', { hasText: name }) });
const swapButton = (page: Page, name: string) =>
  block(page, name).getByRole('button', { name: `Swap ${name} for another exercise` });

async function setUp(page: Page, scenario: TrainingScenario, swap: SwapScenario = {}) {
  const slots: SlotFixture[] = DEFAULT_SLOTS.map((s) => ({ ...s }));
  const { calls } = await mockTraining(page, { ...scenario, slots });
  const swapCalls = await mockSwap(page, slots, swap);
  return { calls, swapCalls };
}

const openWithBenchLogged: TrainingScenario = {
  openSessionId: 501,
  initialLogged: { [BENCH]: [{ reps: 10, load: 1350, rir: 3 }] },
};
const finishedWithBenchLogged: TrainingScenario = { ...openWithBenchLogged, startFinished: true };

async function pickIncline(page: Page) {
  await swapButton(page, 'Back Squat').click();
  const dialog = page.getByRole('dialog', { name: 'Swap Back Squat' });
  await dialog.getByLabel('Search exercises').fill('incl');
  await dialog.getByRole('button', { name: /^Incline Press/ }).click();
  return dialog;
}

test.describe('an open session', () => {
  test('Swap shows only on a block with no live sets', async ({ page }) => {
    await setUp(page, openWithBenchLogged);
    await page.goto('/train?program_id=1');

    await expect(swapButton(page, 'Back Squat')).toBeVisible();
    await expect(block(page, 'Bench Press').getByRole('button', { name: /^Swap / })).toHaveCount(0);
  });

  test('the picker hides what the card already does and what the gym lacks', async ({ page }) => {
    await setUp(page, openWithBenchLogged, { unavailable: [106] });
    await page.goto('/train?program_id=1');
    await swapButton(page, 'Back Squat').click();
    const dialog = page.getByRole('dialog', { name: 'Swap Back Squat' });
    const results = dialog.getByRole('list', { name: 'Exercises' });

    await expect(results.getByRole('button', { name: /^Chin-Up/ })).toBeVisible();
    await expect(results.getByRole('button')).toHaveCount(2);
    await expect(results.getByRole('button', { name: /^Bench Press/ })).toHaveCount(0);
    await expect(results.getByRole('button', { name: /^Back Squat/ })).toHaveCount(0);
    await expect(results.getByRole('button', { name: /^Incline Walk/ })).toHaveCount(0);

    await dialog.getByLabel('Search exercises').fill('chin');
    await expect(results.getByRole('button')).toHaveCount(1);
  });

  test('the sheet names old, new and the calibration line, then swaps this session', async ({ page }) => {
    const { swapCalls } = await setUp(page, openWithBenchLogged);
    await page.goto('/train?program_id=1');
    const dialog = await pickIncline(page);

    await expect(dialog.getByTestId('swap-effect')).toHaveText(SENTENCE);
    await expect(dialog.getByText('Correction', { exact: true })).toHaveCount(0);
    expect(swapCalls.swaps).toEqual([]);

    await dialog.getByRole('button', { name: 'Swap to Incline Press' }).click();
    await expect(dialog).toHaveCount(0);
    expect(swapCalls.swaps).toEqual([{ sessionId: 501, body: { prescribed_set_id: SQUAT, exercise_id: 105 } }]);
    await expect(block(page, 'Incline Press')).toBeVisible();
    await expect(block(page, 'Back Squat')).toHaveCount(0);
  });

  test("an exercise another card does says that card keeps its own weights", async ({ page }) => {
    await setUp(page, openWithBenchLogged);
    await page.goto('/train?program_id=1');
    await swapButton(page, 'Back Squat').click();
    const dialog = page.getByRole('dialog', { name: 'Swap Back Squat' });
    await dialog.getByLabel('Search exercises').fill('chin');
    await dialog.getByRole('button', { name: /^Chin-Up/ }).click();

    await expect(dialog.getByTestId('swap-effect')).toContainText('Chin-Up on Pull day keeps its own weights.');
  });

  test("a refusal shows the server's reason and writes nothing on screen", async ({ page }) => {
    await setUp(page, openWithBenchLogged, {
      refuse: { status: 409, detail: 'Back Squat has 1 logged set(s) here; a swap would re-label lifted sets' },
    });
    await page.goto('/train?program_id=1');
    const dialog = await pickIncline(page);
    await dialog.getByRole('button', { name: 'Swap to Incline Press' }).click();

    await expect(dialog.getByText('Back Squat has 1 logged set(s) here')).toBeVisible();
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Back' }).click();
    await expect(dialog.getByLabel('Search exercises')).toBeVisible();
  });
});

test.describe('a finished session', () => {
  test('Swap shows only on a block with no live sets, and its sheet is a Correction', async ({ page }) => {
    const { swapCalls } = await setUp(page, finishedWithBenchLogged);
    await page.goto('/train/sessions/501');

    await expect(swapButton(page, 'Back Squat')).toBeVisible();
    await expect(block(page, 'Bench Press').getByRole('button', { name: /^Swap / })).toHaveCount(0);

    const dialog = await pickIncline(page);
    await expect(dialog.getByText('Correction', { exact: true })).toBeVisible();
    await expect(dialog).toContainText('This session is finished. Swapping changes what the record says you did.');
    await expect(dialog.getByTestId('swap-effect')).toHaveText(SENTENCE);

    await dialog.getByRole('button', { name: 'Swap to Incline Press' }).click();
    await expect(block(page, 'Incline Press').getByRole('button', { name: 'Add set 1' })).toBeVisible();
    expect(swapCalls.swaps).toEqual([{ sessionId: 501, body: { prescribed_set_id: SQUAT, exercise_id: 105 } }]);
  });
});

for (const theme of ['light', 'dark'] as const) {
  test(`axe: no violations on the swap picker and its confirm step (${theme})`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await setUp(page, finishedWithBenchLogged);
    await page.goto('/train/sessions/501');
    await setTheme(page, theme);
    await page.reload();
    await swapButton(page, 'Back Squat').click();
    await expect(page.getByRole('dialog').getByRole('button', { name: /^Incline Press/ })).toBeVisible();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    await page.getByRole('dialog').getByRole('button', { name: /^Incline Press/ }).click();
    await expect(page.getByTestId('swap-effect')).toBeVisible();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}
