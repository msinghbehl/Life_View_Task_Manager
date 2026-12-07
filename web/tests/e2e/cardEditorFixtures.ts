import type { Page } from '@playwright/test';
import listBase from './fixtures/training/exercise-list.json' with { type: 'json' };
import nextBase from './fixtures/training/program-next.json' with { type: 'json' };
import { DEFAULT_PROGRAM } from './trainingFixtures';
import { CARDIO_CATALOGUE } from './cardioFixtures';

/**
 * Route mocks for `/train/program` (ticket 153). The state is server-shaped
 * and mutable: a PATCH, POST, DELETE or reorder changes what the next
 * `GET /programs/{id}/next` serves, so "the page shows what the server now
 * has" cannot pass on a stale snapshot. Every Slot spreads
 * `fixtures/training/program-next.json`'s base, the shape
 * `tests/test_web_training_fixture_shapes.py` holds equal to the real route.
 */
const [{ slots: [SLOT_BASE] }] = nextBase.cards;
const [EXERCISE_BASE] = listBase.items;
const [CARDIO_SLOT_BASE] = nextBase.cards[0].cardio_slots;

type Slot = typeof SLOT_BASE;
export type CardioSlotFixture = (typeof nextBase.cards)[number]['cardio_slots'][number];

const slot = (id: number, cardId: number, exerciseId: number, name: string, rest: Partial<Slot>): Slot => ({
  ...SLOT_BASE,
  id,
  card_id: cardId,
  exercise_id: exerciseId,
  exercise_name: name,
  ...rest,
});

export function defaultCards() {
  return [
    {
      id: 1,
      name: 'Full Body A',
      position: 0,
      cardio_slots: [] as CardioSlotFixture[],
      slots: [
        slot(11, 1, 201, 'Goblet Squat', { position: 0, target_sets: 3, rep_lo: 8, rep_hi: 10, load: 300 }),
        slot(12, 1, 202, 'Plank', { position: 1, target_sets: 3, rep_lo: 30, rep_hi: 60, load: 0, bodyweight: true, timed: true }),
      ],
    },
    {
      id: 2,
      name: 'Full Body B',
      position: 1,
      cardio_slots: [] as CardioSlotFixture[],
      slots: [
        slot(21, 2, 211, 'Leg Press', { position: 0, target_sets: 3, rep_lo: 8, rep_hi: 10, load: 2200 }),
        slot(22, 2, 212, 'Dumbbell Bicep Curl', { position: 1, target_sets: 2, rep_lo: 12, rep_hi: 15, load: 250 }),
        slot(23, 2, 213, 'Pullups', { position: 2, target_sets: 2, rep_lo: 6, rep_hi: 10, load: 0, bodyweight: true }),
        slot(24, 2, 214, 'Cable Crunch', { position: 3, target_sets: 3, rep_lo: 12, rep_hi: 15, load: 0 }),
      ],
    },
    {
      id: 3,
      name: 'Full Body C',
      position: 2,
      cardio_slots: [] as CardioSlotFixture[],
      slots: [slot(31, 3, 221, 'Hack Squat', { position: 0, target_sets: 3, rep_lo: 8, rep_hi: 10, load: 900 })],
    },
  ];
}

export const CATALOGUE = [
  { id: 211, name: 'Leg Press', equipment: 'machine', timed: false },
  { id: 212, name: 'Dumbbell Bicep Curl', equipment: 'dumbbell', timed: false },
  { id: 231, name: 'Hammer Curl', equipment: 'dumbbell', timed: false },
  { id: 232, name: 'Side Bridge', equipment: 'body only', timed: true },
  { id: 233, name: 'Chin-Up', equipment: 'body only', timed: false },
];

