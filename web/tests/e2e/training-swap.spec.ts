import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { setTheme } from './fixtures';
import { DEFAULT_SLOTS, mockTraining, psIdForSlot, type SlotFixture, type TrainingScenario } from './trainingFixtures';
import { mockSwap, type SwapScenario } from './swapFixtures';

/**
 * Tickets 150 and 152 -- swap an exercise, for good or just this session,
 * from an open Session or a finished one. Offered on every block, logged or
 * not; the sheet names old, new, the scope and the sets that move before
 * anything is written.
 */

const BENCH = psIdForSlot(11);
const SQUAT = psIdForSlot(12);
const SENTENCE =
  "From now on Push day does Incline Press instead of Back Squat. This session's slot becomes " +
  'Incline Press too. Its weight starts over at what you lift.';
const BENCH_FOR_GOOD =
  "From now on Push day does Incline Press instead of Bench Press. This session's slot becomes " +
  'Incline Press too. Its weight starts over at what you lift.';
const BENCH_JUST_THIS_SESSION = "This session's Bench Press becomes Incline Press. Push day still does Bench Press next time.";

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

async function pickIncline(page: Page, from = 'Back Squat') {
  await swapButton(page, from).click();
  const dialog = page.getByRole('dialog', { name: `Swap ${from}` });
  await dialog.getByLabel('Search exercises').fill('incl');
  await dialog.getByRole('button', { name: /^Incline Press/ }).click();
  return dialog;
}

test.describe('an open session', () => {
  test('Swap shows on a logged block and on an unlogged one', async ({ page }) => {
    await setUp(page, openWithBenchLogged);
    await page.goto('/train?program_id=1');

    await expect(swapButton(page, 'Back Squat')).toBeVisible();
    await expect(swapButton(page, 'Bench Press')).toBeVisible();
  });

  test('a logged block lists the sets that move; an unlogged one has no sets line', async ({ page }) => {
    await setUp(page, {
      openSessionId: 501,
      initialLogged: { [BENCH]: [{ reps: 4, load: 0 }, { reps: 3, load: 0 }] },
    });
    await page.goto('/train?program_id=1');
    let dialog = await pickIncline(page, 'Bench Press');
    await expect(dialog.getByTestId('swap-sets')).toHaveText(
      'Your 2 logged sets (bodyweight × 4, bodyweight × 3) move to Incline Press.',
    );
    await dialog.getByRole('button', { name: 'Back' }).click();
    await dialog.getByRole('button', { name: 'Cancel' }).click();

    dialog = await pickIncline(page);
    await expect(dialog.getByTestId('swap-effect')).toHaveText(SENTENCE);
    await expect(dialog.getByTestId('swap-sets')).toHaveCount(0);
  });

  test('the scope choice defaults to from now on and changes the effect copy', async ({ page }) => {
    await setUp(page, openWithBenchLogged);
    await page.goto('/train?program_id=1');
    const dialog = await pickIncline(page, 'Bench Press');
    const scope = dialog.getByRole('radiogroup', { name: 'How long' });

    await expect(scope.getByRole('radio', { name: 'From now on' })).toHaveAttribute('aria-checked', 'true');
    await expect(dialog.getByTestId('swap-effect')).toHaveText(BENCH_FOR_GOOD);
    await expect(dialog.getByTestId('swap-sets')).toHaveText('Your 1 logged set (135.0 lb × 10) moves to Incline Press.');

    await scope.getByRole('radio', { name: 'Just this session' }).click();
    await expect(scope.getByRole('radio', { name: 'Just this session' })).toHaveAttribute('aria-checked', 'true');
    await expect(dialog.getByTestId('swap-effect')).toHaveText(BENCH_JUST_THIS_SESSION);

    await scope.getByRole('radio', { name: 'From now on' }).click();
    await expect(dialog.getByTestId('swap-effect')).toHaveText(BENCH_FOR_GOOD);
  });

  test('just this session sends for_good false, and the sets show under the new name', async ({ page }) => {
    const { swapCalls } = await setUp(page, openWithBenchLogged);
    await page.goto('/train?program_id=1');
    const dialog = await pickIncline(page, 'Bench Press');
    await dialog.getByRole('radiogroup', { name: 'How long' }).getByRole('radio', { name: 'Just this session' }).click();
    await dialog.getByRole('button', { name: 'Swap to Incline Press' }).click();

    await expect(dialog).toHaveCount(0);
    expect(swapCalls.swaps).toEqual([
      { sessionId: 501, body: { prescribed_set_id: BENCH, exercise_id: 105, for_good: false } },
    ]);
    await expect(block(page, 'Incline Press').getByRole('button', { name: /^Edit set 1: 10 reps/ })).toBeVisible();
    await expect(block(page, 'Bench Press')).toHaveCount(0);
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
    expect(swapCalls.swaps).toEqual([
      { sessionId: 501, body: { prescribed_set_id: SQUAT, exercise_id: 105, for_good: true } },
    ]);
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
      refuse: { status: 409, detail: 'this session already has Incline Press' },
    });
    await page.goto('/train?program_id=1');
    const dialog = await pickIncline(page);
    await dialog.getByRole('button', { name: 'Swap to Incline Press' }).click();

    await expect(dialog.getByText('this session already has Incline Press')).toBeVisible();
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Back' }).click();
    await expect(dialog.getByLabel('Search exercises')).toBeVisible();
  });
});

