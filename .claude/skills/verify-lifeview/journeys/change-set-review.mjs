// Ticket 167: a pending Change set shows in the Inbox, /changes reviews it, a line is deselected,
// and "Approve in Telegram" records one approval request whose fingerprint is exactly the
// remaining selection. The ✅ the bot would send is then answered from Python on the scratch DB
// (no bot runs here), and only the selected lines apply.
// Ticket 169: a Standing fact is first remembered through the same review-and-✅ path, and the
// set's third line cites it: its tag carries the fact's date, its quote shows, and Remembered lists it.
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
const fact = { statement: `licence renews every ten years ${tag}`, quote: `mine renews every ten years ${tag}` };

const fingerprint = (lines) =>
  createHash('sha256').update(JSON.stringify(lines.map((l) => [l.position, l.shown_impact]))).digest('hex');

await journey(`change-set-review-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  const [{ id: area }] = db(`SELECT id FROM area WHERE label = 'Personal'`);
  const line = (kind, payload, reason, reason_source, reason_fact_id = null) =>
    ({ kind, payload, reason, reason_source, reason_fact_id });

  const [{ said_on }] = db(`SELECT date('now', '-1 day') AS said_on`);
  seed('change_sets.py', 'propose', JSON.stringify({
    summary: `Remember the licence ${tag}`,
    lines: [line('standing_fact_add', { ...fact, said_on }, 'You said so.', 'chat')],
  }));
  const [{ id: factSetId }] = db(`SELECT id FROM change_set WHERE status = 'pending'`);
  await page.goto('/changes');
  await expect(page.getByTestId('cs-line-1')).toContainText(`Remember: "${fact.statement}"`);
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/change-sets/${factSetId}/approval-request`) && r.status() === 202),
    page.getByRole('button', { name: 'Approve in Telegram' }).click(),
  ]);
  const [factRequest] = db(`SELECT id FROM change_set_approval_request WHERE change_set_id = ${factSetId}`);
  const remembered = seed('change_sets.py', 'answer', String(factRequest.id), 'approve');
  if (!remembered.includes('Applied 1 line.')) throw new Error(`remember: ${remembered}`);
  const facts = db(`SELECT f.id, f.added_by_line_id, l.change_set_id FROM standing_fact_live f
    JOIN change_set_line l ON l.id = f.added_by_line_id WHERE f.statement = '${fact.statement}'`);
  if (facts.length !== 1 || facts[0].change_set_id !== factSetId) throw new Error(`fact: ${JSON.stringify(facts)}`);
  const factId = facts[0].id;

  seed('change_sets.py', 'propose', JSON.stringify({
    summary,
    lines: [
      line('task_create', { area_id: area, body: bodies[0] }, 'You said the test is in March.', 'chat'),
      line('habit_create', { area_id: area, name: `Driving practice ${tag}`, schedule_kind: 'weekday_set', weekdays: [1, 3, 5] },
        'Three sessions a week, you said.', 'chat'),
      line('task_create', { area_id: area, body: bodies[1] }, 'Your licence renews every ten years.', 'standing_fact', factId),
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
  const saidOn = new Date(`${said_on}T00:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  await expect(page.getByTestId('cs-line-3')).toContainText(`standing fact · ${saidOn}`);
  await expect(page.getByTestId('cs-line-3').locator('blockquote')).toHaveText(`“${fact.quote}”`);
  await page.getByTestId('cs-remembered').getByText('Remembered').click();
  await expect(page.getByTestId('cs-remembered')).toContainText(fact.statement);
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
