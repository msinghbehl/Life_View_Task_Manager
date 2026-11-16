import { expect, test, type Locator, type Page } from '@playwright/test';
import { MONTHLY_TODAY, mockApi } from './fixtures';
import { HISTORY } from './monthlyFixtures';

test.use({ reducedMotion: 'reduce' });

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(new Date(`${MONTHLY_TODAY}T12:00:00`));
  await mockApi(page, { monthly: HISTORY });
  await page.goto('/growth');
});

const section = (page: Page) => page.locator('section', { has: page.getByTestId('month-by-month') });
const years = (page: Page) => page.getByRole('group', { name: 'Jump to year' });
const slot = (page: Page, month: string) => page.locator(`.mbm-slot[data-month="${month}"]`);
const bar = (page: Page, month: string, which: 'up' | 'down') =>
  slot(page, month).locator(`[data-bar="${which}"]`);
const height = async (l: Locator) => (await l.boundingBox())!.height;
// The bars ease to their heights over 500 ms (`.mbm-bar`'s transition). A height read mid-ease is
// not the chart's height, and two reads a few ms apart are two different charts. Wait until the
// page has no animation left running, then read.
const settled = (page: Page) =>
  page.evaluate(async () => {
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => undefined)));
  });
const int = (s: string) => Number(s.replace('−', '-').replace(/[^\d-]/g, ''));

test('opens on Growth with the newest month selected and its figures shown', async ({ page }) => {
  await expect(page.getByRole('radio', { name: 'Growth' })).toBeChecked();
  await expect(slot(page, '2026-10')).toHaveAttribute('aria-pressed', 'true');
  await expect(slot(page, '2026-10')).toHaveAccessibleName(
    'October 2026: net +498 XP, earned 541, lost 43, to date',
  );
  const detail = page.getByTestId('month-detail');
  await expect(detail.locator('h3')).toContainText('October 2026');
  await expect(detail.locator('h3')).toContainText('to date');
  await expect(detail.locator('.mbm-figs dd')).toHaveText(['+498', '−43', '142']);
  await expect(section(page).locator('.mbm-key--legend')).toHaveCount(0);
});

test('Earned & lost shows a legend and a month that lost more than it earned both ways', async ({ page }) => {
  await page.getByRole('radio', { name: 'Earned & lost' }).click();
  await expect(section(page).getByRole('list', { name: 'Legend' })).toHaveText(/Earned\s*Lost/);
  await expect(slot(page, '2026-02')).toHaveAccessibleName('February 2026: net −30 XP, earned 120, lost 150');
  await settled(page);
  const ratio = async () =>
    (await height(bar(page, '2026-02', 'up'))) / (await height(bar(page, '2026-02', 'down')));
  await expect.poll(ratio).toBeCloseTo(120 / 150, 1);
  const up = await height(bar(page, '2026-02', 'up'));
  const down = await height(bar(page, '2026-02', 'down'));
  expect(up).toBeGreaterThan(0);
  expect(down).toBeGreaterThan(up);
  // The bars share one scale: October's earned 541 against February's 120.
  const oct = await height(bar(page, '2026-10', 'up'));
  expect(oct / up).toBeCloseTo(541 / 120, 0);
  // The up bar sits above the zero line, the down bar below it.
  const upBox = (await bar(page, '2026-02', 'up').boundingBox())!;
  const downBox = (await bar(page, '2026-02', 'down').boundingBox())!;
  expect(upBox.y + upBox.height).toBeCloseTo(downBox.y, 0);
});

test('Growth draws a negative net below the line', async ({ page }) => {
  expect(await height(bar(page, '2026-02', 'up'))).toBeCloseTo(0, 0);
  expect(await height(bar(page, '2026-02', 'down'))).toBeGreaterThan(0);
  expect(await height(bar(page, '2026-03', 'down'))).toBeCloseTo(0, 0);
  expect(await height(bar(page, '2026-03', 'up'))).toBeGreaterThan(0);
});