export interface CardEditorCalls {
  edits: { slotId: number; body: Record<string, unknown> }[];
  adds: { cardId: number; body: Record<string, unknown> }[];
  removes: number[];
  orders: { cardId: number; body: Record<string, unknown> }[];
  /** Ticket 176: cardio Slot writes and add-your-own Exercises. */
  cardioAdds: { cardId: number; body: Record<string, unknown> }[];
  cardioEdits: { slotId: number; body: Record<string, unknown> }[];
  ownExercises: Record<string, unknown>[];
}

export interface CardEditorScenario {
  sessionOpen?: boolean;
  /** Answer every PATCH and POST with this status and `detail`. */
  refuse?: { status: number; detail: string };
}

export async function mockCardEditor(page: Page, scenario: CardEditorScenario = {}): Promise<CardEditorCalls> {
  const cards = defaultCards();
  const calls: CardEditorCalls = { edits: [], adds: [], removes: [], orders: [], cardioAdds: [], cardioEdits: [], ownExercises: [] };
  const all = () => cards.flatMap((c) => c.slots);
  let nextId = 900;

  await page.route('**/programs', (route) => route.fulfill({ json: [DEFAULT_PROGRAM] }));
  await page.route('**/exercises/unavailable', (route) => route.fulfill({ json: [] }));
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

  await page.route(`**/programs/${DEFAULT_PROGRAM.id}/next`, (route) =>
    route.fulfill({ json: { ...nextBase, program_id: DEFAULT_PROGRAM.id, session_open: !!scenario.sessionOpen, cards } }),
  );

  await page.route(/\/slots\/\d+$/, (route) => {
    const slotId = Number(route.request().url().split('/').at(-1));
    const target = all().find((s) => s.id === slotId);
    const card = cards.find((c) => c.id === target?.card_id);
    if (target == null || card == null) return route.fulfill({ status: 404, json: { detail: 'no such slot' } });
    if (route.request().method() === 'DELETE') {
      calls.removes.push(slotId);
      if (card.slots.length + card.cardio_slots.length === 1) return route.fulfill({ status: 409, json: { detail: 'the last one' } });
      card.slots = card.slots.filter((s) => s.id !== slotId);
      return route.fulfill({ status: 204, body: '' });
    }
    const body = route.request().postDataJSON() as Record<string, unknown>;
    calls.edits.push({ slotId, body });
    if (scenario.refuse) return route.fulfill({ status: scenario.refuse.status, json: { detail: scenario.refuse.detail } });
    const picked = CATALOGUE.find((e) => e.id === body.exercise_id);
    // A prescription write re-seeds: the next Session opens at what was sent,
    // and a field left out falls back to the Slot's stored seed, which this
    // mock models as 0 for the load (every seeded Slot's is).
    Object.assign(target, {
      target_sets: body.target_sets ?? target.target_sets,
      rep_lo: body.rep_lo ?? target.rep_lo,
      rep_hi: body.rep_hi ?? target.rep_hi,
      load: body.load ?? 0,
      ...(picked ? { exercise_id: picked.id, exercise_name: picked.name, timed: picked.timed } : {}),
    });
    return route.fulfill({ json: { ok: true } });
  });

  await page.route(/\/cards\/\d+\/slots$/, (route) => {
    const cardId = Number(route.request().url().split('/').at(-2));
    const body = route.request().postDataJSON() as Record<string, unknown>;
    calls.adds.push({ cardId, body });
    if (scenario.refuse) return route.fulfill({ status: scenario.refuse.status, json: { detail: scenario.refuse.detail } });
    const card = cards.find((c) => c.id === cardId);
    const picked = CATALOGUE.find((e) => e.id === body.exercise_id);
    if (card == null || picked == null) return route.fulfill({ status: 400, json: { detail: 'bad add' } });
    const id = nextId++;
    card.slots = [
      ...card.slots,
      slot(id, cardId, picked.id, picked.name, {
        position: card.slots.length,
        target_sets: body.target_sets as number,
        rep_lo: body.rep_lo as number,
        rep_hi: body.rep_hi as number,
        load: body.load as number,
        timed: picked.timed,
      }),
    ];
    return route.fulfill({ status: 201, json: { id } });
  });

  await page.route(/\/cards\/\d+\/slots\/order$/, (route) => {
    const cardId = Number(route.request().url().split('/').at(-3));
    const body = route.request().postDataJSON() as { slot_ids: number[] };
    calls.orders.push({ cardId, body });
    const card = cards.find((c) => c.id === cardId);
    if (card == null) return route.fulfill({ status: 404, json: { detail: 'no such card' } });
    card.slots = body.slot_ids.map((id, position) => ({ ...card.slots.find((s) => s.id === id)!, position }));
    return route.fulfill({ json: { ok: true } });
  });

  await mockCardioSlots(page, cards, calls);
  return calls;
}

