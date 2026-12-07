import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { mockApi, setTheme } from './fixtures';
import { mockCountdown } from './countdownFixtures';
import { PLAN_TODAY, mockCheckpoints } from './checkpointFixtures';

// Ticket 147c D6/D7: the Countdown block on Today. It leads the panel stack,
// says its level as a word and a token, absorbs the gym Habit and the calorie
// Cap it shows, and its Habit ticks like any other.

const block = (page: Page) => page.getByTestId('countdown');

/** The colour a token resolves to inside the block, in the current theme. */
async function tokenColour(page: Page, token: string): Promise<string> {
  return block(page).evaluate((el, t) => {
    const probe = document.createElement('span');
    probe.style.color = `var(${t})`;
    el.appendChild(probe);
    const colour = getComputedStyle(probe).color;
    probe.remove();
    return colour;
  }, token);
}

test('no block, and nothing absorbed, when there is no Countdown', async ({ page }) => {
  await mockCountdown(page, null);
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Mark "Read" done' })).toBeVisible();
  await expect(block(page)).toHaveCount(0);
  await page.getByRole('button', { name: 'This week' }).click();
  await expect(page.locator('#period-week').locator('..')).toContainText('Gym');
  await expect(page.locator('section[aria-labelledby="period-day"]')).toContainText('Calories');
});

for (const theme of ['light', 'dark'] as const) {
  for (const [level, word, token] of [
    ['on_pace', 'on pace', '--good'],
    ['at_risk', 'at risk', '--accent'],
    ['missed', 'missed', '--bad'],
  ] as const) {
    test(`${word} reads as a word and ${token}, ${theme}`, async ({ page }) => {
      await mockCountdown(page, level, { overdueGoals: [{ goal_id: 9, name: 'Old goal', days_overdue: 3, slips_exhausted: false }] });
      await page.goto('/');
      await setTheme(page, theme);
      const status = block(page).getByTestId('countdown-level');
      await expect(status).toHaveText(word);
      expect(await status.evaluate((el) => getComputedStyle(el).color)).toBe(await tokenColour(page, token));
      // First in the stack: above the Alert zone.
      const order = await page.locator('.page__scroll > .panel-stack > *').evaluateAll((els) =>
        els.map((el) => el.getAttribute('data-testid')).filter(Boolean),
      );
      expect(order.slice(0, 2)).toEqual(['countdown', 'alert-zone']);
    });
  }
}

test('days left is the largest figure on Today', async ({ page }) => {
  await mockCountdown(page, 'at_risk');
  await page.goto('/');
  const days = block(page).getByTestId('countdown-days');
  await expect(days).toHaveText('21');
  const sizes = await page.locator('.num').evaluateAll((els) => els.map((el) => parseFloat(getComputedStyle(el).fontSize)));
  const own = parseFloat(await days.evaluate((el) => getComputedStyle(el).fontSize));
  expect(own).toBe(Math.max(...sizes));
  expect(await days.evaluate((el) => getComputedStyle(el).fontFamily)).toContain('JetBrains Mono');
});

test('the block carries the checkpoint, weight, gym week, Gains due and eating', async ({ page }) => {
  await mockCountdown(page, 'missed');
  await page.goto('/');
  const b = block(page);
  await expect(b.getByRole('link', { name: /Lean by spring/ })).toHaveAttribute('href', '/areas/1');
  await expect(b).toContainText('December checkpoint');
  await expect(b.getByTestId('countdown-weight')).toContainText('214.1 lb');
  await expect(b.getByTestId('countdown-weight')).toContainText('209.0');
  await expect(b.getByTestId('countdown-weight')).toContainText('1.1 lb behind pace');
  await expect(b.getByTestId('countdown-weight-source')).toHaveText('week avg · ');
  await expect(b.getByTestId('countdown-weight')).toContainText('on Dec 13');
  await expect(b.getByTestId('countdown-week-7')).toContainText('1 of 3');
  const lifts = b.getByTestId('countdown-lifts').getByRole('listitem');
  await expect(lifts).toHaveCount(2);
  await expect(lifts.nth(0)).toContainText('Seated Cable Row');
  await expect(lifts.nth(0)).toContainText('missed');
  await expect(lifts.nth(1)).toContainText('220 × 14');
  const eating = b.getByTestId('countdown-eating-1');
  await expect(eating).toContainText('Yesterday over');
  expect(await eating.getByTestId('countdown-yesterday').evaluate((el) => getComputedStyle(el).color)).toBe(
    await tokenColour(page, '--bad'),
  );
});

