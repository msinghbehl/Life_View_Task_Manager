import { test, expect } from '@playwright/test';
import { MONTHLY_TODAY, mockApi } from './fixtures';

/**
 * Growth's invariants: a `since` date on every window including
 * all-time, no lifetime total anywhere, and the Level rendered as a
 * marker rather than a progress bar (LVTM-0012, ticket 28).
 */

test('section order is fixed: growth, lost/forgone, heatmap, level, coaching', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  // Auto-retrying, as in inbox.spec.ts: a one-shot `$$eval` read the
  // headings before the data arrived whenever the dev server was cold.
  await expect(page.locator('h2.eyebrow > span:first-child')).toHaveText([
    'Growth', 'Lost & Forgone', 'Month by month', 'Consistency', 'Level', 'Coaching note',
  ]);
});

for (const window of ['30d', '6mo', '1yr', 'All']) {
  test(`"${window}" window shows a since date`, async ({ page }) => {
    await mockApi(page);
    await page.goto('/growth');
    await page.getByRole('radio', { name: window }).click();
    await expect(page.getByTestId('growth-since')).toContainText(/since/i);
  });
}

test('no lifetime total is ever rendered -- the Level never shows XP at all', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  const levelSection = page.getByTestId('level-marker');
  await expect(levelSection).toBeVisible();
  await expect(levelSection).not.toContainText('XP');
});

test('Level renders as a marker, never a progress bar', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  await expect(page.locator('progress')).toHaveCount(0);
  await expect(page.getByRole('progressbar')).toHaveCount(0);
  const marker = page.getByTestId('level-marker');
  await expect(marker.locator('.level-marker__glyph')).toBeVisible();
  // No fill-styled bar element (the pattern GaugeRow/AreaShareRow both use).
  await expect(marker.locator('i, .level-marker__bar')).toHaveCount(0);
});

test('Lost and Forgone render as two distinct, non-summed figures', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  const panel = page.getByTestId('lost-forgone');
  // Two separate cards, never one merged/summed figure.
  await expect(panel.locator('.lost-forgone__card')).toHaveCount(2);
  await expect(panel.locator('.lost-forgone__label')).toHaveText(['Lost', 'Forgone']);
  await expect(panel.locator('.lost-forgone__card--lost .lost-forgone__value')).toContainText('15');
  await expect(panel.locator('.lost-forgone__card--forgone .lost-forgone__value')).toContainText('60');
});

test('a genuinely empty database shows no XP total, not "+1 XP"', async ({ page }) => {
  // ⚠️ Regression test: `core.economy_area.area_share` correctly returns
  // `Fraction(0, 1)` (never a `ZeroDivisionError`) when total Growth
  // across every Area is genuinely zero -- a real, freshly-migrated
  // day-one database. `AreaShareRow` used to report that fraction's
  // denominator straight to the header as if it were the total XP
  // figure, showing "+1 XP" on a database where nothing has ever
  // happened. Only a nonzero numerator can prove the denominator is a
  // meaningful total; a zero-numerator, zero-total row must leave the
  // header at its "—" (no data yet) state instead.
  await mockApi(page, {
    areaShare: {
      applicable: true,
      area_id: 1,
      share: { numerator: 0, denominator: 1 },
      top_rival_area_id: null,
      top_rival_share: { numerator: 0, denominator: 1 },
    },
  });
  await page.goto('/growth');
  const total = page.getByTestId('growth-total-xp');
  await expect(total).toHaveText('— XP');
  await expect(total).not.toContainText('+1');
});

