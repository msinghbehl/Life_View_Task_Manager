import { test, expect, type Page } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockTraining, DEFAULT_SLOTS } from './trainingFixtures';
import {
  mockProgramDetail,
  mockProgression,
  mockExerciseEquipment,
  BODYWEIGHT_SLOT,
  UNKNOWN_LOAD_SLOT,
} from './trainingRampInFixtures';

/**
 * Ticket 144: bodyweight is a load, not an unknown. The server says which
 * (`bodyweight` on each prescribed set and preview slot); the screen only
 * words it. A `machine` at 0 with no history stays unknown.
 */

const SLOTS = [BODYWEIGHT_SLOT, UNKNOWN_LOAD_SLOT];

async function openTrain(page: Page, scenario: Parameters<typeof mockTraining>[1] = {}) {
  const slots = scenario.slots ?? SLOTS;
  const mocked = await mockTraining(page, { openSessionId: 501, ...scenario, slots });
  await mockExerciseEquipment(page, {
    104: { name: 'Leg Press', equipment: 'machine' },
    105: { name: 'Hanging Leg Raise', equipment: 'body only' },
  });
  await mockProgramDetail(page, slots);
  await mockProgression(page, slots);
  await page.goto('/train?program_id=1');
  return mocked;
}

const block = (page: Page, name: string) =>
  page.locator('.training-exercise', { has: page.getByText(name) });
const weightButton = (page: Page) =>
  page.getByRole('dialog').getByRole('button', { name: 'Weight', exact: true });

test.describe('the target line', () => {
  test('a body-only exercise reads bodyweight, never "pick your weight"', async ({ page }) => {
    await openTrain(page);

    const hanging = block(page, 'Hanging Leg Raise');
    await expect(hanging.getByText('3 × 10-15 · bodyweight')).toBeVisible();
    await expect(hanging.getByText('pick your weight')).toHaveCount(0);
    await expect(hanging.locator('[data-load="unknown"]')).toHaveCount(0);
  });

  test('a machine at 0 with no history is still unknown', async ({ page }) => {
    await openTrain(page);

    const press = block(page, 'Leg Press');
    await expect(press.getByText('3 × 8-10 — pick your weight')).toBeVisible();
    await expect(press.locator('[data-load="unknown"]')).toHaveCount(1);
  });

  test('logging a set at 0 turns an unknown exercise into bodyweight', async ({ page }) => {
    await openTrain(page);
    const press = block(page, 'Leg Press');

    await press.locator('.training-chip', { hasText: '1' }).first().click();
    await weightButton(page).click();
    await page.getByRole('dialog').getByRole('button', { name: '0', exact: true }).click();
    await page.getByRole('button', { name: 'Log set' }).click();

    await expect(press.getByText('3 × 8-10 · bodyweight')).toBeVisible();
    await expect(press.getByText('0.0 lb')).toHaveCount(0);
  });

  test('a past all-zero session previews as bodyweight, an unknown one as TBD', async ({ page }) => {
    const slots = [{ ...UNKNOWN_LOAD_SLOT, bodyweight: true }, { ...BODYWEIGHT_SLOT, id: 15, load: 0, bodyweight: false }];
    await mockTraining(page, { slots });
    await mockExerciseEquipment(page, {
      104: { name: 'Leg Press', equipment: 'machine' },
      105: { name: 'Hanging Leg Raise', equipment: 'body only' },
    });
    await page.goto('/train?program_id=1');

    await expect(page.getByText('3 × 8-10 · bodyweight')).toBeVisible();
    await expect(page.getByText('3 × 10-15 — weight TBD')).toBeVisible();
  });
});