/** Ticket 176: the cardio picker, Add your own, and the cardio Slot writes. */
async function mockCardioSlots(page: Page, cards: ReturnType<typeof defaultCards>, calls: CardEditorCalls) {
  const catalogue = [...CARDIO_CATALOGUE];
  let nextId = 950;
  await page.route('**/equipment', (route) =>
    route.fulfill({ json: ['machine', 'body only'].map((equipment) => ({ equipment, available: true })) }),
  );
  await page.route(/\/exercises\?.*kind=cardio/, (route) => {
    const q = (new URL(route.request().url()).searchParams.get('q') ?? '').toLowerCase();
    const items = catalogue
      .filter((e) => e.name.toLowerCase().includes(q))
      .map((e) => ({ ...EXERCISE_BASE, ...e, slug: `cardio-${e.id}`, force: null, mechanic: null, timed: false }));
    return route.fulfill({ json: { ...listBase, items, total: items.length } });
  });
  await page.route('**/exercises/cardio', (route) => {
    const body = route.request().postDataJSON() as { name: string; equipment: string | null };
    calls.ownExercises.push(body);
    const id = nextId++;
    catalogue.push({ id, name: body.name, equipment: body.equipment ?? 'none' });
    return route.fulfill({ status: 201, json: { id } });
  });
  await page.route(/\/cards\/\d+\/cardio-slots$/, (route) => {
    const cardId = Number(route.request().url().split('/').at(-2));
    const body = route.request().postDataJSON() as Record<string, unknown>;
    calls.cardioAdds.push({ cardId, body });
    const card = cards.find((c) => c.id === cardId);
    const picked = catalogue.find((e) => e.id === body.exercise_id);
    if (card == null || picked == null) return route.fulfill({ status: 400, json: { detail: 'bad add' } });
    const id = nextId++;
    card.cardio_slots = [
      ...card.cardio_slots,
      { ...CARDIO_SLOT_BASE, id, card_id: cardId, exercise_id: picked.id, exercise_name: picked.name,
        position: card.cardio_slots.length, min_lo: body.min_lo as number, min_hi: body.min_hi as number,
        zone: body.zone as number, increment: body.increment as number, notes: body.notes as string },
    ];
    return route.fulfill({ status: 201, json: { id } });
  });
  await page.route(/\/cardio-slots\/\d+$/, (route) => {
    const slotId = Number(route.request().url().split('/').at(-1));
    const card = cards.find((c) => c.cardio_slots.some((s) => s.id === slotId));
    if (card == null) return route.fulfill({ status: 404, json: { detail: 'no such cardio slot' } });
    if (route.request().method() === 'DELETE') {
      if (card.slots.length + card.cardio_slots.length === 1) return route.fulfill({ status: 409, json: { detail: 'the last one' } });
      card.cardio_slots = card.cardio_slots.filter((s) => s.id !== slotId);
      return route.fulfill({ status: 204, body: '' });
    }
    const body = route.request().postDataJSON() as Record<string, unknown>;
    calls.cardioEdits.push({ slotId, body });
    card.cardio_slots = card.cardio_slots.map((s) => (s.id === slotId ? { ...s, ...body } : s));
    return route.fulfill({ json: { ok: true } });
  });
}
