import { expect, test, type Page } from '@playwright/test';
import { setTheme } from './fixtures';
import { PLANNED_CHECKPOINTS, PLAN_TODAY, mockCheckpoints } from './checkpointFixtures';

// Ticket 147b D7: "Plan it" on an Open-ended Goal with no Readings, and a
// planned Goal's Checkpoints rendered inside its block (LVTM-0019).

const block = (page: Page, name: string) => page.locator('section.goal', { hasText: name });

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(PLAN_TODAY);
  await mockCheckpoints(page);
});

test('Plan it is offered only on an active Open-ended Goal with no Readings', async ({ page }) => {
  await page.goto('/areas/1');
  await expect(block(page, 'Get stronger').getByRole('button', { name: 'Plan it' })).toBeVisible();
  for (const name of ['Body weight', 'Lean by spring']) {
    await expect(block(page, name).getByRole('button', { name: 'Plan it' })).toHaveCount(0);
  }
});

test('the Sheet proposes an even split, keeps a hand edit, and sends scaled integers', async ({ page }) => {
  let sent: unknown = null;
  await page.route('**/goals/4/plan', async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({ status: 201, json: { goal_id: 4, today: '2026-12-01', current_due_on: null, checkpoints: [] } });
  });
  await page.goto('/areas/1');
  await block(page, 'Get stronger').getByRole('button', { name: 'Plan it' }).click();
  const sheet = page.getByRole('dialog');
  await sheet.getByLabel('Target date').fill('2027-04-30');
  await sheet.getByLabel("Today's weight (lb)").fill('215.0');
  await sheet.getByLabel('End weight (lb)').fill('185.0');

  const months = sheet.locator('.plan-month');
  await expect(months).toHaveCount(5);
  for (const [date, value] of [['Dec 31', '209.0'], ['Jan 31', '203.0'], ['Feb 28', '197.0'], ['Mar 31', '191.0']]) {
    await expect(sheet.getByLabel(date)).toHaveValue(value);
  }
  await expect(months.last()).toContainText('Apr 30');
  await expect(months.last()).toContainText('185.0 lb end weight');
  await expect(months.filter({ hasText: '+ strength' })).toHaveCount(5);

  const save = sheet.getByRole('button', { name: 'Save plan' });
  await expect(save).toBeDisabled();
  await expect(sheet.getByText('Tick that the date and measure are permanent.')).toBeVisible();
  await sheet.getByLabel('Jan 31').fill('204.0');
  await sheet.getByLabel('I understand the date and measure are permanent').check();
  await expect(save).toBeEnabled();
  await save.click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(sent).toEqual({
    target_date: '2027-04-30',
    start_value: 2150,
    target_value: 1850,
    weight_targets: [2090, 2040, 1970, 1910, 1850],
  });
});

test('Save stays disabled, and says why, while a month moves away from the end weight', async ({ page }) => {
  await page.goto('/areas/1');
  await block(page, 'Get stronger').getByRole('button', { name: 'Plan it' }).click();
  const sheet = page.getByRole('dialog');
  await sheet.getByLabel('Target date').fill('2027-02-28');
  await sheet.getByLabel("Today's weight (lb)").fill('215.0');
  await sheet.getByLabel('End weight (lb)').fill('185.0');
  await sheet.getByLabel('I understand the date and measure are permanent').check();
  await sheet.getByLabel('Jan 31').fill('216.0');
  await expect(sheet.getByText("Jan 31's weight must sit between the month before it and the end weight.")).toBeVisible();
  await expect(sheet.getByRole('button', { name: 'Save plan' })).toBeDisabled();
  // A new end weight is a new proposal: the hand edit goes.
  await sheet.getByLabel('End weight (lb)').fill('186.0');
  await expect(sheet.getByLabel('Jan 31')).toHaveValue('195.7');
  await expect(sheet.getByRole('button', { name: 'Save plan' })).toBeEnabled();
});

for (const theme of ['light', 'dark'] as const) {
  test(`the planned Goal renders its months inside its block, ${theme}`, async ({ page }) => {
    await page.goto('/areas/1');
    await setTheme(page, theme);
    await page.reload();
    const goal = block(page, 'Lean by spring');
    const now = goal.locator('.cp-now');
    await expect(now.getByRole('heading', { name: /January/ })).toBeVisible();
    await expect(now.locator('.cp-now__left')).toHaveText('15days left');
    await expect(now.getByTestId('cp-weight')).toContainText('207.0 lb → 203.0');
    await expect(now.getByTestId('cp-weight')).toContainText('0.9 lb behind the line');
    await expect(now.getByTestId('cp-strength')).toContainText('4/4');
    await expect(now.getByRole('list', { name: 'Gains due soonest' }).getByRole('listitem')).toHaveText([
      'Front squat3 d120 × 13 or 140 × 7',
      'Pull-up5 d7 reps',
      'Bench press10 d45 × 11 or 50 × 7',
    ]);
    const past = goal.getByRole('list', { name: 'Past months' }).getByRole('listitem');
    await expect(past).toHaveCount(1);
    await expect(past.locator('[data-verdict="missed"]')).toHaveText('Missed');
    await expect(past.locator('[data-verdict="met"]')).toHaveText('✓ Met');
    await expect(past).toContainText('209.5 lb · ≤ 209.0 lb');
    await expect(past.getByTestId('cp-closing-week')).toContainText('week of Dec 21');
    await expect(now.getByTestId('cp-current-week')).toContainText('week of Jan 11 avg');
    await expect(goal.getByRole('list', { name: 'Months to come' }).getByRole('listitem')).toHaveText([
      'Feb 28≤ 197.0 lb+ strength', 'Mar 31≤ 191.0 lb+ strength', 'Apr 30≤ 185.0 lb+ strength',
    ]);
    // `--bad` marks the missed verdict and nothing else in the block.
    const bad = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--bad').trim());
    const redText = await goal.locator('.cp *').evaluateAll(
      (els, badColor) => {
        const probe = document.createElement('span');
        probe.style.color = badColor;
        document.body.append(probe);
        const red = getComputedStyle(probe).color;
        probe.remove();
        return els.filter((el) => getComputedStyle(el).color === red && el.children.length === 0).map((el) => el.textContent);
      },
      bad,
    );
    expect(redText).toEqual(['Missed']);
  });
}

test('a lift overdue before the month opens reads its window due date, not missed', async ({ page }) => {
  const jan = PLANNED_CHECKPOINTS.checkpoints[3] as { exercises: object[] };
  const carried = {
    ...(jan.exercises[0] as object), gain_due_on: '2026-12-28', missed: true, window_due_on: '2027-01-15', window_missed: false,
  };
  await page.route('**/goals/5/checkpoints*', (route) => route.fulfill({
    json: {
      ...PLANNED_CHECKPOINTS,
      today: '2027-01-10',
      checkpoints: PLANNED_CHECKPOINTS.checkpoints.map((c, i) => (i === 3 ? { ...c, exercises: [carried] } : c)),
    },
  }));
  await page.goto('/areas/1');
  const strength = block(page, 'Lean by spring').getByTestId('cp-strength');
  await expect(strength).toContainText('1/1');
  await expect(strength.getByRole('listitem')).toHaveText(['Front squat5 d120 × 13 or 140 × 7']);
});
