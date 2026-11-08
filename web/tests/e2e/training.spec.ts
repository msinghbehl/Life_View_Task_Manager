import { test, expect, type Page } from '@playwright/test';
import { mockTraining, psIdForSlot } from './trainingFixtures';

/**
 * `/train` (ticket 107d) -- the preview-never-writes guarantee, opening
 * a Session, logging a set with its optimistic update, RIR's
 * integer-not-boolean wire shape, and Finish.
 */

test('preview state renders the next Card and never opens a Session', async ({ page }) => {
  let postSessionsCount = 0;
  page.on('request', (req) => {
    if (req.method() === 'POST' && new URL(req.url()).pathname === '/sessions') {
      postSessionsCount += 1;
    }
  });

  await mockTraining(page);
  await page.goto('/train?program_id=1');

  await expect(page.getByText('Push day')).toBeVisible();
  await expect(page.getByText('Bench Press')).toBeVisible();
  await expect(page.getByText('Back Squat')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();

  // Give any accidental eager fetch a moment to fire before asserting
  // the negative.
  await page.waitForTimeout(200);
  expect(postSessionsCount).toBe(0);
});

test('starting a session opens it and shows the frozen prescription', async ({ page }) => {
  await mockTraining(page);
  await page.goto('/train?program_id=1');

  await page.getByRole('button', { name: 'Start session' }).click();

  await expect(page.locator('.training-exercise')).toHaveCount(2);
  await expect(page.getByText('0 of 6 sets')).toBeVisible();
  await expect(page.getByText('3 × 8-10 @ 135.0 lb')).toBeVisible();
});

test('logging a set moves the running count optimistically and after refetch', async ({ page }) => {
  // Delayed so the assertion right after the tap can only pass if the
  // UI updated optimistically, before the network resolves.
  await mockTraining(page, { openSessionId: 501, logSetDelayMs: 300 });
  await page.goto('/train?program_id=1');

  await expect(page.getByText('0 of 6 sets')).toBeVisible();

  await page.locator('.training-chip', { hasText: '1' }).first().click();
  const sheet = page.getByRole('dialog');
  await expect(sheet).toBeVisible();
  await expect(page.locator('.training-numpad__reps-value')).toHaveText('10'); // seeded with rep_hi
  await page.getByRole('button', { name: 'Log set' }).click();

  // Optimistic: moves before the (deliberately slow) network settles.
  await expect(page.getByText('1 of 6 sets')).toBeVisible();
  await expect(sheet).toHaveCount(0);
  // And stays correct once the invalidated refetch of GET
  // /sessions/today lands, because the mock's own state now has it too
  // (trainingFixtures.ts keeps real logged-set state, not one static
  // snapshot -- a test that cannot fail is not coverage, and a mock that
  // always echoes the pre-log snapshot would make this assertion pass
  // for the wrong reason even if the optimistic update never rolled
  // back).
  await page.locator('.training-chip--done').first().waitFor();
  await expect(page.getByText('1 of 6 sets')).toBeVisible();
});

test('a failed set log rolls back the optimistic count and shows an error', async ({ page }) => {
  await mockTraining(page, { openSessionId: 501, logSetStatus: 500 });
  await page.goto('/train?program_id=1');

  await expect(page.getByText('0 of 6 sets')).toBeVisible();
  await page.locator('.training-chip', { hasText: '1' }).first().click();
  await page.getByRole('button', { name: 'Log set' }).click();

  // The rollback brings the footer back to 0, and the sheet stays open
  // with a visible error rather than silently doing nothing.
  await expect(page.getByText("Couldn't save that set")).toBeVisible();
  await expect(page.getByText('0 of 6 sets')).toBeVisible();
});

test('RIR sends a plain integer, never a boolean', async ({ page }) => {
  await mockTraining(page, { openSessionId: 501 });

  let capturedBody: { rir: unknown } | undefined;
  await page.route('**/sessions/*/rir', (route) => {
    capturedBody = route.request().postDataJSON();
    return route.fulfill({ json: { ok: true } });
  });

  await page.goto('/train?program_id=1');
  await page.getByRole('button', { name: 'Failed' }).first().click();

  await expect.poll(() => capturedBody).toMatchObject({ rir: 0 });
  expect(typeof capturedBody!.rir).toBe('number');
});

test('finishing a session shows the summary and returns to Today', async ({ page }) => {
  await mockTraining(page, {
    openSessionId: 501,
    initialLogged: { [psIdForSlot(11)]: [{ reps: 10, load: 1350 }] },
  });
  await page.goto('/train?program_id=1');

  await page.getByRole('button', { name: 'Finish' }).click();
  await expect(page.getByText('Session logged')).toBeVisible();
  await expect(page.getByText('1 of 6 sets recorded.')).toBeVisible();

  await page.getByRole('button', { name: 'Back to Today' }).click();
  await expect(page).toHaveURL('/');
});

test('the set-log Sheet traps focus and Escape returns it to the chip', async ({ page, browserName }) => {
  test.skip(browserName === 'webkit', 'WebKit-only focus-restore timing gap, see accessibility.spec.ts');
  await mockTraining(page, { openSessionId: 501 });
  await page.goto('/train?program_id=1');

  const chip = page.locator('.training-chip', { hasText: '1' }).first();
  await chip.click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog.locator('button, input').first()).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(chip).toBeFocused();
});

