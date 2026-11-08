import type { Page } from '@playwright/test';

/**
 * Route mocks for `/train` (ticket 107d), kept separate from
 * `fixtures.ts`'s `mockApi` rather than folded into it -- no other page
 * touches the training routes, and `mockApi` is already imported by
 * every spec in this suite.
 *
 * ⚠️ `mockTraining` keeps real server-shaped state (which sets have been
 * logged, which RIR was set) rather than returning one static JSON blob
 * for every `GET /sessions/today` call -- a log/refetch round trip that
 * always reread the pre-log snapshot would make every "does the UI
 * reflect what the server now has" assertion pass for the wrong reason.
 */

export const DEFAULT_PROGRAM = {
  id: 1,
  area_id: 1,
  habit_id: 1,
  name: 'Push/Pull/Legs',
  active: true,
  deleted: false,
};

const EXERCISE_NAMES: Record<number, string> = {
  101: 'Bench Press',
  102: 'Back Squat',
  103: 'Barbell Row',
  104: 'Lateral Raise',
};

/** Server-computed warm-up ramps (ticket 131), precomputed per exercise:
 * 1350 and 1850 at the default step (barbell, 5 lb) round down to these. */
const WARMUPS_BY_EXERCISE: Record<number, { load: number; reps: number }[]> = {
  101: [
    { load: 650, reps: 8 },
    { load: 1000, reps: 4 },
  ],
  102: [
    { load: 900, reps: 8 },
    { load: 1350, reps: 4 },
  ],
  104: [],
};

function exerciseDetail(id: number) {
  return {
    id,
    slug: `exercise-${id}`,
    name: EXERCISE_NAMES[id] ?? `Exercise ${id}`,
    force: 'push',
    mechanic: id === 104 ? 'isolation' : 'compound',
    equipment: id === 104 ? 'dumbbell' : 'barbell',
    level: 'intermediate',
    cues: ['Brace your core.', 'Keep a neutral spine.'],
    images: [],
    demo_url: null,
    muscles: [
      { muscle: 'chest', role: 'primary' },
      { muscle: 'triceps', role: 'secondary' },
    ],
    deleted: false,
  };
}

export const DEFAULT_SLOTS = [
  { id: 11, card_id: 1, exercise_id: 101, position: 0, target_sets: 3, rep_lo: 8, rep_hi: 10, load: 1350, deleted: false },
  { id: 12, card_id: 1, exercise_id: 102, position: 1, target_sets: 3, rep_lo: 5, rep_hi: 8, load: 1850, deleted: false },
];

export const DEFAULT_PREVIEW = {
  status: 'preview' as const,
  card: { id: 1, name: 'Push day', position: 0 },
  slots: DEFAULT_SLOTS,
};

/** `1000 + slot.id` everywhere a test needs to name a `prescribed_set`
 * id directly (e.g. seeding `initialLogged`). */
export const psIdForSlot = (slotId: number) => 1000 + slotId;

interface LoggedEntry {
  reps: number;
  load: number;
}

export interface TrainingScenario {
  programs?: unknown[];
  /** Start the mock already mid-Session instead of at the preview. */
  openSessionId?: number;
  /** Override the Card's own Slots (default `DEFAULT_SLOTS`) -- ticket
   * 112b's ramp-in specs need a Slot seeded at `load: 0` (unknown)
   * alongside the two ordinary ones, without disturbing every existing
   * spec that never passes this and still gets `DEFAULT_SLOTS` exactly
   * as before. */
  slots?: typeof DEFAULT_SLOTS;
  /** Seed logged sets by `prescribed_set_id` (see `psIdForSlot`), as if
   * logged before the page loaded. */
  initialLogged?: Record<number, LoggedEntry[]>;
  initialRir?: Record<number, 0 | 1 | 3>;
  logSetStatus?: number;
  /** Artificial network delay before `POST .../sets` resolves, so a test
   * can assert the UI already moved optimistically before the write
   * actually lands. */
  logSetDelayMs?: number;
  rirStatus?: number;
  finishStatus?: number;
}

