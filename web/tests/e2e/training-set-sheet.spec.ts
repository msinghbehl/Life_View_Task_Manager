import { test, expect, type Locator, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { setTheme } from './fixtures';
import { DEFAULT_SLOTS, mockTraining, psIdForSlot, type TrainingScenario } from './trainingFixtures';
import { mockProgression, UNKNOWN_LOAD_SLOT, mockExerciseEquipment } from './trainingRampInFixtures';

/**
 * Ticket 141 -- the set sheet types its weight, remembers reps, asks effort
 * per set, and edits what was already logged (open and finished Sessions).
 */

const BENCH = psIdForSlot(11);

async function openTrain(page: Page, scenario: TrainingScenario = { openSessionId: 501 }) {
  const { calls } = await mockTraining(page, scenario);
  await page.goto('/train?program_id=1');
  return calls;
}

const bench = (page: Page) => page.locator('.training-exercise', { hasText: 'Bench Press' });

async function openLogSheet(page: Page, position: number): Promise<Locator> {
  await bench(page).getByRole('button', { name: String(position), exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  return dialog;
}

async function type(dialog: Locator, keys: string) {
  for (const key of keys) await dialog.getByRole('button', { name: key, exact: true }).click();
}

const field = (dialog: Locator, name: 'Reps' | 'Weight') =>
  dialog.getByRole('button', { name, exact: true });

test.describe('the keypad', () => {
  test('a typed weight of 47.5 logs 475, and the iOS keyboard has nothing to open', async ({ page }) => {
    const calls = await openTrain(page);
    const dialog = await openLogSheet(page, 1);

    await expect(dialog.locator('input, textarea')).toHaveCount(0);
    await field(dialog, 'Weight').click();
    await type(dialog, '47.5');
    await expect(field(dialog, 'Weight')).toHaveText('47.5 lb');
    await dialog.getByRole('button', { name: 'Log set' }).click();

    await expect(page.getByText('1 of 6 sets')).toBeVisible();
    expect(calls.posts).toEqual([{ prescribed_set_id: BENCH, reps: 10, load: 475, rir: null }]);
  });

  test('Reps is selected on open and "." is disabled there, enabled for Weight', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);

    await expect(field(dialog, 'Reps')).toHaveAttribute('aria-pressed', 'true');
    await expect(field(dialog, 'Weight')).toHaveAttribute('aria-pressed', 'false');
    await expect(dialog.getByRole('button', { name: '.', exact: true })).toBeDisabled();

    await field(dialog, 'Weight').click();
    await expect(field(dialog, 'Weight')).toHaveAttribute('aria-pressed', 'true');
    await expect(dialog.getByRole('button', { name: '.', exact: true })).toBeEnabled();
  });

  test('the first key replaces a freshly selected field and later keys append', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);

    await expect(field(dialog, 'Reps')).toHaveText('10');
    await type(dialog, '1');
    await expect(field(dialog, 'Reps')).toHaveText('1');
    await type(dialog, '2');
    await expect(field(dialog, 'Reps')).toHaveText('12');

    await dialog.getByRole('button', { name: 'Backspace' }).click();
    await expect(field(dialog, 'Reps')).toHaveText('1');
  });

  test('weight takes one decimal place and no second point', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);

    await field(dialog, 'Weight').click();
    await type(dialog, '47.55');
    await expect(field(dialog, 'Weight')).toHaveText('47.5 lb');
    await type(dialog, '.');
    await expect(field(dialog, 'Weight')).toHaveText('47.5 lb');
  });

  test('minus and plus step reps by 1 and weight by 2.5, clamped at 0', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);

    await dialog.getByRole('button', { name: 'Increase by 1' }).click();
    await expect(field(dialog, 'Reps')).toHaveText('11');
    await dialog.getByRole('button', { name: 'Increase by 2.5' }).click();
    await expect(field(dialog, 'Weight')).toHaveText('137.5 lb');
    await dialog.getByRole('button', { name: 'Decrease by 2.5' }).click();
    await dialog.getByRole('button', { name: 'Decrease by 2.5' }).click();
    await expect(field(dialog, 'Weight')).toHaveText('132.5 lb');

    await field(dialog, 'Weight').click();
    await type(dialog, '1');
    await dialog.getByRole('button', { name: 'Decrease by 2.5' }).click();
    await expect(field(dialog, 'Weight')).toHaveText('Bodyweight');
    await dialog.getByRole('button', { name: 'Log set' }).click();
    await expect(page.getByText('1 of 6 sets')).toBeVisible();
  });

  test('Log set stays disabled at 0 reps', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);
    await type(dialog, '0');
    await expect(dialog.getByRole('button', { name: 'Log set' })).toBeDisabled();
  });
});

