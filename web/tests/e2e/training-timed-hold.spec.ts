import { test, expect, type Locator, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { setTheme } from './fixtures';
import { mockSwap } from './swapFixtures';
import {
  DEFAULT_SLOTS,
  PLANK_EXERCISE_ID,
  mockTraining,
  psIdForSlot,
  type SlotFixture,
  type TrainingScenario,
} from './trainingFixtures';

/**
 * Ticket 155 -- a timed hold counts seconds and asks no effort. The server
 * says which exercises are holds (`timed`) and keeps the seconds in `reps`;
 * the screen only words them.
 */

const [BENCH_SLOT] = DEFAULT_SLOTS;
const PLANK_SLOT: SlotFixture = {
  ...BENCH_SLOT,
  id: 15,
  exercise_id: PLANK_EXERCISE_ID,
  position: 1,
  target_sets: 2,
  rep_lo: 30,
  rep_hi: 60,
  load: 0,
  bodyweight: true,
};
const PLANK = psIdForSlot(PLANK_SLOT.id);
const SLOTS = [BENCH_SLOT, PLANK_SLOT];
const OPEN: TrainingScenario = { openSessionId: 501, slots: SLOTS };

async function openTrain(page: Page, scenario: TrainingScenario = OPEN, url = '/train?program_id=1') {
  const { calls } = await mockTraining(page, { ...OPEN, ...scenario });
  await page.goto(url);
  return calls;
}

const plank = (page: Page) => page.locator('.training-exercise', { hasText: 'Plank' });
const bench = (page: Page) => page.locator('.training-exercise', { hasText: 'Bench Press' });
const field = (dialog: Locator, name: 'Reps' | 'Seconds' | 'Weight') =>
  dialog.getByRole('button', { name, exact: true });
const effort = (dialog: Locator) => dialog.getByRole('radiogroup', { name: 'How many reps were left' });

async function type(dialog: Locator, keys: string) {
  for (const key of keys) await dialog.getByRole('button', { name: key, exact: true }).click();
}

async function openPlankSheet(page: Page, position: number): Promise<Locator> {
  await plank(page).getByRole('button', { name: String(position), exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  return dialog;
}

test.describe('the words', () => {
  test('the preview and the open block read seconds, a rep exercise keeps its reps', async ({ page }) => {
    await openTrain(page, { openSessionId: undefined });
    const rows = page.locator('.rows li');
    await expect(rows.filter({ hasText: 'Plank' })).toContainText('2 × 30-60 s · bodyweight');
    await expect(rows.filter({ hasText: 'Bench Press' })).toContainText('× 8-10');
    await expect(rows.filter({ hasText: 'Plank' })).not.toContainText('reps');

    await page.getByRole('button', { name: 'Start session' }).click();
    await expect(plank(page).locator('.training-exercise__target')).toHaveText('2 × 30-60 s · bodyweight');
    await expect(bench(page).locator('.training-exercise__target')).toContainText('× 8-10');
  });

  test('a set chip reads 43 s, and 60 and over read as a clock', async ({ page }) => {
    await openTrain(page, {
      initialLogged: { [PLANK]: [{ reps: 43, load: 0 }, { reps: 65, load: 0 }] },
    });
    const chips = plank(page).getByRole('list', { name: 'Sets for Plank' });
    await expect(chips.getByRole('button', { name: 'Edit set 1: 43 s at 0.0 lb' })).toHaveText('43 s');
    await expect(chips.getByRole('button', { name: 'Edit set 2: 1:05 at 0.0 lb' })).toHaveText('1:05');
  });
});

test.describe('the set sheet', () => {
  test('says Seconds, offers no effort, and sends the seconds with rir null', async ({ page }) => {
    const calls = await openTrain(page);
    const dialog = await openPlankSheet(page, 1);

    await expect(field(dialog, 'Seconds')).toHaveText('1:00');
    await expect(field(dialog, 'Reps')).toHaveCount(0);
    await expect(effort(dialog)).toHaveCount(0);
    await expect(dialog).toContainText('target 30–60 s');

    await type(dialog, '4');
    await expect(field(dialog, 'Seconds')).toHaveText('4 s');
    await type(dialog, '3');
    await expect(field(dialog, 'Seconds')).toHaveText('43 s');
    await dialog.getByRole('button', { name: 'Backspace' }).click();
    await dialog.getByRole('button', { name: 'Backspace' }).click();
    await type(dialog, '65');
    await expect(field(dialog, 'Seconds')).toHaveText('1:05');
    await dialog.getByRole('button', { name: 'Log set' }).click();

    await expect(plank(page).getByRole('button', { name: 'Edit set 1: 1:05 at 0.0 lb' })).toBeVisible();
    expect(calls.posts).toEqual([{ prescribed_set_id: PLANK, reps: 65, load: 0, rir: null }]);
  });

  test('a rep exercise still says Reps and still asks effort', async ({ page }) => {
    await openTrain(page);
    await bench(page).getByRole('button', { name: '1', exact: true }).click();
    const dialog = page.getByRole('dialog');
    await expect(field(dialog, 'Reps')).toBeVisible();
    await expect(field(dialog, 'Seconds')).toHaveCount(0);
    await expect(effort(dialog).getByRole('radio')).toHaveCount(4);
  });

  test('the next set seeds from the last seconds held', async ({ page }) => {
    await openTrain(page, { initialLogged: { [PLANK]: [{ reps: 43, load: 0 }] } });
    const dialog = await openPlankSheet(page, 2);
    await expect(field(dialog, 'Seconds')).toHaveText('43 s');
  });

  test('editing a set keeps it effort-free and sends rir null', async ({ page }) => {
    const calls = await openTrain(page, { initialLogged: { [PLANK]: [{ reps: 43, load: 0 }] } });
    await plank(page).getByRole('button', { name: 'Edit set 1: 43 s at 0.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await expect(effort(dialog)).toHaveCount(0);
    await expect(dialog).toContainText('Plank · target 30–60 s');
    await expect(field(dialog, 'Seconds')).toHaveText('43 s');
    await type(dialog, '50');
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(plank(page).getByRole('button', { name: 'Edit set 1: 50 s at 0.0 lb' })).toBeVisible();
    expect(calls.puts.map((p) => p.body)).toEqual([{ reps: 50, load: 0, rir: null }]);
  });
});

test.describe('an old set with an effort on it', () => {
  test('saving it clears the effort: a hold sends rir null', async ({ page }) => {
    const calls = await openTrain(page, { initialLogged: { [PLANK]: [{ reps: 43, load: 0, rir: 2 }] } });
    await expect(plank(page).getByRole('button', { name: 'Edit set 1: 43 s at 0.0 lb' })).toHaveText('43 s1-2');
    await plank(page).getByRole('button', { name: 'Edit set 1: 43 s at 0.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await expect(effort(dialog)).toHaveCount(0);
    await expect(dialog.getByRole('button', { name: 'Save' })).toBeEnabled();
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(plank(page).getByRole('button', { name: 'Edit set 1: 43 s at 0.0 lb' })).toHaveText('43 s');
    expect(calls.puts.map((p) => p.body)).toEqual([{ reps: 43, load: 0, rir: null }]);
  });
});

test.describe('the swap sheet', () => {
  test('names a hold\'s logged sets in seconds', async ({ page }) => {
    const slots = SLOTS.map((s) => ({ ...s }));
    await mockTraining(page, { ...OPEN, slots, initialLogged: { [PLANK]: [{ reps: 43, load: 0 }] } });
    await mockSwap(page, slots);
    await page.goto('/train?program_id=1');
    await plank(page).getByRole('button', { name: 'Swap Plank for another exercise' }).click();
    const dialog = page.getByRole('dialog', { name: 'Swap Plank' });
    await dialog.getByLabel('Search exercises').fill('incl');
    await dialog.getByRole('button', { name: /^Incline Press/ }).click();
    await expect(dialog.getByTestId('swap-sets')).toHaveText(
      'Your 1 logged set (bodyweight × 43 s) moves to Incline Press.',
    );
  });
});

test.describe('the finished session', () => {
  const finished: TrainingScenario = {
    openSessionId: 501,
    startFinished: true,
    initialLogged: { [PLANK]: [{ reps: 43, load: 0 }] },
  };

  test('reads seconds, and an added set is a Backfill with no effort', async ({ page }) => {
    const calls = await openTrain(page, finished, '/train/sessions/501');
    await expect(plank(page).locator('.training-exercise__target')).toHaveText('2 × 30-60 s');
    await expect(plank(page).getByRole('button', { name: 'Edit set 1: 43 s at 0.0 lb' })).toBeVisible();

    await plank(page).getByRole('button', { name: 'Add set 2' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog.getByText('Backfill', { exact: true })).toBeVisible();
    await expect(dialog).toContainText('set 2 of 2 · target 30–60 s');
    await expect(effort(dialog)).toHaveCount(0);
    await expect(field(dialog, 'Seconds')).toHaveText('43 s');
    await dialog.getByRole('button', { name: 'Add set' }).click();
    await expect(plank(page).getByRole('button', { name: 'Edit set 2: 43 s at 0.0 lb' })).toBeVisible();
    expect(calls.backfills).toEqual([{ prescribed_set_id: PLANK, reps: 43, load: 0, rir: null }]);
  });

  test('a correction sends seconds and rir null', async ({ page }) => {
    const calls = await openTrain(page, finished, '/train/sessions/501');
    await plank(page).getByRole('button', { name: 'Edit set 1: 43 s at 0.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog.getByText('Correction', { exact: true })).toBeVisible();
    await expect(effort(dialog)).toHaveCount(0);
    await type(dialog, '70');
    await expect(field(dialog, 'Seconds')).toHaveText('1:10');
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(plank(page).getByRole('button', { name: 'Edit set 1: 1:10 at 0.0 lb' })).toBeVisible();
    expect(calls.puts.map((p) => p.body)).toEqual([{ reps: 70, load: 0, rir: null }]);
  });
});

test.describe('accessibility, each theme on its own ground (LVTM-0036)', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(`axe: no violations in the seconds sheet (${theme})`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await openTrain(page, { initialLogged: { [PLANK]: [{ reps: 65, load: 0 }] } });
      await setTheme(page, theme);
      await page.reload();
      await expect(plank(page).getByRole('button', { name: 'Edit set 1: 1:05 at 0.0 lb' })).toBeVisible();
      const dialog = await openPlankSheet(page, 2);
      await expect(field(dialog, 'Seconds')).toHaveText('1:05');
      const results = await new AxeBuilder({ page }).analyze();
      expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
    });
  }
});