test('a met yesterday is not painted --bad', async ({ page }) => {
  await mockCountdown(page, 'on_pace');
  await page.goto('/');
  const yesterday = block(page).getByTestId('countdown-yesterday');
  await expect(yesterday).toHaveText('Yesterday met');
  expect(await yesterday.evaluate((el) => getComputedStyle(el).color)).not.toBe(await tokenColour(page, '--bad'));
  await expect(block(page).getByTestId('countdown-lifts')).toHaveCount(0);
});

test('the absorbed rows leave the commitments list and appear only in the block', async ({ page }) => {
  await mockCountdown(page, 'at_risk');
  await page.goto('/');
  await expect(block(page).getByRole('button', { name: 'Mark "Gym" done' })).toBeVisible();
  await expect(block(page)).toContainText('Calories');
  await page.getByRole('button', { name: 'This week' }).click();
  await expect(page.getByRole('button', { name: 'Mark "Gym" done' })).toHaveCount(1);
  const day = page.locator('section[aria-labelledby="period-day"]');
  await expect(day).toContainText('Eating out');
  await expect(day).not.toContainText('Calories');
  await expect(day.getByRole('button', { name: 'Mark "Read" done' })).toBeVisible();
});

test('Gym ticks from inside the block', async ({ page }) => {
  let body: Record<string, unknown> | null = null;
  await mockCountdown(page, 'at_risk');
  await page.route('**/habits/7/completions', (route) => {
    body = JSON.parse(route.request().postData() ?? '{}');
    return route.fulfill({ status: 201, json: { id: 1 } });
  });
  await page.goto('/');
  await block(page).getByRole('button', { name: 'Mark "Gym" done' }).click();
  await expect.poll(() => body).toEqual({ occurred_on: '2026-12-10' });
});

for (const theme of ['light', 'dark'] as const) {
  test(`no axe violations with the block, ${theme}`, async ({ page }) => {
    await mockCountdown(page, 'missed');
    await page.goto('/');
    await setTheme(page, theme);
    await expect(block(page)).toBeVisible();
    expect((await new AxeBuilder({ page }).include('[data-testid="countdown"]').analyze()).violations).toEqual([]);
  });
}

test.describe('the switch on the Goal block', () => {
  test('a Dated Goal offers it and sends the switch, an Open-ended one does not', async ({ page }) => {
    let sent: unknown = null;
    await page.clock.setFixedTime(PLAN_TODAY);
    await mockCheckpoints(page);
    await page.route('**/entities/goal/*', (route) => {
      sent = { url: route.request().url(), method: route.request().method(), body: route.request().postDataJSON() };
      return route.fulfill({ json: { ok: true } });
    });
    await page.goto('/areas/1');
    const toggle = page.locator('section.goal', { hasText: 'Lean by spring' })
      .getByRole('switch', { name: 'Count down every morning' });
    await expect(toggle).toHaveAttribute('aria-checked', 'false');
    await toggle.click();
    await expect.poll(() => sent).toEqual({
      url: expect.stringContaining('/entities/goal/5'), method: 'PATCH', body: { countdown: true },
    });
    await expect(page.locator('section.goal', { hasText: 'Get stronger' }).getByRole('switch')).toHaveCount(0);
  });
});

test('the default fixture answers null, so other specs see no block', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await expect(page.getByTestId('today-page')).toBeVisible();
  await expect(block(page)).toHaveCount(0);
});