/**
 * Ticket 130 -- the rest timer. `page.clock.setFixedTime` freezes
 * `Date.now()` at a chosen instant while timers keep running in real
 * time, so TanStack Query's callbacks still fire and every figure is
 * exact. A test moves the rest forward by calling `setFixedTime` again;
 * the hook's 1 s interval picks the new instant up within a second, which
 * `toHaveText` polls for.
 */
const REST_START = new Date('2026-11-07T18:00:00');

/** The instant `elapsedMs` after the rest starts. */
const at = (elapsedMs: number) => new Date(REST_START.getTime() + elapsedMs);

async function openTrainPage(page: Page, scenario: Parameters<typeof mockTraining>[1]) {
  await page.clock.setFixedTime(REST_START);
  await mockTraining(page, scenario);
  await page.goto('/train?program_id=1');
  await expect(page.getByText('0 of 6 sets')).toBeVisible();
}

async function logFirstSet(page: Page) {
  await page.locator('.training-chip', { hasText: '1' }).first().click();
  await page.getByRole('button', { name: 'Log set' }).click();
}

test('no rest timer shows before any set is logged', async ({ page }) => {
  await openTrainPage(page, { openSessionId: 501 });

  await expect(page.getByText('0 of 6 sets')).toBeVisible();
  await expect(page.getByRole('timer')).toHaveCount(0);
});

test('a logged set starts a 1:30 rest that counts down from elapsed time', async ({ page }) => {
  await openTrainPage(page, { openSessionId: 501 });

  await logFirstSet(page);
  await expect(page.getByRole('timer')).toHaveText('Rest 1:30');
  await page.clock.setFixedTime(at(30_000));
  await expect(page.getByRole('timer')).toHaveText('Rest 1:00');
});

test('a rest that runs out reads Rest done and is announced once', async ({ page }) => {
  await openTrainPage(page, { openSessionId: 501 });

  await logFirstSet(page);
  await expect(page.getByRole('timer')).toHaveText('Rest 1:30');
  await page.clock.setFixedTime(at(90_000));
  await expect(page.getByRole('timer')).toHaveText('Rest done');
  await expect(page.getByRole('status').filter({ hasText: 'Rest done' })).toHaveCount(1);
});

test('+30 s adds 30 seconds to a running rest', async ({ page }) => {
  await openTrainPage(page, { openSessionId: 501 });

  await logFirstSet(page);
  await expect(page.getByRole('timer')).toHaveText('Rest 1:30');
  await page.clock.setFixedTime(at(30_000));
  await expect(page.getByRole('timer')).toHaveText('Rest 1:00');
  await page.getByRole('button', { name: '+30 s' }).click();
  // 120 s rest, 30 s elapsed: 90 s left.
  await expect(page.getByRole('timer')).toHaveText('Rest 1:30');
});

test('tapping the rest figure skips it', async ({ page }) => {
  await openTrainPage(page, { openSessionId: 501 });

  await logFirstSet(page);
  await expect(page.getByRole('timer')).toHaveText('Rest 1:30');
  await page.getByRole('timer').click();
  await expect(page.getByRole('timer')).toHaveCount(0);
});

test('a failed set log starts no rest timer', async ({ page }) => {
  await openTrainPage(page, { openSessionId: 501, logSetStatus: 500 });

  await logFirstSet(page);
  // Wait for the failure to land before asserting the absence of a timer.
  await expect(page.getByText("Couldn't save that set")).toBeVisible();
  await expect(page.getByRole('timer')).toHaveCount(0);
});

test('a running rest survives a reload with the correct remaining time', async ({ page }) => {
  await openTrainPage(page, { openSessionId: 501 });

  await logFirstSet(page);
  await expect(page.getByRole('timer')).toHaveText('Rest 1:30');
  await page.clock.setFixedTime(at(30_000));
  await expect(page.getByRole('timer')).toHaveText('Rest 1:00');

  // Date.now() stays frozen at +30 s across the reload, so the figure is exact.
  await page.reload();
  await expect(page.getByText('1 of 6 sets')).toBeVisible();
  await expect(page.getByRole('timer')).toHaveText('Rest 1:00');
});
