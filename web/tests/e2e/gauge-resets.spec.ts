import { expect, test } from '@playwright/test';
import { mockApi } from './fixtures';

/**
 * An Allowance GROUP names its reset, in the unit it actually resets on
 * (tickets 117, 118).
 *
 * ⚠️ 118 moved this off the row. `.gauge-row__per` is a 34px two-line
 * column (`WEEK` / `max`); a third token overflowed it into the FREEZE
 * button and shipped `· RESETS NOV 1FREEZE`. Every Allowance in a period
 * group shares one fixed calendar boundary anyway, so the row was
 * repeating one fact N times in the narrowest cell on the page.
 *
 * ⚠️ A first draft rendered a weekday for every period and shipped
 * `Fruit servings · day · resets Mon` — a daily Allowance resets every
 * midnight, so naming a weekday says the opposite of the truth. And
 * `resets Sun` for a MONTHLY one (2026-11-01 happens to be a Sunday) is
 * true and useless: the date is the fact there.
 */
function gauge(period: string, resetsOn: string) {
  return {
    items: [
      {
        allowance_id: 1,
        name: 'Thing',
        area_id: 1,
        direction: 'cap',
        period,
        unit: 'COUNT',
        remaining: 2,
        bound: 3,
        pace: null,
        breached: false,
        paused: false,
        pinned: false,
        period_resets_on: resetsOn,
      },
    ],
    empty: null,
  };
}

/** ⚠️ Only the `day` group opens by default, so a week/month gauge
 * renders inside a collapsed section and matches nothing. The heading is
 * clicked first — without this the assertions would pass by finding no
 * row at all, the trap ticket 90's e2e fell into once. */
async function openGroup(page: import('@playwright/test').Page, key: string) {
  if (key === 'day') return;
  // The heading is an `h2` wrapping a real `button` — click the button.
  await page.locator(`h2#period-${key} button.eyebrow__toggle`).click();
}

const CASES = [
  // ⚠️ Matched case-INSENSITIVELY. `.gauge-row__per` is
  // `text-transform: uppercase`, so `innerText` returns the rendered
  // casing and a case-sensitive pattern fails against working code — as
  // it did on the first run of this very file.
  { period: 'day', resets: '2026-10-05', match: null },
  { period: 'week', resets: '2026-10-11', match: /resets sun/i },
  { period: 'month', resets: '2026-11-01', match: /resets nov 1/i },
];

for (const { period, resets, match } of CASES) {
  test(`a ${period} gauge labels its reset correctly`, async ({ page }) => {
    await mockApi(page, { gauges: gauge(period, resets) });
    await page.goto('/');
    await openGroup(page, period);
    await expect(page.locator('.gauge-row', { hasText: 'Thing' })).toBeVisible();
    const text = await page
      .locator('.subhead', { hasText: 'Allowances' })
      .first()
      .innerText();
    if (match === null) {
      // ⚠️ `/i`. The cell is uppercased by CSS, so a case-SENSITIVE
      // negative assertion passes against the rendered "RESETS" whatever
      // the code does — it was vacuous until a mutation test removed the
      // `day` guard and this still went green.
      expect(text, 'a day group must not name a reset day').not.toMatch(/resets/i);
    } else {
      expect(text).toMatch(match);
    }
  });
}

/**
 * The Habit group states its reset once when they agree, and falls back
 * to per-row the moment they do not (ticket 118).
 *
 * ⚠️ Unlike an Allowance, an n-per-week Habit anchors to its own
 * start_date (LVTM-0008), so two really can differ. A heading that spoke
 * for all of them would then be lying about some.
 */
function weeklyHabit(id: number, name: string, resets: string) {
  return {
    entity_kind: 'habit', entity_id: id, name, area_id: 1, pinned: false,
    breached: false, paused: false, current_streak: 3, shields_held: 0,
    cadence: 'week', period_done: 1, period_required: 3, done_today: false,
    period_resets_on: resets,
  };
}

test('agreeing habits state the reset once, on the heading', async ({ page }) => {
  await mockApi(page, {
    habitsToday: {
      items: [weeklyHabit(1, 'Gym', '2026-10-05'), weeklyHabit(2, 'Walk', '2026-10-05')],
      empty: null,
    },
  });
  await page.goto('/');
  await page.locator('h2#period-week button.eyebrow__toggle').click();
  const subhead = page.locator('.subhead', { hasText: 'Habits' }).first();
  await expect(subhead).toContainText(/resets mon/i);
  // and NOT repeated on each row
  const gym = page.locator('.rows > li', { hasText: 'Gym' }).first();
  await expect(gym).not.toContainText(/resets/i);
});

test('disagreeing habits keep it on their own rows', async ({ page }) => {
  await mockApi(page, {
    habitsToday: {
      items: [weeklyHabit(1, 'Gym', '2026-10-05'), weeklyHabit(2, 'Swim', '2026-10-08')],
      empty: null,
    },
  });
  await page.goto('/');
  await page.locator('h2#period-week button.eyebrow__toggle').click();
  const subhead = page.locator('.subhead', { hasText: 'Habits' }).first();
  await expect(subhead).not.toContainText(/resets/i);
  await expect(page.locator('.rows > li', { hasText: 'Gym' }).first()).toContainText(/resets mon/i);
  await expect(page.locator('.rows > li', { hasText: 'Swim' }).first()).toContainText(/resets thu/i);
});
