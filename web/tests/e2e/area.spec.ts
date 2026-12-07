import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

const EMPTY_ENVELOPE = { items: [], empty: { reason: 'empty-and-correct' as const, message: 'Nothing here yet.' } };

/** LVTM-0017: one Area component for every Area -- a page rendering two
 * of seven sections (day one) must still look designed, never broken. */

test('a fully empty Area still renders every section with a designed empty state, not a blank page', async ({ page }) => {
  await mockApi(page, {
    gauges: EMPTY_ENVELOPE,
    habits30d: EMPTY_ENVELOPE,
    allowances30d: EMPTY_ENVELOPE,
    goalProgress: EMPTY_ENVELOPE,
    measureChart: EMPTY_ENVELOPE,
    heatmap: { items: [], empty: null },
  });
  await page.goto('/areas/1');
  await expect(page.getByTestId('area-page')).toBeVisible();
  // Every section heading still renders (nothing collapses/disappears).
  const headingTexts = await page.$$eval('h2.eyebrow', (nodes) =>
    nodes.map((n) => n.querySelector('span')?.textContent?.trim()),
  );
  expect(headingTexts).toEqual(['Goals', 'Habits', 'Allowances', 'Last 30 days']);
  // At least the populated widget's empty-state component rendered
  // (not an unhandled blank div).
  await expect(page.locator('[data-empty-kind]').first()).toBeVisible();
});

test('the create affordance stays visible once a section is populated, not just when empty', async ({ page }) => {
  // Regression: `+ Add a Habit`/`+ Add an Allowance`/`+ Add a Goal` used
  // to render only inside each section's empty-state branch, so it
  // vanished the moment the first entity existed -- there was then no
  // in-app way to add a second one.
  await mockApi(page, {
    // `gauges`/`habits30d` default to populated already; `goalProgress`
    // defaults to empty, so it's overridden here to exercise the exact
    // populated-Goals-section branch the bug lived in.
    goalProgress: {
      items: [
        {
          goal_id: 1,
          name: 'Reach goal weight',
          area_id: 1,
          kind: 'open_ended',
          status: 'active',
          pinned: false,
          rung: 'PLAIN',
          fraction: null,
          linked: { habits: [], allowances: [], tasks: [] },
        },
      ],
      empty: null,
    },
  });
  await page.goto('/areas/1');
  await expect(page.getByTestId('area-page')).toBeVisible();
  await expect(page.getByRole('link', { name: '+ Add an Allowance' })).toBeVisible();
  await expect(page.getByRole('link', { name: '+ Add a Habit' })).toBeVisible();
  await expect(page.getByRole('link', { name: '+ Add a Goal' })).toBeVisible();
});

test('the same component renders two different Areas (LVTM-0017: no bespoke pages)', async ({ page }) => {
  await mockApi(page);
  // ⚠️ Ticket 160: read the markup only once each Area's sections have loaded; on the built
  // preview the first read could land before the Goals section existed (1 failure in a serial run).
  await page.goto('/areas/1');
  await page.waitForLoadState('networkidle');
  const areaOneMarkup = await page.getByTestId('area-page').innerHTML();
  await page.goto('/areas/2');
  await page.waitForLoadState('networkidle');
  const areaTwoMarkup = await page.getByTestId('area-page').innerHTML();
  // Same section heading structure regardless of which Area id.
  const headingsFor = (html: string) => [...html.matchAll(/<h2 class="eyebrow"[^>]*>.*?<span[^>]*>([^<]+)</gs)].map((m) => m[1]);
  expect(headingsFor(areaOneMarkup)).toEqual(headingsFor(areaTwoMarkup));
});

test('a numeric id with no Area behind it says so, not "Area 9999" over empty sections', async ({ page }) => {
  await mockApi(page, {});
  await page.goto('/areas/9999');
  await expect(page.getByRole('heading', { level: 1, name: 'No such Area' })).toBeVisible();
  await expect(page.getByText('Area 9999')).toHaveCount(0);
});