test.describe('a finished session', () => {
  test('Swap shows on a logged block and on an unlogged one, and its sheet is a Correction', async ({ page }) => {
    const { swapCalls } = await setUp(page, finishedWithBenchLogged);
    await page.goto('/train/sessions/501');

    await expect(swapButton(page, 'Back Squat')).toBeVisible();
    await expect(swapButton(page, 'Bench Press')).toBeVisible();

    const dialog = await pickIncline(page);
    await expect(dialog.getByText('Correction', { exact: true })).toBeVisible();
    await expect(dialog).toContainText('This session is finished. Swapping changes what the record says you did.');
    await expect(dialog.getByTestId('swap-effect')).toHaveText(SENTENCE);

    await dialog.getByRole('button', { name: 'Swap to Incline Press' }).click();
    await expect(block(page, 'Incline Press').getByRole('button', { name: 'Add set 1' })).toBeVisible();
    expect(swapCalls.swaps).toEqual([
      { sessionId: 501, body: { prescribed_set_id: SQUAT, exercise_id: 105, for_good: true } },
    ]);
  });

  test('a logged block swaps just this session as a Correction, and its sets move', async ({ page }) => {
    const { swapCalls } = await setUp(page, finishedWithBenchLogged);
    await page.goto('/train/sessions/501');
    const dialog = await pickIncline(page, 'Bench Press');
    await expect(dialog.getByText('Correction', { exact: true })).toBeVisible();
    await dialog.getByRole('radiogroup', { name: 'How long' }).getByRole('radio', { name: 'Just this session' }).click();
    await expect(dialog.getByTestId('swap-effect')).toHaveText(BENCH_JUST_THIS_SESSION);
    await expect(dialog.getByTestId('swap-sets')).toHaveText('Your 1 logged set (135.0 lb × 10) moves to Incline Press.');

    await dialog.getByRole('button', { name: 'Swap to Incline Press' }).click();
    await expect(dialog).toHaveCount(0);
    expect(swapCalls.swaps).toEqual([
      { sessionId: 501, body: { prescribed_set_id: BENCH, exercise_id: 105, for_good: false } },
    ]);
    await expect(block(page, 'Incline Press').getByRole('button', { name: /^Edit set 1: 10 reps/ })).toBeVisible();
  });
});

for (const theme of ['light', 'dark'] as const) {
  test(`axe: no violations on the swap picker and its confirm step (${theme})`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await setUp(page, finishedWithBenchLogged);
    await page.goto('/train/sessions/501');
    await setTheme(page, theme);
    await page.reload();
    await swapButton(page, 'Bench Press').click();
    await expect(page.getByRole('dialog').getByRole('button', { name: /^Incline Press/ })).toBeVisible();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    await page.getByRole('dialog').getByRole('button', { name: /^Incline Press/ }).click();
    await expect(page.getByTestId('swap-sets')).toBeVisible();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    await page.getByRole('radio', { name: 'Just this session' }).click();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}
