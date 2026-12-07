import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';
import { PENDING_SET, serveChangeSet } from './changeSetFixtures';

test('/changes lists every line with its impact, kind and reason source', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  await expect(page.getByRole('heading', { name: PENDING_SET.summary })).toBeVisible();
  await expect(page.getByTestId('cs-count')).toHaveText('3 of 3 lines selected');
  const first = page.getByTestId('cs-line-1');
  await expect(first).toContainText('Ends a 2-day streak; Best 11 unchanged.');
  await expect(first).toContainText('habit archive');
  await expect(first).toContainText('your log');
  await expect(page.getByTestId('cs-line-2')).toContainText('you said');
  await expect(page.getByTestId('cs-line-3')).toContainText('standing fact');
});

test('deselecting a line dims it, keeps it, and updates the count', async ({ page }) => {
  await mockApi(page);
  await serveChangeSet(page);
  await page.goto('/changes');
  await page.getByRole('switch', { name: 'Include line 2' }).click();
  await expect(page.getByRole('switch', { name: 'Include line 2' })).toHaveAttribute('aria-checked', 'false');
  await expect(page.getByTestId('cs-line-2')).toHaveAttribute('data-selected', 'no');
  await expect(page.getByTestId('cs-line-2')).toBeVisible();
  await expect(page.getByTestId('cs-count')).toHaveText('2 of 3 lines selected');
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
  await expect(item).toContainText(`${PENDING_SET.summary} · 3 lines`);
  await expect(page.getByText('Inbox drained')).toHaveCount(0);
  await item.getByRole('link', { name: 'Review →' }).click();
  await expect(page).toHaveURL(/\/changes$/);
  await expect(page.getByTestId('cs-count')).toBeVisible();
});
