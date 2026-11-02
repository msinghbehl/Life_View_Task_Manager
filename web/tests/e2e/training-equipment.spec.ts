import { test, expect } from '@playwright/test';
import { mockTraining } from './trainingFixtures';
import { mockEquipment, mockExerciseEquipment } from './trainingRampInFixtures';
import { mockAvailability } from './availabilityFixtures';

/**
 * Ticket 123 repointed `/train`'s `⊘` from the whole equipment CLASS
 * (ticket 112b) to the single EXERCISE. This file replaces 112b's
 * class-toggle specs deliberately: the old `body only has nothing to turn
 * off` test no longer holds (every exercise can be flagged), and the old
 * no-op-PATCH mock check now lives in `availabilityFixtures.ts`'s mock plus
 * `tests/test_123_exercise_availability.py`'s authoritative real-route one.
 * `core.training.equipment` and `GET/PATCH /equipment` are untouched.
 */

async function setup(page: import('@playwright/test').Page, scenario = {}) {
  await mockTraining(page, { openSessionId: 501 });
  await mockExerciseEquipment(page, { 101: { name: 'Lying Leg Curl', equipment: 'machine' } });
  await mockEquipment(page);
  const handle = await mockAvailability(page, {
    names: { 101: { name: 'Lying Leg Curl', equipment: 'machine' } },
    ...scenario,
  });
  await page.goto('/train?program_id=1');
  return handle;
}

const block = (page: import('@playwright/test').Page) =>
  page.locator('.training-exercise', { has: page.getByText('Lying Leg Curl') });

test.describe('⊘ not available at my gym (per exercise)', () => {
  test('flags the exercise by name and says how to undo it', async ({ page }) => {
    const handle = await setup(page);
    const b = block(page);
    await b.getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }).click();

    await expect(
      b.getByText('Lying Leg Curl marked unavailable here — tap ⊘ again to bring it back.'),
    ).toBeVisible();
    await expect(
      b.getByRole('button', { name: /Lying Leg Curl is marked unavailable/ }),
    ).toHaveAttribute('aria-pressed', 'true');
    expect(handle.rows().map((r) => r.exercise_id)).toEqual([101]);
  });

  test('round trip: persisted, a reload still shows it, tapping again clears it', async ({ page }) => {
    const handle = await setup(page);
    await block(page).getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }).click();
    await expect.poll(() => handle.rows().length).toBe(1);

    await page.reload();
    const pressed = block(page).getByRole('button', { name: /Lying Leg Curl is marked unavailable/ });
    await expect(pressed).toHaveAttribute('aria-pressed', 'true');

    await pressed.click();
    await expect(block(page).getByText('Lying Leg Curl marked available again.')).toBeVisible();
    await expect.poll(() => handle.rows().length).toBe(0);
    await page.reload();
    await expect(
      block(page).getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }),
    ).toHaveAttribute('aria-pressed', 'false');
  });

  test('a flagged exercise still renders its frozen Slot in the already-open Session', async ({ page }) => {
    await setup(page);
    await block(page).getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }).click();
    await page.reload();

    const b = block(page);
    await expect(b).toBeVisible();
    await expect(b.getByRole('list', { name: 'Sets for Lying Leg Curl' })).toBeVisible();
    await expect(b.locator('.training-chip').first()).toBeVisible();
  });

  test('flagging an exercise does not touch its equipment class', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501 });
    await mockExerciseEquipment(page, { 101: { name: 'Lying Leg Curl', equipment: 'machine' } });
    let equipmentPatched = false;
    await mockEquipment(page);
    await page.route('**/equipment/*', (route) => {
      if (route.request().method() === 'PATCH') equipmentPatched = true;
      return route.fallback();
    });
    await mockAvailability(page);
    await page.goto('/train?program_id=1');
    await block(page).getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }).click();
    await expect(block(page).getByText(/marked unavailable here/)).toBeVisible();
    expect(equipmentPatched).toBe(false);
  });

  test('a failed write rolls back visibly rather than silently doing nothing', async ({ page }) => {
    await setup(page, { patchStatus: 500 });
    const b = block(page);
    await b.getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }).click();
    await expect(b.getByText("Couldn't update Lying Leg Curl — try again.")).toBeVisible();
    await expect(
      b.getByRole('button', { name: 'Mark Lying Leg Curl not available at my gym' }),
    ).toHaveAttribute('aria-pressed', 'false');
  });

  test('a bodyweight exercise can be flagged too', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501 });
    await mockExerciseEquipment(page, { 101: { name: 'Push-Up', equipment: null } });
    await mockEquipment(page);
    await mockAvailability(page);
    await page.goto('/train?program_id=1');
    const b = page.locator('.training-exercise', { has: page.getByText('Push-Up') });
    await expect(b.getByRole('button', { name: 'Mark Push-Up not available at my gym' })).toBeEnabled();
  });
});
