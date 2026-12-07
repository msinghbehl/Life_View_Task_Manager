import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';
import { PENDING_SET, STANDING_FACTS, serveChangeSet } from './changeSetFixtures';

test('/changes lists every line with its impact, kind and reason source', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  await expect(page.getByRole('heading', { name: PENDING_SET.summary })).toBeVisible();
  await expect(page.getByTestId('cs-count')).toHaveText('4 of 4 lines selected');
  const first = page.getByTestId('cs-line-1');
  await expect(first).toContainText('Ends a 2-day streak; Best 11 unchanged.');
  await expect(first).toContainText('habit archive');
  await expect(first).toContainText('your log');
  await expect(page.getByTestId('cs-line-2')).toContainText('you said');
  await expect(page.getByTestId('cs-line-3')).toContainText('standing fact');
});

test('a line citing a Standing fact shows its date and the quote beneath the reason', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  const cited = page.getByTestId('cs-line-3');
  await expect(cited).toContainText('standing fact · Nov 12');
  await expect(cited.locator('blockquote')).toHaveText('“mine renews every ten years, the next one is 2027”');
  await expect(page.getByTestId('cs-line-2').locator('blockquote')).toHaveCount(0);
});

test('Remembered lists the live facts, collapsed and read-only', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  const remembered = page.getByTestId('cs-remembered');
  await expect(remembered).not.toHaveAttribute('open');
  await expect(page.getByText(STANDING_FACTS[0].statement)).toBeHidden();
  await remembered.getByText('Remembered').click();
  for (const fact of STANDING_FACTS) {
    await expect(remembered).toContainText(fact.statement);
    await expect(remembered).toContainText(`“${fact.quote}”`);
  }
  await expect(remembered).toContainText('you said, Oct 2');
  await expect(remembered.getByRole('button')).toHaveCount(0);
});

test('Remembered shows with nothing pending, and is absent with no facts', async ({ page }) => {
  await mockApi(page, { standingFacts: STANDING_FACTS });
  await page.goto('/changes');
  await expect(page.getByText('Nothing awaiting review.')).toBeVisible();
  await expect(page.getByTestId('cs-remembered')).toBeVisible();
  await mockApi(page);
  await page.reload();
  await expect(page.getByText('Nothing awaiting review.')).toBeVisible();
  await expect(page.getByTestId('cs-remembered')).toHaveCount(0);
});

test('deselecting a line dims it, keeps it, and updates the count', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  await page.getByRole('switch', { name: 'Include line 2' }).click();
  await expect(page.getByRole('switch', { name: 'Include line 2' })).toHaveAttribute('aria-checked', 'false');
  await expect(page.getByTestId('cs-line-2')).toHaveAttribute('data-selected', 'no');
  await expect(page.getByTestId('cs-line-2')).toBeVisible();
  await expect(page.getByTestId('cs-count')).toHaveText('3 of 4 lines selected');
});

test('Approve in Telegram posts a request and shows the sent state; a second press sends again', async ({ page }) => {
  await mockApi(page);
  const { posted } = await serveChangeSet(page);
  await page.goto('/changes');
  const approve = page.getByRole('button', { name: 'Approve in Telegram' });
  await approve.click();
  await expect(page.getByRole('status')).toHaveText('Sent to Telegram — tap ✅ there.');
  await approve.click();
  await expect.poll(() => posted).toEqual(['/change-sets/7/approval-request', '/change-sets/7/approval-request']);
});

test('Approve in Telegram is disabled with nothing selected', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page, { ...PENDING_SET, lines: PENDING_SET.lines.map((l) => ({ ...l, selected: false })) });
  await page.goto('/changes');
  await expect(page.getByRole('button', { name: 'Approve in Telegram' })).toBeDisabled();
});

test('Discard is confirmed in-page, then the screen is empty', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  await page.getByRole('button', { name: 'Discard' }).click();
  const confirm = page.getByRole('group', { name: 'Confirm discard' });
  await expect(confirm).toContainText('Nothing will be applied.');
  await confirm.getByRole('button', { name: 'Discard' }).click();
  await expect(page.getByText('Nothing awaiting review.')).toBeVisible();
});

test('the empty state', async ({ page }) => {
  await mockApi(page);
  await page.goto('/changes');
  await expect(page.getByText('Nothing awaiting review.')).toBeVisible();
});

test('the Inbox shows a pending Change set and leads to /changes', async ({ page }) => {
  await mockApi(page, { changeSet: PENDING_SET });
  await serveChangeSet(page);
  await page.goto('/inbox');
  const item = page.getByTestId('inbox-change-set');
  await expect(item).toContainText('A Change set awaits review');
  await expect(item).toContainText(`${PENDING_SET.summary} · 4 lines`);
  await expect(page.getByText('Inbox drained')).toHaveCount(0);
  await item.getByRole('link', { name: 'Review →' }).click();
  await expect(page).toHaveURL(/\/changes$/);
  await expect(page.getByTestId('cs-count')).toBeVisible();
});

test('the Inbox shows a Re-shape and offers nothing that drafts (ticket 170)', async ({ page }) => {
  const question = '"Driver\'s licence" was achieved — re-shape what served it?';
  await mockApi(page, {
    reshapes: [{ goal_id: 4, goal_name: "Driver's licence", event: 'achieved', event_date: '2026-12-06', question }],
  });
  await page.goto('/inbox');
  const item = page.getByTestId('inbox-reshapes');
  await expect(item).toContainText('Ask your agent to re-shape');
  await expect(item).toContainText(question);
  await expect(item.getByRole('button')).toHaveCount(0);
  await expect(item.getByRole('link')).toHaveCount(0);
  await expect(page.getByText('Inbox drained')).toHaveCount(0);
});

test('history lines sit apart, after the others, under Rewrites history with its sentence', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  const history = page.getByTestId('cs-history');
  await expect(history.getByRole('heading', { name: 'Rewrites history' })).toBeVisible();
  await expect(history).toContainText('These change days already closed — streaks, Best and coaching notes move.');
  await expect(history.getByTestId('cs-line-4')).toContainText('marked done: streak 4 → 9');
  for (const position of [1, 2, 3]) {
    await expect(history.getByTestId(`cs-line-${position}`)).toHaveCount(0);
  }
  const order = await page.locator('[data-testid^="cs-line-"]').evaluateAll((rows) => rows.map((r) => r.dataset.testid));
  expect(order).toEqual(['cs-line-1', 'cs-line-2', 'cs-line-3', 'cs-line-4']);
});

test('with no history line there is no Rewrites history group', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page, { ...PENDING_SET, lines: PENDING_SET.lines.filter((l) => !l.rewrites_history) });
  await page.goto('/changes');
  await expect(page.getByTestId('cs-line-1')).toBeVisible();
  await expect(page.getByTestId('cs-history')).toHaveCount(0);
});
