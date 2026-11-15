import type { Page } from '@playwright/test';

/**
 * Route mocks for `/block-review` (ticket 113), kept separate from
 * `trainingFixtures.ts`'s `mockTraining` -- that file mocks `/train`'s
 * own Session routes, none of which this page touches.
 */

export interface BlockReviewScenario {
  due?: boolean;
  gateOk?: boolean;
  shortfalls?: string[];
  /** What `POST .../generate` returns once tapped. */
  generateStatus?: 'not_due' | 'refused' | 'generated';
  note?: string;
  diff?: unknown[];
  applyWritten?: number;
}

const DEFAULT_SHORTFALLS = ['22 of 28 days of weigh-ins', '0 of 21 days with calories logged', '0 of 8 sessions'];

export async function mockBlockReview(page: Page, scenario: BlockReviewScenario = {}) {
  const due = scenario.due ?? false;
  const gateOk = scenario.gateOk ?? false;
  const shortfalls = scenario.shortfalls ?? DEFAULT_SHORTFALLS;

  await page.route('**/block-review', (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    return route.fulfill({
      json: {
        program_id: 1,
        block: { id: 5, started_on: '2026-01-05', ended_on: null },
        due,
        gate: {
          ok: gateOk,
          shortfalls: gateOk ? [] : shortfalls,
          message: gateOk ? null : `not enough data yet: ${shortfalls.join(', ')}`,
        },
        note: null,
      },
    });
  });

  await page.route('**/block-review/generate', (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    const status = scenario.generateStatus ?? (gateOk && due ? 'generated' : 'not_due');
    return route.fulfill({
      json: {
        status,
        block_id: status === 'generated' ? 5 : null,
        shortfalls: status === 'refused' ? shortfalls : [],
        message: status === 'refused' ? `not enough data yet: ${shortfalls.join(', ')}` : null,
        note: status === 'generated' ? scenario.note ?? 'Solid block overall — bench earned a 10 lb jump.' : null,
        diff:
          status === 'generated'
            ? scenario.diff ?? [
                {
                  slot_id: 11,
                  card_id: 1,
                  card_name: 'Push day',
                  exercise_id: 101,
                  exercise_name: 'Bench Press',
                  timed: false,
                  status: 'progress',
                  applicable: true,
                  current: { load: 1350, rep_lo: 8, rep_hi: 10 },
                  next: { load: 1450, rep_lo: 8, rep_hi: 10 },
                  summary: 'Hit 3×10 at RIR 3 — ready for the next jump.',
                },
              ]
            : [],
      },
    });
  });

  await page.route('**/block-review/apply', (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    return route.fulfill({ json: { ok: true, written: scenario.applyWritten ?? 1 } });
  });
}
