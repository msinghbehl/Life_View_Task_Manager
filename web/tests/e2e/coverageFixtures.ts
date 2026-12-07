import type { Page } from '@playwright/test';

/**
 * Route mocks for ticket 110's Coverage panel, kept separate from
 * `fixtures.ts`'s `mockApi` the same way `trainingFixtures.ts` is --
 * `/programs`/`/coverage`/`/coverage/swap` are training-domain routes no
 * other Area-page widget touches, and keeping them here avoids a second
 * worker's concurrent edits to the shared `fixtures.ts` colliding with
 * this ticket's own.
 */

export const COVERAGE_PROGRAM = {
  id: 1,
  area_id: 1,
  habit_id: 1,
  name: 'Full Body',
  active: true,
  deleted: false,
};

const SECONDARY_WEIGHT_NOTE =
  'A secondary muscle counts half a set -- a declared convention, not a measurement (ADR 0035).';

/** One row per status this panel renders differently, so a single mocked
 * response exercises every badge colour/wording at once. `calves` is the
 * one `below_mv` row -- the only status that offers a swap -- and its
 * name is also what `coverageSwapResponse` answers for. */
function coverageItems(windowFactor: number) {
  return [
    { muscle: 'abdominals', weekly_sets: 2 * windowFactor, status: 'below_mv' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: null },
    { muscle: 'biceps', weekly_sets: 8 * windowFactor, status: 'maintaining' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 3 },
    { muscle: 'calves', weekly_sets: 2 * windowFactor, status: 'below_mv' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: null },
    { muscle: 'chest', weekly_sets: 14 * windowFactor, status: 'in_band' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 0 },
    { muscle: 'forearms', weekly_sets: 1.5 * windowFactor, status: 'unbanded' as const, banded: false, band: null, days_since: 12 },
    { muscle: 'glutes', weekly_sets: 24 * windowFactor, status: 'above_mav' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 1 },
    { muscle: 'hamstrings', weekly_sets: 12 * windowFactor, status: 'in_band' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 45 },
    { muscle: 'lats', weekly_sets: 10 * windowFactor, status: 'in_band' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 2 },
    { muscle: 'middle back', weekly_sets: 9 * windowFactor, status: 'maintaining' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 5 },
    { muscle: 'quadriceps', weekly_sets: 13 * windowFactor, status: 'in_band' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 4 },
    { muscle: 'shoulders', weekly_sets: 11 * windowFactor, status: 'in_band' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 6 },
    { muscle: 'triceps', weekly_sets: 10 * windowFactor, status: 'in_band' as const, banded: true, band: { mv: 6, mev: 10, mav: 20 }, days_since: 7 },
  ];
}

export interface CoverageScenario {
  /** `null` renders the Area with no live/active training Program at
   * all -- the panel must render nothing (LVTM-0017). */
  programs?: unknown[] | null;
  swapItems?: { id: number; slug: string; name: string; equipment: string | null }[];
  /** Overrides the Cardio row in both windows (ticket 179 D7). */
  cardio?: Record<string, unknown>;
}

export async function mockCoverage(page: Page, scenario: CoverageScenario = {}) {
  let swapCallCount = 0;

  await page.route('**/programs', (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    return route.fulfill({ json: scenario.programs === null ? [] : (scenario.programs ?? [COVERAGE_PROGRAM]) });
  });

  await page.route('**/coverage?*', (route) => {
    const url = new URL(route.request().url());
    const window = url.searchParams.get('window') ?? '7d';
    const factor = window === '30d' ? 4 : 1;
    return route.fulfill({
      json: {
        program_id: COVERAGE_PROGRAM.id,
        window,
        secondary_weight: 0.5,
        secondary_weight_note: SECONDARY_WEIGHT_NOTE,
        items: coverageItems(factor),
        cardio: {
          weekly_minutes: window === '30d' ? 162.4 : 95.5,
          status: window === '30d' ? 'in_band' : 'below_mv',
          band: { mv: 150, mev: 150, mav: 300 },
          source: 'WHO 2020: 150–300 min moderate a week; vigorous counts double',
          days_since: 1,
          ...scenario.cardio,
        },
      },
    });
  });

  await page.route('**/coverage/swap?*', (route) => {
    swapCallCount += 1;
    const url = new URL(route.request().url());
    const muscle = url.searchParams.get('muscle') ?? '';
    return route.fulfill({
      json: {
        muscle,
        secondary_weight_note: SECONDARY_WEIGHT_NOTE,
        items:
          scenario.swapItems ??
          [{ id: 501, slug: 'standing_calf_raise', name: 'Standing Calf Raise', equipment: 'machine' }],
      },
    });
  });

  return {
    swapCallCount: () => swapCallCount,
  };
}
