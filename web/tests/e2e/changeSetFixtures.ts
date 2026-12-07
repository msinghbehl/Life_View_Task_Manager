import type { Page } from '@playwright/test';

/** The live Standing facts as `GET /change-sets/standing-facts` returns them (ticket 169). */
export const STANDING_FACTS = [
  {
    id: 1, statement: 'prefers the bike to running',
    quote: 'I hate running, keep cardio on the bike', said_on: '2026-10-02',
  },
  {
    id: 2, statement: 'driving licence renews every ten years',
    quote: 'mine renews every ten years, the next one is 2027', said_on: '2026-11-12',
  },
];

/** A pending Change set as `GET /change-sets/pending` returns it (ticket 167). */
export const PENDING_SET = {
  id: 7,
  summary: 'Make room for driving practice',
  created_at: '2026-12-06T18:00:00.000Z',
  approval_requested: false,
  lines: [
    {
      position: 1, kind: 'habit_archive', reason_source: 'log', selected: true, rewrites_history: false,
      reason: 'Kept 8 of the last 30 days.',
      shown_impact: 'Ends a 2-day streak; Best 11 unchanged.',
      cited_fact: null as (typeof STANDING_FACTS)[number] | null,
    },
    {
      position: 2, kind: 'habit_create', reason_source: 'chat', selected: true, rewrites_history: false,
      reason: 'You said the test is in March and you want three sessions a week.',
      shown_impact: 'New Habit "Driving practice" in Personal, from 2026-12-07.\nPermanent: 3×/week.',
      cited_fact: null,
    },
    {
      position: 3, kind: 'task_create', reason_source: 'standing_fact', selected: true, rewrites_history: false,
      reason: 'Your licence renews every ten years.',
      shown_impact: 'New Task "Book the driving test" in Personal.',
      cited_fact: STANDING_FACTS[1],
    },
    {
      position: 4, kind: 'habit_backfill', reason_source: 'chat', selected: true, rewrites_history: true,
      reason: 'You said you practised on Tuesday and forgot to log it.',
      shown_impact: 'Tue 2026-12-01 marked done: streak 4 → 9, Best 11 unchanged; re-folds November\'s coaching note.',
      cited_fact: null,
    },
  ],
};

/** Serves the set statefully: PUT deselects, POST requests approval, as the server does. */
export async function serveChangeSet(page: Page, initial = PENDING_SET, facts = STANDING_FACTS) {
  let current: typeof PENDING_SET | null = structuredClone(initial);
  const posted: string[] = [];
  await page.route('**/change-sets/**', async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path.endsWith('/standing-facts')) return route.fulfill({ json: facts });
    if (path.endsWith('/reshapes')) return route.fulfill({ json: [] });
    const select = path.match(/\/lines\/(\d+)\/selected$/);
    if (select && current) {
      const { selected } = req.postDataJSON() as { selected: boolean };
      current = {
        ...current,
        approval_requested: false,
        lines: current.lines.map((l) => (l.position === Number(select[1]) ? { ...l, selected } : l)),
      };
      return route.fulfill({ json: current });
    }
    if (path.endsWith('/approval-request')) {
      posted.push(path);
      if (current) current = { ...current, approval_requested: true };
      return route.fulfill({ status: 202, json: { request_id: posted.length } });
    }
    if (path.endsWith('/discard')) {
      current = null;
      return route.fulfill({ json: { ok: true } });
    }
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(current) });
  });
  return { posted };
}
