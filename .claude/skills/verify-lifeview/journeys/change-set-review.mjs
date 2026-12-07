// Ticket 167: a pending Change set shows in the Inbox, /changes reviews it, a line is deselected,
// and "Approve in Telegram" records one approval request whose fingerprint is exactly the
// remaining selection. The ✅ the bot would send is then answered from Python on the scratch DB
// (no bot runs here), and only the selected lines apply.
//
//   node .claude/skills/verify-lifeview/journeys/change-set-review.mjs
//   LV_DEVICE='iPhone SE' LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/change-set-review.mjs
import { createHash } from 'node:crypto';
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';
const tag = Date.now() % 100000;
const summary = `Make room for driving ${tag}`;
const bodies = [`Book the driving test ${tag}`, `Renew licence ${tag}`];

const fingerprint = (lines) =>
  createHash('sha256').update(JSON.stringify(lines.map((l) => [l.position, l.shown_impact]))).digest('hex');

await journey(`change-set-review-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  const [{ id: area }] = db(`SELECT id FROM area WHERE label = 'Personal'`);
  const line = (kind, payload, reason, reason_source) => ({ kind, payload, reason, reason_source });
  seed('change_sets.py', 'propose', JSON.stringify({
    summary,
    lines: [
      line('task_create', { area_id: area, body: bodies[0] }, 'You said the test is in March.', 'chat'),
      line('habit_create', { area_id: area, name: `Driving practice ${tag}`, schedule_kind: 'weekday_set', weekdays: [1, 3, 5] },
        'Three sessions a week, you said.', 'chat'),
      line('task_create', { area_id: area, body: bodies[1] }, 'Your licence renews every ten years.', 'standing_fact'),
    ],
  }));
  const [{ id: setId }] = db(`SELECT id FROM change_set WHERE status = 'pending'`);

  await page.goto('/inbox');
  const item = page.getByTestId('inbox-change-set');
  await expect(item).toContainText(`${summary} · 3 lines`);
  await step('inbox-item');
  await item.getByRole('link', { name: 'Review →' }).click();
  await expect(page).toHaveURL(/\/changes$/);
  await expect(page.getByTestId('cs-count')).toHaveText('3 of 3 lines selected');
  await step('review-all-selected');

  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/change-sets/${setId}/lines/2/selected`) && r.status() === 200),
    page.getByRole('switch', { name: 'Include line 2' }).click(),
  ]);
  await expect(page.getByTestId('cs-count')).toHaveText('2 of 3 lines selected');
  await expect(page.getByTestId('cs-line-2')).toHaveAttribute('data-selected', 'no');
  await step('line-2-deselected');

  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/change-sets/${setId}/approval-request`) && r.status() === 202),
    page.getByRole('button', { name: 'Approve in Telegram' }).click(),
  ]);
  await expect(page.getByRole('status')).toHaveText('Sent to Telegram — tap ✅ there.');
  await step('sent-to-telegram');

  const requests = db(`SELECT id, fingerprint, sent_at, answered_at FROM change_set_approval_request WHERE change_set_id = ${setId}`);
  const selected = db(`SELECT position, shown_impact FROM change_set_line
    WHERE change_set_id = ${setId} AND deselected = 0 ORDER BY position`);
  if (requests.length !== 1 || requests[0].fingerprint !== fingerprint(selected) || requests[0].answered_at !== null) {
    throw new Error(`approval request: ${JSON.stringify({ requests, selected })}`);
  }
  if (db(`SELECT COUNT(*) AS n FROM item WHERE body IN ('${bodies[0]}', '${bodies[1]}')`)[0].n !== 0) {
    throw new Error('the web request applied something');
  }

  const reply = seed('change_sets.py', 'answer', String(requests[0].id), 'approve');
  if (!reply.includes('Applied 2 lines.')) throw new Error(`answer: ${reply}`);
  const tasks = db(`SELECT body, source FROM item WHERE body IN ('${bodies[0]}', '${bodies[1]}') ORDER BY body`);
  const habits = db(`SELECT id FROM habit WHERE name = 'Driving practice ${tag}'`);
  const [set] = db(`SELECT status FROM change_set WHERE id = ${setId}`);
  if (tasks.length !== 2 || tasks.some((t) => t.source !== 'bot') || habits.length !== 0 || set.status !== 'applied') {
    throw new Error(`after approve: ${JSON.stringify({ tasks, habits, set })}`);
  }

  await page.reload();
  await expect(page.getByText('Nothing awaiting review.')).toBeVisible();
  await step('after-approve-empty');
}, { device, colorScheme: scheme });
