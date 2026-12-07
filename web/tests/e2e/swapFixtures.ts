import type { Page } from '@playwright/test';
import listBase from './fixtures/training/exercise-list.json' with { type: 'json' };
import swapBase from './fixtures/training/swap.json' with { type: 'json' };
import { DEFAULT_PROGRAM, exerciseDetail, psIdForSlot, type SlotFixture } from './trainingFixtures';

/**
 * Route mocks for the Swap exercise sheet (tickets 150, 152), layered on
 * `mockTraining` (register this after it: later routes win).
 *
 * ⚠️ A successful swap rewrites `exercise_id` on the SAME `SlotFixture`
 * objects `mockTraining` was handed, so the Session's next read serves the
 * new exercise, the way the server's `prescribed_set` row changes. Card 2
 * ("Pull day") already does Chin-Up, for the sheet's per-Card history line.
 */
const [EXERCISE_BASE] = listBase.items;

export const CATALOGUE = [
  { id: 101, name: 'Bench Press', equipment: 'barbell' },
  { id: 102, name: 'Back Squat', equipment: 'barbell' },
  { id: 105, name: 'Incline Press', equipment: 'dumbbell' },
  { id: 106, name: 'Incline Walk', equipment: 'machine' },
  { id: 107, name: 'Chin-Up', equipment: 'body only' },
];

export interface SwapCalls {
  swaps: { sessionId: number; body: Record<string, unknown> }[];
}

export interface SwapScenario {
  /** Answer every swap with this status and `detail` (a refusal). */
  refuse?: { status: number; detail: string };
  /** Exercise ids flagged "not available at my gym". */
  unavailable?: number[];
}

export async function mockSwap(
  page: Page,
  slots: SlotFixture[],
  scenario: SwapScenario = {},
): Promise<SwapCalls> {
  const calls: SwapCalls = { swaps: [] };

  await page.route(/\/exercises\?/, (route) => {
    const q = (new URL(route.request().url()).searchParams.get('q') ?? '').toLowerCase();
    const matches = CATALOGUE.filter((e) => e.name.toLowerCase().includes(q));
    return route.fulfill({
      json: {
        ...listBase,
        items: matches.map((e) => ({ ...EXERCISE_BASE, ...e, slug: `exercise-${e.id}` })),
        total: matches.length,
      },
    });
  });

  for (const e of CATALOGUE.filter((c) => c.id > 104)) {
    await page.route(`**/exercises/${e.id}`, (route) =>
      route.fulfill({ json: exerciseDetail(e.id, { name: e.name, equipment: e.equipment }) }),
    );
  }

  await page.route('**/exercises/unavailable', (route) =>
    route.fulfill({
      json: (scenario.unavailable ?? []).map((id) => ({
        exercise_id: id,
        name: CATALOGUE.find((e) => e.id === id)?.name ?? `Exercise ${id}`,
        equipment: null,
        noted_on: '2026-11-01',
        note: null,
      })),
    }),
  );

  await page.route(`**/programs/${DEFAULT_PROGRAM.id}`, (route) =>
    route.fulfill({
      json: {
        ...DEFAULT_PROGRAM,
        cards: [
          { id: 1, program_id: DEFAULT_PROGRAM.id, name: 'Push day', position: 0, deleted: false, slots },
          {
            id: 2,
            program_id: DEFAULT_PROGRAM.id,
            name: 'Pull day',
            position: 1,
            deleted: false,
            slots: [{ ...slots[0], id: 21, card_id: 2, exercise_id: 107 }],
          },
        ],
      },
    }),
  );

  await page.route('**/sessions/*/swap', (route) => {
    const sessionId = Number(route.request().url().split('/').at(-2));
    const body = route.request().postDataJSON() as Record<string, unknown>;
    calls.swaps.push({ sessionId, body });
    if (Object.keys(body).sort().join() !== 'exercise_id,for_good,prescribed_set_id') {
      return route.fulfill({ status: 422, json: { detail: 'bad keys' } });
    }
    if (typeof body.for_good !== 'boolean') {
      return route.fulfill({ status: 400, json: { detail: 'for_good must be true or false' } });
    }
    if (scenario.refuse) {
      return route.fulfill({ status: scenario.refuse.status, json: { detail: scenario.refuse.detail } });
    }
    const slot = slots.find((s) => psIdForSlot(s.id) === body.prescribed_set_id);
    if (slot == null) return route.fulfill({ status: 400, json: { detail: 'no such prescribed set' } });
    // Only `exercise_id`, whatever the scope: this mock serves the Session's
    // prescribed set off the Slot, so a just-this-session swap has to move the
    // Slot fixture too for the Session's next read to show it. The answer is
    // still the server's: `slot_id` is null when no Slot changed.
    slot.exercise_id = body.exercise_id as number;
    return route.fulfill({
      json: {
        ...swapBase,
        slot_id: body.for_good ? slot.id : null,
        prescribed_set_id: body.prescribed_set_id,
        exercise_id: slot.exercise_id,
      },
    });
  });

  return calls;
}