test('Lost draws only what was lost, rising from the line', async ({ page }) => {
  await page.getByRole('radio', { name: 'Lost', exact: true }).click();
  await expect(section(page).getByText('XP lost to broken streaks, per month.')).toBeVisible();
  await expect(section(page).locator('.mbm-key--legend')).toHaveCount(0);
  const ratio = async () =>
    (await height(bar(page, '2026-02', 'up'))) / (await height(bar(page, '2026-10', 'up')));
  await expect.poll(ratio).toBeCloseTo(150 / 43, 0);
  await expect.poll(() => height(bar(page, '2026-04', 'up'))).toBeCloseTo(0, 0);
  await expect.poll(() => height(bar(page, '2026-02', 'down'))).toBeCloseTo(0, 0);
});

test('tapping, arrow keys and year chips move the selected month and its Areas', async ({ page }) => {
  const detail = page.getByTestId('month-detail');
  await slot(page, '2026-02').click();
  await expect(slot(page, '2026-02')).toHaveAttribute('aria-pressed', 'true');
  await expect(detail.locator('h3')).toHaveText('February 2026');
  await expect(detail.locator('.mbm-figs dd')).toHaveText(['−30', '−150', '61']);
  await expect(detail.locator('.mbm-areas__row').first()).toContainText('Fitness');

  await page.keyboard.press('ArrowRight');
  await expect(slot(page, '2026-03')).toHaveAttribute('aria-pressed', 'true');
  await expect(slot(page, '2026-03')).toBeFocused();
  await expect(detail.locator('h3')).toHaveText('March 2026');
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('ArrowLeft');
  await expect(slot(page, '2026-01')).toBeFocused();

  await years(page).getByRole('button', { name: '2025' }).click();
  await expect(slot(page, '2025-12')).toHaveAttribute('aria-pressed', 'true');
  await expect(years(page).getByRole('button', { name: '2025' })).toHaveAttribute('aria-pressed', 'true');
  await years(page).getByRole('button', { name: '2026' }).click();
  await expect(slot(page, '2026-10')).toHaveAttribute('aria-pressed', 'true');
});

test('the Area rows sum to the month they sit under', async ({ page }) => {
  for (const month of ['2026-10', '2026-02', '2025-11']) {
    await slot(page, month).click();
    const detail = page.getByTestId('month-detail');
    const figs = (await detail.locator('.mbm-figs dd').allTextContents()).map(int);
    const rows = detail.locator('.mbm-areas__row');
    for (const [col, want] of figs.entries()) {
      const cells = await rows.evaluateAll((els, c) => els.map((e) => e.children[c + 1].textContent ?? ''), col);
      expect(cells.map(int).reduce((a, b) => a + b, 0)).toBe(want);
    }
  }
});

test('nothing on the page adds the months together', async ({ page }) => {
  const text = (await section(page).textContent()) ?? '';
  await expect(section(page)).not.toContainText(/total|all.time|lifetime/i);
  const shown = new Set((text.replace(/−/g, '-').match(/-?\d+/g) ?? []).map(Number));
  const sum = (f: (m: (typeof HISTORY.months)[number]) => number) => HISTORY.months.reduce((a, m) => a + f(m), 0);
  const totals = [
    sum((m) => m.growth_xp),
    sum((m) => m.growth_xp - m.lost_xp),
    sum((m) => -m.lost_xp),
    sum((m) => m.forgone_xp),
  ];
  for (const t of totals) expect(shown.has(t), `a sum across months (${t}) is on the page`).toBe(false);
});

test('a hidden table lists every month for screen readers', async ({ page }) => {
  const rows = page.getByTestId('month-table').locator('tbody tr');
  await expect(rows).toHaveCount(HISTORY.months.length);
  await expect(rows.last()).toHaveText('October 2026+49854143142');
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
  await page.route('**/economy/monthly*', (route) => route.fulfill({ status: 500, json: { detail: 'boom' } }));
  await page.goto('/growth');
  await expect(page.getByText("Couldn't load the months")).toBeVisible();
  await expect(page.getByTestId('month-by-month')).toHaveCount(0);
});