test.describe('the Forgone breakdown (ticket 76)', () => {
  // Forgone shipped as a bare integer: it named no entity, no day and no
  // reason, so it could be read but not acted on -- "I woke up and saw 10
  // in forgone XP, but I have no clue what caused this."

  test('the figure is not fetched apart before it is asked for', async ({ page }) => {
    // ⚠️ The fold walks every Habit, Allowance, Goal and Task. Growth
    // already pays for that walk three times, so the breakdown must be a
    // question the user asks, not part of the page's resting cost.
    let detailFetches = 0;
    await mockApi(page);
    await page.route('**/economy/forgone-detail*', (route) => {
      detailFetches += 1;
      route.fulfill({ json: { since: '2026-08-01', until: '2026-08-31', forgone_xp: 60, items: [] } });
    });
    await page.goto('/growth');
    await expect(page.getByTestId('lost-forgone')).toBeVisible();
    expect(detailFetches).toBe(0);
  });

  test('expanding names the entity, the period and the arithmetic', async ({ page }) => {
    await mockApi(page);
    await page.goto('/growth');
    await page.getByRole('button', { name: /what caused this/i }).click();

    const detail = page.getByTestId('forgone-detail');
    await expect(detail).toBeVisible();
    await expect(detail).toContainText('Caffeine');
    await expect(detail).toContainText('2026-08-25');
    // The arithmetic the verdict used -- not a vague "you went over".
    await expect(detail).toContainText('Logged 2 against a cap of 1.17');
    // ⚠️ The blend explanation is the whole point: without it, "cap of
    // 1.17" reads as a bug rather than a rule.
    await expect(detail).toContainText('changed mid-period');
    await expect(detail).toContainText('day-weighted');
  });

  test('the rows add up to the figure on the card', async ({ page }) => {
    // ⚠️ A breakdown that can contradict the number it explains is worse
    // than none. The two come from one fold server-side; this pins that
    // the page renders both without transforming either.
    await mockApi(page, {
      lostForgone: { since: '2026-08-01', until: '2026-08-31', lost_xp: 0, forgone_xp: 25 },
      forgoneDetail: {
        since: '2026-08-01', until: '2026-08-31', forgone_xp: 25,
        items: [
          { entity_kind: 'habit', entity_id: 1, name: 'Gym', area_id: 1, on: '2026-08-30', xp: 15, units: 3, period_start: null, period_end: null, headline: '3 required completions not logged for this period.', note: null },
          { entity_kind: 'task', entity_id: 9, name: 'File taxes', area_id: 2, on: '2026-08-28', xp: 10, units: 1, period_start: null, period_end: null, headline: 'Due 2026-08-28 and never completed.', note: null },
        ],
      },
    });
    await page.goto('/growth');
    await page.getByRole('button', { name: /what caused this/i }).click();

    // ⚠️ `allTextContents()` does not auto-wait, so it must be preceded by
    // an assertion that does — otherwise it reads an empty list the
    // instant the panel opens and "0 === 0" would quietly pass for a
    // panel that never rendered anything.
    await expect(page.locator('.forgone-detail__xp')).toHaveCount(2);
    const xps = await page.locator('.forgone-detail__xp').allTextContents();
    const summed = xps.reduce((t, x) => t + Number(x.replace(/[^0-9]/g, '')), 0);
    expect(summed).toBe(25);
    await expect(page.getByTestId('lost-forgone')).toContainText('25 XP');
    // A grouped row says so rather than hiding the count.
    await expect(page.getByTestId('forgone-detail')).toContainText('3 missed slots');
  });

  test('a zero Forgone offers no explanation to open', async ({ page }) => {
    // A "What caused this?" control on a zero promises an answer and then
    // shows an empty list.
    await mockApi(page, {
      lostForgone: { since: '2026-08-01', until: '2026-08-31', lost_xp: 15, forgone_xp: 0 },
    });
    await page.goto('/growth');
    await expect(page.getByTestId('lost-forgone')).toBeVisible();
    await expect(page.getByRole('button', { name: /what caused this/i })).toHaveCount(0);
  });
});

test.describe('the coaching archive (ticket 113)', () => {
  test('a monthly note and a Block Review note render together, distinguishably', async ({ page }) => {
    // ⚠️ The fitness note is the MORE RECENT row by `created_at` -- this
    // is exactly the case that used to bury the monthly note under "N
    // superseded notes" (picking one globally-newest "current" row
    // across BOTH series). Both must now read as fully current, each in
    // its own labelled series.
    await mockApi(page, {
      coachingNotes: [
        {
          id: 2,
          period_key: 'fitness-5',
          body: "Bench earned a jump; deload wasn't triggered.",
          created_at: '2026-02-16T03:00:00.000Z',
          current: true,
        },
        {
          id: 1,
          period_key: '2026-01',
          body: "January's monthly note.",
          created_at: '2026-02-01T03:00:00.000Z',
          current: true,
        },
      ],
    });
    await page.goto('/growth');

    const monthly = page.getByTestId('coaching-archive-monthly');
    const fitness = page.getByTestId('coaching-archive-fitness');
    await expect(monthly).toContainText("January's monthly note.");
    await expect(fitness).toContainText("Bench earned a jump");
    // Neither reads as superseded -- no "Show N superseded notes" toggle
    // in either series.
    await expect(monthly.getByRole('button')).toHaveCount(0);
    await expect(fitness.getByRole('button')).toHaveCount(0);
  });

  test('an empty archive shows two distinct empty states, not one', async ({ page }) => {
    await mockApi(page, { coachingNotes: [] });
    await page.goto('/growth');
    await expect(page.getByTestId('coaching-archive-monthly')).toContainText('Nothing generated yet');
    await expect(page.getByTestId('coaching-archive-fitness')).toContainText('Nothing generated yet');
  });
});