test.describe('seeds', () => {
  test('reps are seeded from the previous set this session, not rep_hi', async ({ page }) => {
    await openTrain(page, {
      openSessionId: 501,
      initialLogged: { [BENCH]: [{ reps: 7, load: 1350 }] },
    });
    const dialog = await openLogSheet(page, 2);
    await expect(field(dialog, 'Reps')).toHaveText('7');
    await expect(field(dialog, 'Weight')).toHaveText('135.0 lb');
  });

  test('a set logged in the sheet seeds the next one', async ({ page }) => {
    await openTrain(page);
    let dialog = await openLogSheet(page, 1);
    await type(dialog, '8');
    await dialog.getByRole('button', { name: 'Log set' }).click();
    await expect(page.getByText('1 of 6 sets')).toBeVisible();

    dialog = await openLogSheet(page, 2);
    await expect(field(dialog, 'Reps')).toHaveText('8');
  });
});

test.describe('effort, per set', () => {
  const radiogroup = (dialog: Locator) => dialog.getByRole('radiogroup', { name: 'How many reps were left' });

  test('four efforts, hardest first, each one a radio', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);
    const radios = radiogroup(dialog).getByRole('radio');
    await expect(radios).toHaveText(['Failed', '0-1 left', '1-2 left', '3+ left']);
    for (const radio of await radios.all()) {
      const box = await radio.boundingBox();
      expect(box && box.width >= 24 && box.height >= 24, JSON.stringify(box)).toBe(true);
    }
  });

  test('set 2 opens with no effort picked after set 1 was logged with one', async ({ page }) => {
    const calls = await openTrain(page);
    let dialog = await openLogSheet(page, 1);
    await radiogroup(dialog).getByRole('radio', { name: '1-2 left' }).click();
    await expect(radiogroup(dialog).getByRole('radio', { name: '1-2 left' })).toBeChecked();
    await dialog.getByRole('button', { name: 'Log set' }).click();
    await expect(page.getByText('1 of 6 sets')).toBeVisible();

    dialog = await openLogSheet(page, 2);
    await expect(radiogroup(dialog).getByRole('radio', { checked: true })).toHaveCount(0);
    await dialog.getByRole('button', { name: 'Log set' }).click();
    await expect(page.getByText('2 of 6 sets')).toBeVisible();

    expect(calls.posts.map((p) => p.rir)).toEqual([2, null]);
  });

  test('tapping the picked effort clears it, and Log set works with none', async ({ page }) => {
    const calls = await openTrain(page);
    const dialog = await openLogSheet(page, 1);
    const failed = radiogroup(dialog).getByRole('radio', { name: 'Failed' });
    await failed.click();
    await expect(failed).toBeChecked();
    await failed.click();
    await expect(failed).not.toBeChecked();
    await dialog.getByRole('button', { name: 'Log set' }).click();
    await expect(page.getByText('1 of 6 sets')).toBeVisible();
    expect(calls.posts[0].rir).toBeNull();
  });

  test('each effort is sent as its own rir and shows as a mark on the chip', async ({ page }) => {
    const calls = await openTrain(page, {
      openSessionId: 501,
      initialLogged: {
        [BENCH]: [
          { reps: 10, load: 1350, rir: 0 },
          { reps: 9, load: 1350, rir: 1 },
          { reps: 9, load: 1350, rir: 2 },
          { reps: 8, load: 1350, rir: 3 },
        ],
      },
    });
    const chips = bench(page).getByRole('list', { name: 'Sets for Bench Press' });
    await expect(chips.getByRole('button', { name: 'Edit set 1: 10 reps at 135.0 lb' })).toContainText('F');
    await expect(chips.getByRole('button', { name: 'Edit set 2: 9 reps at 135.0 lb' })).toContainText('0-1');
    await expect(chips.getByRole('button', { name: 'Edit set 3: 9 reps at 135.0 lb' })).toContainText('1-2');
    await expect(chips.getByRole('button', { name: 'Edit set 4: 8 reps at 135.0 lb' })).toContainText('3+');
    expect(calls.posts).toEqual([]);
  });
});

