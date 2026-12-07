import { test, expect } from '@playwright/test';
import { mockTraining, psIdForSlot, DEFAULT_SLOTS } from './trainingFixtures';
import {
  mockProgramDetail,
  mockProgression,
  mockExerciseEquipment,
  UNKNOWN_LOAD_SLOT,
} from './trainingRampInFixtures';

/**
 * Ticket 112b's ramp-in: `load = 0` renders as unknown (never "0 lb"),
 * the pad opens with its load readout blank and the RIR cue, a logged
 * set gives the exercise a real load for the rest of the session, and
 * `needs_increment` prompts for -- and writes -- a Slot's own
 * `increment` rather than guessing one.
 */

const SLOTS_WITH_UNKNOWN = [...DEFAULT_SLOTS, UNKNOWN_LOAD_SLOT];

test.describe('unknown load (load = 0)', () => {
  test('renders as unknown, never as "0 lb", and the pad opens blank with the cue', async ({
    page,
  }) => {
    await mockTraining(page, { openSessionId: 501, slots: SLOTS_WITH_UNKNOWN });
    await mockExerciseEquipment(page, { 104: { name: 'Leg Press', equipment: 'machine' } });
    await mockProgramDetail(page, SLOTS_WITH_UNKNOWN);
    await mockProgression(page, SLOTS_WITH_UNKNOWN);

    await page.goto('/train?program_id=1');

    const block = page.locator('.training-exercise', { has: page.getByText('Leg Press') });
    await expect(block.getByText('3 × 8-10 — pick your weight')).toBeVisible();
    // Never the lie: no "0.0 lb" anywhere in this exercise's own block.
    await expect(block.getByText('0.0 lb')).toHaveCount(0);

    await block.locator('.training-chip', { hasText: '1' }).first().click();
    const sheet = page.getByRole('dialog');
    await expect(sheet).toBeVisible();
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Weight', exact: true })).toHaveText('—');
    await expect(page.getByText('Pick a weight you finish with 2–3 reps left.')).toBeVisible();
  });

  test('a logged set gives the exercise a real load for the rest of the session', async ({
    page,
  }) => {
    await mockTraining(page, { openSessionId: 501, slots: SLOTS_WITH_UNKNOWN });
    await mockExerciseEquipment(page, { 104: { name: 'Leg Press', equipment: 'machine' } });
    await mockProgramDetail(page, SLOTS_WITH_UNKNOWN);
    await mockProgression(page, SLOTS_WITH_UNKNOWN);

    await page.goto('/train?program_id=1');
    const block = page.locator('.training-exercise', { has: page.getByText('Leg Press') });

    await block.locator('.training-chip', { hasText: '1' }).first().click();
    // Pick a weight: three taps of +2.5 from the blank "—" readout.
    await page.getByRole('button', { name: 'Increase by 2.5' }).click();
    await page.getByRole('button', { name: 'Increase by 2.5' }).click();
    await page.getByRole('button', { name: 'Increase by 2.5' }).click();
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Weight', exact: true })).toHaveText('7.5 lb');
    await page.getByRole('button', { name: 'Log set' }).click();

    // No longer unknown -- the target line now shows the discovered load.
    await expect(block.getByText('3 × 8-10 @ 7.5 lb')).toBeVisible();
    await expect(block.locator('[data-load="unknown"]')).toHaveCount(0);

    // The second set's pad seeds from the discovered load, not blank again.
    await block.locator('.training-chip', { hasText: '2' }).first().click();
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Weight', exact: true })).toHaveText('7.5 lb');
  });

  test('MUTATION CHECK: the unknown/known boundary is load === 0 AND nothing logged', async ({
    page,
  }) => {
    // A mutant that always reported `loadUnknown = false` (e.g. dropping
    // the `set.load === 0` half of the condition) would make this first
    // assertion fail -- proving the test can actually catch the bug it
    // targets, per CLAUDE.md's "a test that cannot fail is not coverage".
    await mockTraining(page, { openSessionId: 501, slots: SLOTS_WITH_UNKNOWN });
    await mockExerciseEquipment(page, { 104: { name: 'Leg Press', equipment: 'machine' } });
    await mockProgramDetail(page, SLOTS_WITH_UNKNOWN);
    await mockProgression(page, SLOTS_WITH_UNKNOWN);

    await page.goto('/train?program_id=1');
    const unknownBlock = page.locator('.training-exercise', { has: page.getByText('Leg Press') });
    await expect(unknownBlock.locator('[data-load="unknown"]')).toHaveCount(1);

    const knownBlock = page.locator('.training-exercise', { has: page.getByText('Bench Press') });
    await expect(knownBlock.locator('[data-load="unknown"]')).toHaveCount(0);
  });
});

test.describe('needs_increment', () => {
  test('prompts for the smallest jump and writes slot.increment', async ({ page }) => {
    const pushPsId = psIdForSlot(11); // Bench Press, slot 11
    await mockTraining(page, { openSessionId: 501 });
    await mockProgramDetail(page);
    await mockProgression(page, DEFAULT_SLOTS, {
      [pushPsId]: { status: 'needs_increment', reason: 'unknown_increment' },
    });

    let capturedPatch: { url: string; body: unknown } | undefined;
    await page.route('**/slots/*', (route) => {
      if (route.request().method() !== 'PATCH') return route.continue();
      capturedPatch = { url: route.request().url(), body: route.request().postDataJSON() };
      return route.fulfill({ json: { ok: true } });
    });

    await page.goto('/train?program_id=1');

    const block = page.locator('.training-exercise', { has: page.getByText('Bench Press') });
    await expect(
      block.getByText("Bench Press earned a jump, but its smallest increment isn't set."),
    ).toBeVisible();

    const input = block.getByLabel('Smallest increment for Bench Press, in pounds');
    await expect(block.getByRole('button', { name: 'Save' })).toBeDisabled();
    await input.fill('5');
    await expect(block.getByRole('button', { name: 'Save' })).toBeEnabled();
    await block.getByRole('button', { name: 'Save' }).click();

    await expect.poll(() => capturedPatch).toBeTruthy();
    expect(capturedPatch!.url).toContain('/slots/11');
    // 5 lb -> scaled int 50 (LVTM-0007), never a raw "5".
    expect(capturedPatch!.body).toEqual({ increment: 50 });
  });

  test('MUTATION CHECK: never invents a default -- Save stays disabled until a value is typed', async ({
    page,
  }) => {
    // A mutant that pre-filled the input (or enabled Save with an empty/
    // zero value) would make this assertion fail.
    const pushPsId = psIdForSlot(11);
    await mockTraining(page, { openSessionId: 501 });
    await mockProgramDetail(page);
    await mockProgression(page, DEFAULT_SLOTS, {
      [pushPsId]: { status: 'needs_increment', reason: 'unknown_increment' },
    });

    await page.goto('/train?program_id=1');
    const block = page.locator('.training-exercise', { has: page.getByText('Bench Press') });
    const input = block.getByLabel('Smallest increment for Bench Press, in pounds');

    await expect(input).toHaveValue('');
    await expect(block.getByRole('button', { name: 'Save' })).toBeDisabled();

    await input.fill('0');
    await expect(block.getByRole('button', { name: 'Save' })).toBeDisabled();
    await expect(block.getByText('Enter a positive number, like 5 or 2.5.')).toBeVisible();
  });
});