test.describe('the set sheet', () => {
  test('a bodyweight exercise reads Bodyweight at 0 and BW + 10 lb once weighted', async ({ page }) => {
    const { calls } = await openTrain(page);

    await block(page, 'Hanging Leg Raise').locator('.training-chip', { hasText: '1' }).first().click();
    await expect(weightButton(page)).toHaveText('Bodyweight');
    await expect(page.getByText('Pick a weight you finish with')).toHaveCount(0);

    await weightButton(page).click();
    await page.getByRole('dialog').getByRole('button', { name: '1', exact: true }).click();
    await page.getByRole('dialog').getByRole('button', { name: '0', exact: true }).click();
    await expect(weightButton(page)).toHaveText('BW + 10 lb');

    await page.getByRole('button', { name: 'Log set' }).click();
    await expect.poll(() => calls.posts.length).toBe(1);
    expect(calls.posts[0]).toMatchObject({ prescribed_set_id: 1014, load: 100 });
  });

  test('an unknown weight keeps its cue and now says how to say bodyweight', async ({ page }) => {
    await openTrain(page);

    await block(page, 'Leg Press').locator('.training-chip', { hasText: '1' }).first().click();
    await expect(weightButton(page)).toHaveText('—');
    await expect(page.getByText('Pick a weight you finish with 2–3 reps left.')).toBeVisible();
    await expect(page.getByText('Enter 0 for bodyweight.')).toBeVisible();

    await weightButton(page).click();
    await page.getByRole('dialog').getByRole('button', { name: '0', exact: true }).click();
    await expect(weightButton(page)).toHaveText('Bodyweight');
    await expect(page.getByText('Enter 0 for bodyweight.')).toHaveCount(0);
  });

  test('a loaded exercise still reads its weight', async ({ page }) => {
    await openTrain(page, { slots: DEFAULT_SLOTS });

    await block(page, 'Bench Press').locator('.training-chip', { hasText: '1' }).first().click();
    await expect(weightButton(page)).toHaveText('135.0 lb');
  });
});

/** Ticket 144 D5: nothing in the sheet sits under the Cancel / Log set bar on a
 * short phone, sheet unscrolled, all four effort buttons (151) included. Boxes
 * are compared in the page's own pixels.
 * `iPhone SE` is Playwright's own device of that name (320 × 568), the shortest
 * screen the app is used on; the 2nd-generation SE is 375 × 667. */
const PHONES = [
  { name: 'iPhone SE', width: 320, height: 568 },
  { name: 'iPhone SE 2', width: 375, height: 667 },
  { name: 'iPhone 13', width: 390, height: 844 },
];

for (const theme of ['light', 'dark'] as const) {
  for (const phone of PHONES) {
    test(`every effort button clears the action bar, ${phone.name}, ${theme}`, async ({ page }) => {
      await page.setViewportSize({ width: phone.width, height: phone.height });
      await openTrain(page);
      await setTheme(page, theme);
      await page.reload();

      await block(page, 'Leg Press').locator('.training-chip', { hasText: '1' }).first().click();
      const dialog = page.getByRole('dialog');
      await expect(dialog).toBeVisible();
      await page.waitForTimeout(500);

      const geometry = await dialog.evaluate((el) => {
        const scroller = el.querySelector<HTMLElement>('.training-numpad');
        const bar = el.querySelector('.training-numpad__footer')!.getBoundingClientRect();
        const bottomOf = (selector: string) =>
          [...el.querySelectorAll(selector)].map((b) => b.getBoundingClientRect().bottom);
        const efforts = bottomOf('.training-numpad__effort-option').map((bottom) => ({ bottom }));
        const controls = bottomOf('.training-numpad button:not(.training-numpad__footer *)');
        const footerBottom = bar.bottom;
        const keys = [...el.querySelectorAll('.training-numpad__key')].map(
          (k) => k.getBoundingClientRect().height,
        );
        return { scrollTop: scroller?.scrollTop ?? 0, barTop: bar.top, footerBottom, efforts, controls, keys };
      });

      expect(geometry.scrollTop).toBe(0);
      expect(geometry.efforts).toHaveLength(4);
      for (const effort of geometry.efforts) expect(effort.bottom).toBeLessThanOrEqual(geometry.barTop);
      for (const bottom of geometry.controls) expect(bottom).toBeLessThanOrEqual(geometry.barTop);
      expect(geometry.footerBottom).toBeLessThanOrEqual(phone.height);
      for (const height of geometry.keys) expect(height).toBeGreaterThanOrEqual(40);
    });
  }
}