test.describe('editing a logged set', () => {
  const seeded: TrainingScenario = {
    openSessionId: 501,
    initialLogged: {
      [BENCH]: [
        { reps: 10, load: 1350, rir: 2 },
        { reps: 9, load: 1350, rir: null },
      ],
    },
  };

  test('a done chip opens the sheet prefilled, and Save is disabled until something changed', async ({ page }) => {
    await openTrain(page, seeded);
    await bench(page).getByRole('button', { name: 'Edit set 1: 10 reps at 135.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toContainText('Edit set 1');
    await expect(field(dialog, 'Reps')).toHaveText('10');
    await expect(field(dialog, 'Weight')).toHaveText('135.0 lb');
    await expect(dialog.getByRole('radio', { name: '1-2 left' })).toBeChecked();
    await expect(dialog.getByText('This session is finished')).toHaveCount(0);

    const save = dialog.getByRole('button', { name: 'Save' });
    await expect(save).toBeDisabled();
    await type(dialog, '9');
    await expect(save).toBeEnabled();
    await field(dialog, 'Reps').click();
    await type(dialog, '10');
    await expect(save).toBeDisabled();
  });

  test('Save sends the full triple, never fires rest, and the chip shows the correction', async ({ page }) => {
    const calls = await openTrain(page, seeded);
    await bench(page).getByRole('button', { name: 'Edit set 2: 9 reps at 135.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await type(dialog, '8');
    await dialog.getByRole('radio', { name: 'Failed' }).click();
    await dialog.getByRole('button', { name: 'Save' }).click();

    await expect(dialog).toHaveCount(0);
    expect(calls.puts).toHaveLength(1);
    expect(calls.puts[0].body).toEqual({ reps: 8, load: 1350, rir: 0 });
    await expect(bench(page).getByRole('button', { name: 'Edit set 2: 8 reps at 135.0 lb' })).toBeVisible();
    await expect(page.getByText('2 of 6 sets')).toBeVisible();
    await expect(page.getByRole('timer')).toHaveCount(0);
  });

  test('clearing the effort sends rir null, not a missing key', async ({ page }) => {
    const calls = await openTrain(page, seeded);
    await bench(page).getByRole('button', { name: 'Edit set 1: 10 reps at 135.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('radio', { name: '1-2 left' }).click();
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(dialog).toHaveCount(0);
    expect(calls.puts[0].body).toEqual({ reps: 10, load: 1350, rir: null });
  });

  test('Remove set is two-step, sends DELETE, and never starts the rest timer', async ({ page }) => {
    const calls = await openTrain(page, seeded);
    await bench(page).getByRole('button', { name: 'Edit set 2: 9 reps at 135.0 lb' }).click();
    const dialog = page.getByRole('dialog');

    await dialog.getByRole('button', { name: 'Remove set' }).click();
    await expect(dialog.getByRole('button', { name: 'Tap again to remove' })).toBeVisible();
    expect(calls.deletes).toEqual([]);

    await dialog.getByRole('button', { name: 'Tap again to remove' }).click();
    await expect(dialog).toHaveCount(0);
    expect(calls.deletes).toHaveLength(1);
    await expect(page.getByText('1 of 6 sets')).toBeVisible();
    await expect(bench(page).getByRole('button', { name: /^Edit set 2/ })).toHaveCount(0);
    await expect(page.getByRole('timer')).toHaveCount(0);
  });

  test('touching anything else disarms the Remove confirmation', async ({ page }) => {
    const calls = await openTrain(page, seeded);
    await bench(page).getByRole('button', { name: 'Edit set 2: 9 reps at 135.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('button', { name: 'Remove set' }).click();
    await dialog.getByRole('button', { name: 'Increase by 1' }).click();
    await expect(dialog.getByRole('button', { name: 'Remove set' })).toBeVisible();
    expect(calls.deletes).toEqual([]);
  });

  test('a rejected save keeps the sheet open with an error', async ({ page }) => {
    await openTrain(page, seeded);
    await page.route('**/sets/*', (route) =>
      route.request().method() === 'PUT' ? route.fulfill({ status: 500, body: 'no' }) : route.fallback(),
    );
    await bench(page).getByRole('button', { name: 'Edit set 2: 9 reps at 135.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await type(dialog, '8');
    await dialog.getByRole('button', { name: 'Save' }).click();
    await expect(dialog.getByText("Couldn't save that change")).toBeVisible();
  });

  test('an open session logs ordinarily: no Backfill banner', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);
    await expect(dialog.getByText('Backfill')).toHaveCount(0);
    await expect(dialog.getByRole('button', { name: 'Log set' })).toBeVisible();
  });

  test('logging a set still starts the rest timer', async ({ page }) => {
    await openTrain(page);
    const dialog = await openLogSheet(page, 1);
    await dialog.getByRole('button', { name: 'Log set' }).click();
    await expect(page.getByRole('timer')).toBeVisible();
  });
});

test.describe('the finished session', () => {
  const finished: TrainingScenario = {
    openSessionId: 501,
    startFinished: true,
    initialLogged: { [BENCH]: [{ reps: 10, load: 1350, rir: 3 }] },
  };

  test('shows its sets, with the Correction banner on a done chip and an Add set button on each empty one', async ({ page }) => {
    const calls = await openTrain(page, finished);
    await page.goto('/train/sessions/501');

    await expect(bench(page)).toBeVisible();
    await expect(bench(page).getByRole('list', { name: 'Sets for Bench Press' }).getByRole('button')).toHaveCount(3);
    await expect(bench(page).getByRole('button', { name: 'Add set 2' })).toBeVisible();
    await expect(bench(page).getByRole('button', { name: 'Add set 3' })).toBeVisible();
    await expect(bench(page).getByRole('button', { name: 'Edit set 1: 10 reps at 135.0 lb' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Log set' })).toHaveCount(0);

    await bench(page).getByRole('button', { name: 'Edit set 1: 10 reps at 135.0 lb' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toContainText(
      'This session is finished. Saving changes the record and re-works your next weights.',
    );
    await type(dialog, '9');
    await dialog.getByRole('button', { name: 'Save' }).click();

    await expect(dialog).toHaveCount(0);
    expect(calls.puts[0].body).toEqual({ reps: 9, load: 1350, rir: 3 });
    await expect(bench(page).getByRole('button', { name: 'Edit set 1: 9 reps at 135.0 lb' })).toBeVisible();
  });

  test('an empty chip adds a set as a Backfill, marked as added later, with no rest timer', async ({ page }) => {
    const calls = await openTrain(page, finished);
    await page.goto('/train/sessions/501');
    await expect(bench(page).getByText('added later')).toHaveCount(0);

    await bench(page).getByRole('button', { name: 'Add set 2' }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog.getByText('Add set 2', { exact: true })).toBeVisible();
    await expect(dialog.getByText('Backfill', { exact: true })).toBeVisible();
    await expect(dialog).toContainText("Adding a set you did but didn't log. This can only raise the day.");
    await expect(dialog.getByText('Correction', { exact: true })).toHaveCount(0);
    await expect(dialog.getByRole('button', { name: 'Remove set' })).toHaveCount(0);

    await type(dialog, '9');
    await dialog.getByRole('button', { name: 'Add set', exact: true }).click();

    await expect(dialog).toHaveCount(0);
    expect(calls.backfills).toEqual([{ prescribed_set_id: BENCH, reps: 9, load: 1350, rir: null }]);
    expect(calls.posts).toEqual([]);
    await expect(
      bench(page).getByRole('button', { name: 'Edit set 2: 9 reps at 135.0 lb, added later' }),
    ).toBeVisible();
    await expect(bench(page).getByRole('button', { name: 'Edit set 1: 10 reps at 135.0 lb' })).toBeVisible();
    await expect(page.getByText('A + marks a set added after finishing.')).toBeVisible();
    await expect(page.getByRole('timer')).toHaveCount(0);
  });

  test('"Missed a set? Add it" leads from the Finish screen to the Add set chips', async ({ page }) => {
    await openTrain(page, {
      openSessionId: 501,
      initialLogged: { [BENCH]: [{ reps: 10, load: 1350 }] },
    });
    await page.getByRole('button', { name: 'Finish' }).click();
    await page.getByRole('button', { name: 'Finish with 5 sets not logged? Tap again' }).click();
    await page.getByRole('link', { name: 'Missed a set? Add it' }).click();
    await expect(page).toHaveURL(/\/train\/sessions\/501/);
    await expect(bench(page).getByRole('button', { name: 'Add set 2' })).toBeVisible();
  });

  test('a set can be removed from a finished session', async ({ page }) => {
    const calls = await openTrain(page, finished);
    await page.goto('/train/sessions/501');
    await bench(page).getByRole('button', { name: /^Edit set 1/ }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('button', { name: 'Remove set' }).click();
    await dialog.getByRole('button', { name: 'Tap again to remove' }).click();
    await expect(dialog).toHaveCount(0);
    expect(calls.deletes).toHaveLength(1);
  });

  test('Finish leads to "Review or correct this session"', async ({ page }) => {
    await openTrain(page, {
      openSessionId: 501,
      initialLogged: { [BENCH]: [{ reps: 10, load: 1350 }] },
    });
    await page.getByRole('button', { name: 'Finish' }).click();
    await page.getByRole('button', { name: 'Finish with 5 sets not logged? Tap again' }).click();
    await page.getByRole('link', { name: 'Review or correct this session' }).click();
    await expect(page).toHaveURL(/\/train\/sessions\/501/);
    await expect(bench(page).getByRole('button', { name: /^Edit set 1/ })).toBeVisible();
  });

  test('/train previews "Last session" and links to it', async ({ page }) => {
    await openTrain(page, { ...finished });
    await page.goto('/train?program_id=1');
    await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();
    await page.getByRole('link', { name: 'Last session · Mon, Nov 9' }).click();
    await expect(page).toHaveURL(/\/train\/sessions\/501/);
  });

  test('an open session is not offered as "Last session"', async ({ page }) => {
    await openTrain(page);
    await expect(page.getByRole('link', { name: /^Last session/ })).toHaveCount(0);
  });
});

test.describe('the calibrating label', () => {
  const slots = [...DEFAULT_SLOTS, UNKNOWN_LOAD_SLOT];

  async function openWith(page: Page, calibrating_until: string | null) {
    await mockTraining(page, { openSessionId: 501, slots });
    await mockExerciseEquipment(page, { 104: { name: 'Leg Press', equipment: 'machine' } });
    await mockProgression(page, slots, {
      [psIdForSlot(13)]: { status: 'calibrating', reason: 'calibrating', calibrating_until },
    });
    await page.goto('/train?program_id=1');
  }

  test('a calibration window names its end date', async ({ page }) => {
    await openWith(page, '2026-11-23');
    await expect(page.getByText('3 × 8-10 · calibrating until Nov 23')).toBeVisible();
  });

  test('a calibrating row with no date reads "settling your weight"', async ({ page }) => {
    await openWith(page, null);
    await expect(page.getByText('3 × 8-10 · settling your weight')).toBeVisible();
  });

  test('a row that is not calibrating says nothing about it', async ({ page }) => {
    await openTrain(page);
    await expect(page.getByText(/calibrating|settling/)).toHaveCount(0);
  });
});

test.describe('accessibility, each theme on its own ground (LVTM-0036)', () => {
  for (const theme of ['light', 'dark'] as const) {
    test(`axe: no violations in the new-set and correction sheets (${theme})`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await mockTraining(page, {
        openSessionId: 501,
        startFinished: true,
        initialLogged: { [BENCH]: [{ reps: 10, load: 1350, rir: 1 }] },
      });
      await page.goto('/train/sessions/501');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByRole('button', { name: /^Edit set 1/ })).toBeVisible();

      const clean = async () => {
        const results = await new AxeBuilder({ page }).analyze();
        expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
      };
      await clean();
      await page.getByRole('button', { name: /^Edit set 1/ }).click();
      const dialog = page.getByRole('dialog');
      await field(dialog, 'Weight').click();
      await clean();
    });

    test(`axe: no violations on Add set chips, an added-later mark and the Backfill sheet (${theme})`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await mockTraining(page, {
        openSessionId: 501,
        startFinished: true,
        initialLogged: {
          [BENCH]: [
            { reps: 10, load: 1350, rir: 1 },
            { reps: 9, load: 1350, rir: 3, loggedAt: '2026-11-09T19:30:00.000Z' },
          ],
        },
      });
      await page.goto('/train/sessions/501');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByRole('button', { name: 'Edit set 2: 9 reps at 135.0 lb, added later' })).toBeVisible();

      const clean = async () => {
        const results = await new AxeBuilder({ page }).analyze();
        expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
      };
      await clean();
      await bench(page).getByRole('button', { name: 'Add set 3' }).click();
      await expect(page.getByRole('dialog').getByText('Backfill', { exact: true })).toBeVisible();
      await clean();
    });

    test(`axe: no violations in the new-set sheet on an open session (${theme})`, async ({ page }) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await mockTraining(page, { openSessionId: 501 });
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();
      const dialog = await openLogSheet(page, 1);
      await dialog.getByRole('radio', { name: 'Failed' }).click();
      const results = await new AxeBuilder({ page }).analyze();
      expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
    });
  }
});
