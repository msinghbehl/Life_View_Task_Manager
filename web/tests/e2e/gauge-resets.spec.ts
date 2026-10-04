import { expect, test } from '@playwright/test';
import { mockApi } from './fixtures';

/**
 * A gauge names its reset in the unit it actually resets on (ticket 117).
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
    const row = page.locator('.gauge-row', { hasText: 'Thing' });
    await expect(row).toBeVisible();
    const text = await row.locator('.gauge-row__per').innerText();
    if (match === null) {
      // ⚠️ `/i`. The cell is uppercased by CSS, so a case-SENSITIVE
      // negative assertion passes against the rendered "RESETS" whatever
      // the code does — it was vacuous until a mutation test removed the
      // `day` guard and this still went green.
      expect(text, 'a day gauge must not name a reset day').not.toMatch(/resets/i);
    } else {
      expect(text).toMatch(match);
    }
  });
}
