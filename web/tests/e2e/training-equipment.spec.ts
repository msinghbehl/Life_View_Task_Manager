import { test, expect } from '@playwright/test';
import { mockTraining } from './trainingFixtures';
import { mockEquipment, mockExerciseEquipment, DEFAULT_EQUIPMENT } from './trainingRampInFixtures';

/**
 * Ticket 112b's `⊘ not available here` control: one tap marks that
 * equipment class unavailable and says so, with a stated way back; a
 * genuinely no-op write is refused rather than silently re-reported as
 * success.
 */

test.describe('⊘ not available here', () => {
  test('marks the class unavailable and says it can be turned back on', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501 });
    await mockExerciseEquipment(page, { 101: { name: 'Bench Press', equipment: 'dumbbell' } });
    await mockEquipment(page);

    await page.goto('/train?program_id=1');
    const block = page.locator('.training-exercise', { has: page.getByText('Bench Press') });
    const toggle = block.getByRole('button', { name: 'Mark dumbbell not available here' });
    await expect(toggle).toBeVisible();

    await toggle.click();

    await expect(
      block.getByText('dumbbell marked unavailable here — tap ⊘ again to bring it back.'),
    ).toBeVisible();
    await expect(
      block.getByRole('button', { name: 'dumbbell is marked unavailable -- tap to make it available again' }),
    ).toHaveAttribute('aria-pressed', 'true');
  });

  test('tapping again turns it back on', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501 });
    await mockExerciseEquipment(page, { 101: { name: 'Bench Press', equipment: 'dumbbell' } });
    await mockEquipment(page);

    await page.goto('/train?program_id=1');
    const block = page.locator('.training-exercise', { has: page.getByText('Bench Press') });
    await block.getByRole('button', { name: 'Mark dumbbell not available here' }).click();
    await expect(block.getByText(/marked unavailable here/)).toBeVisible();

    await block
      .getByRole('button', { name: 'dumbbell is marked unavailable -- tap to make it available again' })
      .click();
    await expect(block.getByText('dumbbell marked available again.')).toBeVisible();
  });

  test('a failed toggle rolls back visibly rather than silently doing nothing', async ({
    page,
  }) => {
    await mockTraining(page, { openSessionId: 501 });
    await mockExerciseEquipment(page, { 101: { name: 'Bench Press', equipment: 'dumbbell' } });
    await mockEquipment(page, { patchStatus: 500 });

    await page.goto('/train?program_id=1');
    const block = page.locator('.training-exercise', { has: page.getByText('Bench Press') });
    await block.getByRole('button', { name: 'Mark dumbbell not available here' }).click();

    await expect(block.getByText("Couldn't update equipment — try again.")).toBeVisible();
    // Rolled back -- still reads as available, not stuck mid-toggle.
    await expect(block.getByRole('button', { name: 'Mark dumbbell not available here' })).toBeVisible();
  });

  test('a body-only exercise has nothing to turn off', async ({ page }) => {
    await mockTraining(page, { openSessionId: 501 });
    await mockExerciseEquipment(page, { 101: { name: 'Push-Up', equipment: null } });
    await mockEquipment(page);

    await page.goto('/train?program_id=1');
    const block = page.locator('.training-exercise', { has: page.getByText('Push-Up') });
    await expect(block.getByLabel('Push-Up needs no equipment to mark unavailable')).toBeDisabled();
  });

  test('MUTATION CHECK: a no-op PATCH (same value twice) is refused, not silently ok', async ({
    page,
  }) => {
    // Exercises the mock's own fidelity to `core.equipment.set_available`
    // -- `tests/test_api_equipment.py::test_a_noop_write_is_refused_not_
    // silently_ok` is the authoritative proof against the real route;
    // this confirms the UI-facing contract this spec suite relies on
    // matches it. A mutant that dropped the `row.available === body
    // .available` guard (always writing "ok") would make this fail.
    // Driven as a real `fetch` from inside the page (not `page.request`,
    // which bypasses `page.route` entirely) so it exercises the exact
    // same mocked route the UI itself calls.
    await mockTraining(page);
    await mockEquipment(page);
    await page.goto('/train?program_id=1');

    const currentlyAvailable = DEFAULT_EQUIPMENT.find((r) => r.equipment === 'barbell')!.available;
    const result = await page.evaluate(async (available) => {
      const res = await fetch('/equipment/barbell', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ available }),
      });
      return { status: res.status, body: await res.json() };
    }, currentlyAvailable);

    expect(result.status).toBe(400);
    expect(result.body.detail).toContain('already marked');
  });
});