test.describe('month by month (ticket 124)', () => {
  test.beforeEach(async ({ page }) => {
    await page.clock.setFixedTime(new Date(`${MONTHLY_TODAY}T12:00:00`));
  });

  test('newest month first and open; each month says what part of it it covers', async ({ page }) => {
    await mockApi(page);
    await page.goto('/growth');
    const rows = page.getByTestId('month-by-month').locator('.mbm__row');
    await expect(rows).toHaveCount(2);
    await expect(rows.nth(0).locator('.mbm__name')).toHaveText('Oct 2026to date');
    await expect(rows.nth(1).locator('.mbm__name')).toHaveText('Sep 2026since Sep 7');
    await expect(rows.nth(0)).toHaveAttribute('aria-expanded', 'true');
    await expect(rows.nth(1)).toHaveAttribute('aria-expanded', 'false');
    await expect(rows.nth(0).locator('.mbm__num')).toHaveText(['net +520', 'lost −40', 'forgone 55']);
  });

  test('an open month lists its Areas, with figures in the same columns', async ({ page }) => {
    await mockApi(page);
    await page.goto('/growth');
    const areas = page.locator('#mbm-areas-2026-10 .mbm__area');
    await expect(areas.locator('.mbm__name')).toHaveText(['Fitness', 'Financial']);
    await expect(areas.nth(0).locator('.mbm__num')).toHaveText(['net +300', 'lost −40', 'forgone 45']);
    await expect(areas.nth(1).locator('.mbm__num')).toHaveText(['net +220', 'lost 0', 'forgone 10']);
    // Same grid, so the digits align with the month row above them.
    const monthNet = await page.locator('.mbm__row').first().locator('.mbm__num').first().boundingBox();
    const areaNet = await areas.first().locator('.mbm__num').first().boundingBox();
    expect(Math.abs((monthNet!.x + monthNet!.width) - (areaNet!.x + areaNet!.width))).toBeLessThan(1);
  });

  test('tapping a month opens it, and tapping again closes it', async ({ page }) => {
    await mockApi(page);
    await page.goto('/growth');
    const [oct, sep] = [page.locator('.mbm__row').nth(0), page.locator('.mbm__row').nth(1)];
    await sep.click();
    await expect(sep).toHaveAttribute('aria-expanded', 'true');
    await expect(page.locator('#mbm-areas-2026-09 .mbm__name')).toHaveText(['Fitness', 'Career']);
    await oct.click();
    await expect(oct).toHaveAttribute('aria-expanded', 'false');
    await expect(page.locator('#mbm-areas-2026-10')).toHaveCount(0);
  });

  test('no figure adds the months together', async ({ page }) => {
    await mockApi(page);
    await page.goto('/growth');
    const section = page.locator('section', { has: page.getByTestId('month-by-month') });
    await expect(section).not.toContainText(/total|all.time|lifetime/i);
    // 410 + 520 — the lifetime figure LVTM-0012 forbids — appears nowhere.
    await expect(section).not.toContainText('930');
  });

  test('a quiet month says so rather than showing an empty box', async ({ page }) => {
    await mockApi(page, {
      monthly: {
        since: '2026-10-01', until: MONTHLY_TODAY,
        months: [{ month: '2026-10', since: '2026-10-01', until: MONTHLY_TODAY, partial: true, growth_xp: 0, lost_xp: 0, forgone_xp: 0, areas: [] }],
      },
    });
    await page.goto('/growth');
    await expect(page.locator('.mbm__quiet')).toHaveText('Nothing earned, lost or forgone this month.');
  });

  test('a failed load says so instead of showing a month of zeros', async ({ page }) => {
    await mockApi(page);
    await page.route('**/economy/monthly*', (route) => route.fulfill({ status: 500, json: { detail: 'boom' } }));
    await page.goto('/growth');
    await expect(page.getByText("Couldn't load the months")).toBeVisible();
    await expect(page.getByTestId('month-by-month')).toHaveCount(0);
  });
});
