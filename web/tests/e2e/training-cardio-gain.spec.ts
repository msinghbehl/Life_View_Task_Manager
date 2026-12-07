import { test, expect, type Locator, type Page } from '@playwright/test';
import { mockApi } from './fixtures';
import { mockCoverage } from './coverageFixtures';
import { mockTraining } from './trainingFixtures';
import { cardioMock } from './cardioFixtures';

/**
 * Ticket 178: a cardio Gain on the finish receipt and on the Recent cardio
 * row, the Coverage panel's Cardio row, and every Zone digit in the mono face.
 */

const BIKE = { id: 15, exercise_id: 150, exercise_name: 'Stationary Bike', min_lo: 25, min_hi: 35, zone: 2, notes: null };

async function finish(page: Page) {
  await page.goto('/train?program_id=1');
  const button = page.getByRole('button', { name: /^Finish/ });
  await button.click();
  if (await button.isVisible()) await button.click();
}

const fontOf = (el: Locator) => el.evaluate((node) => getComputedStyle(node).fontFamily);

test('the receipt names a cardio Gain with every figure in the mono face', async ({ page }) => {
  await mockTraining(page, {
    openSessionId: 501,
    cardio: cardioMock({ slots: [BIKE] }),
    finishCardioGains: [{ exercise_id: 150, name: 'Stationary Bike', duration_s: 2100, distance_m: 9000, zone: 2 }],
    finishCardio: [
      { exercise_id: 150, exercise_name: 'Stationary Bike', status: 'progress', interval: false, min_lo: 30, min_hi: 40, zone: 2 },
    ],
  });
  await finish(page);
  const gain = page.locator('.session-cardio-gain');
  await expect(gain).toHaveText('Gain: Stationary Bike 35 min · 5.59 mi · Zone 2');
  await expect(gain.locator('.num')).toHaveText(['35 min', '5.59 mi', '2']);
  expect(await fontOf(gain.locator('.num').last())).toContain('JetBrains Mono');
  expect(await fontOf(gain)).not.toContain('JetBrains Mono');
  // Rendered, not just declared: in a monospace face the Zone digit is one
  // advance, exactly a sixth of `35 min`.
  const width = (el: Locator) => el.evaluate((node) => node.getBoundingClientRect().width);
  const [zoneWidth, minutesWidth] = [await width(gain.locator('.num').last()), await width(gain.locator('.num').first())];
  expect(zoneWidth * 6).toBeCloseTo(minutesWidth, 1);

  const zone = page.locator('.session-cardio .num').first();
  await expect(zone).toHaveText('2');
  expect(await fontOf(zone)).toContain('JetBrains Mono');
});

test('a receipt with no cardio Gain has no Gain line', async ({ page }) => {
  await mockTraining(page, { openSessionId: 501, cardio: cardioMock({ slots: [BIKE] }) });
  await finish(page);
  await expect(page.getByText(/sets recorded/)).toBeVisible();
  await expect(page.locator('.session-cardio-gain')).toHaveCount(0);
});

test('a standalone Bout that was a Gain says so on its Recent cardio row', async ({ page }) => {
  await mockTraining(page, {
    cardio: cardioMock({
      bouts: [
        { id: 7101, prescribed_bout_id: null, session_id: null, performed_on: '2026-11-08', duration_s: 2400, gain: true },
        { id: 7102, prescribed_bout_id: null, session_id: null, performed_on: '2026-11-06', duration_s: 1800, gain: false },
      ],
    }),
  });
  await page.goto('/train?program_id=1');
  const rows = page.getByRole('list', { name: 'Recent cardio' }).getByRole('listitem');
  await expect(rows).toHaveCount(2);
  await expect(rows.filter({ hasText: '40 min' }).locator('.cardio-recent__gain')).toHaveText(
    'Gain: your best of the last 3 weeks',
  );
  await expect(rows.filter({ hasText: '30 min' }).locator('.cardio-recent__gain')).toHaveCount(0);
});

test('Coverage shows one Cardio row in whole minutes, after the muscles, with its source', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await page.goto('/areas/1');
  const rows = page.locator('.coverage-panel__rows > li');
  const cardio = rows.last();
  await expect(cardio.locator('.row-name')).toHaveText('Cardio');
  await expect(cardio.locator('.coverage-panel__sets')).toHaveText('96 min');
  await expect(cardio.locator('.coverage-panel__badge')).toHaveText('below 150 min');
  await expect(cardio.locator('.coverage-panel__ago')).toHaveText('1d ago');
  await expect(page.locator('.coverage-panel').getByText(/WHO 2020/)).toHaveText(
    'Cardio band: WHO 2020: 150–300 min moderate a week; vigorous counts double',
  );

  await page.getByRole('radio', { name: '30d' }).click();
  await expect(cardio.locator('.coverage-panel__sets')).toHaveText('162 min');
  await expect(cardio.locator('.coverage-panel__badge')).toHaveText('in band');
  await expect(rows.filter({ hasText: 'Cardio' })).toHaveCount(1);
  await expect(rows.first().locator('.coverage-panel__badge')).toHaveText('BELOW MV');
});

test('the Cardio row reads the band in minutes, from its current numbers, in the mono face', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page, {
    cardio: { weekly_minutes: 310, status: 'above_mav', band: { mv: 120, mev: 120, mav: 240 } },
  });
  await page.goto('/areas/1');
  const badge = page.locator('.coverage-panel__cardio .coverage-panel__badge');
  await expect(badge).toHaveText('above 240 min');
  await expect(badge).not.toContainText(/MV|MEV|MAV/i);
  expect(await fontOf(badge)).toContain('JetBrains Mono');
});