export async function mockTraining(page: Page, scenario: TrainingScenario = {}) {
  let sessionId: number | null = scenario.openSessionId ?? null;
  const slots = scenario.slots ?? DEFAULT_SLOTS;
  const loggedByPrescribed: Record<number, LoggedEntry[]> = structuredClone(
    scenario.initialLogged ?? {},
  );
  const rirByPrescribed: Record<number, 0 | 1 | 3> = { ...(scenario.initialRir ?? {}) };
  let nextLoggedId = 9001;

  function prescribedSetFromSlot(slot: (typeof DEFAULT_SLOTS)[number]) {
    return {
      id: psIdForSlot(slot.id),
      session_id: sessionId,
      exercise_id: slot.exercise_id,
      position: slot.position,
      target_sets: slot.target_sets,
      rep_lo: slot.rep_lo,
      rep_hi: slot.rep_hi,
      load: slot.load,
    };
  }

  function warmupsFor(slot: (typeof DEFAULT_SLOTS)[number]) {
    return slot.load === 0 ? [] : (WARMUPS_BY_EXERCISE[slot.exercise_id] ?? []);
  }

  function currentOpenDetail() {
    const exercises = slots.map((slot) => {
      const prescribed = prescribedSetFromSlot(slot);
      const logged = (loggedByPrescribed[prescribed.id] ?? []).map((s, i) => ({
        id: 5000 + prescribed.id * 10 + i,
        session_id: sessionId,
        prescribed_set_id: prescribed.id,
        set_no: i + 1,
        reps: s.reps,
        load: s.load,
        source: 'web',
        voided_at: null,
      }));
      return {
        prescribed_set: prescribed,
        logged_sets: logged,
        rir: rirByPrescribed[prescribed.id] ?? null,
        warmups: warmupsFor(slot),
      };
    });
    return {
      status: 'open' as const,
      session: {
        session: {
          id: sessionId,
          program_id: DEFAULT_PROGRAM.id,
          card_id: 1,
          occurred_on: '2026-09-30',
          opened_at: '2026-09-30T18:00:00.000Z',
          finished_at: null,
          source: 'web',
          deleted_at: null,
        },
        exercises,
        prescribed_sets: exercises.reduce((n, e) => n + e.prescribed_set.target_sets, 0),
        logged_sets: exercises.reduce((n, e) => n + e.logged_sets.length, 0),
      },
    };
  }

  await page.route('**/programs', (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    return route.fulfill({ json: scenario.programs ?? [DEFAULT_PROGRAM] });
  });

  await page.route('**/sessions/today*', (route) =>
    route.fulfill({
      json:
        sessionId != null
          ? currentOpenDetail()
          : { status: 'preview' as const, card: DEFAULT_PREVIEW.card, slots },
    }),
  );

  await page.route('**/sessions', (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    sessionId = scenario.openSessionId ?? 501;
    return route.fulfill({ json: { id: sessionId } });
  });

  await page.route('**/sessions/*/sets', async (route) => {
    if (scenario.logSetDelayMs) await new Promise((r) => setTimeout(r, scenario.logSetDelayMs));
    if (scenario.logSetStatus && scenario.logSetStatus >= 400) {
      return route.fulfill({ status: scenario.logSetStatus, body: 'rejected' });
    }
    const body = route.request().postDataJSON() as { prescribed_set_id: number; reps: number; load: number };
    loggedByPrescribed[body.prescribed_set_id] = [
      ...(loggedByPrescribed[body.prescribed_set_id] ?? []),
      { reps: body.reps, load: body.load },
    ];
    nextLoggedId += 1;
    return route.fulfill({ status: 201, json: { id: nextLoggedId } });
  });

  await page.route('**/sessions/*/rir', (route) => {
    if (scenario.rirStatus && scenario.rirStatus >= 400) {
      return route.fulfill({ status: scenario.rirStatus, body: 'rejected' });
    }
    const body = route.request().postDataJSON() as { prescribed_set_id: number; rir: 0 | 1 | 3 };
    rirByPrescribed[body.prescribed_set_id] = body.rir;
    return route.fulfill({ json: { ok: true } });
  });

  await page.route('**/sessions/*/finish', (route) => {
    if (scenario.finishStatus && scenario.finishStatus >= 400) {
      return route.fulfill({ status: scenario.finishStatus, body: 'rejected' });
    }
    return route.fulfill({ json: { ok: true } });
  });

  await page.route('**/exercises/*', (route) => {
    const last = route.request().url().split('/').pop() ?? '';
    // Ticket 123: `/train` now also reads `GET /exercises/unavailable` (a
    // list, not a detail). Default: nothing flagged. `mockAvailability`
    // (availabilityFixtures.ts), registered later, overrides this.
    if (last === 'unavailable') return route.fulfill({ json: [] });
    return route.fulfill({ json: exerciseDetail(Number(last)) });
  });
}
