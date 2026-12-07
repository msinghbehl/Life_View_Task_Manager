import type { Page } from '@playwright/test';
import type { FinishGain } from '../../src/lib/trainingApi';
import type { CardioGain, CardioVerdict } from '../../src/lib/cardioApi';
import { cardioMock, type CardioMock } from './cardioFixtures';
import exerciseBase from './fixtures/training/exercise-detail.json' with { type: 'json' };
import sessionBase from './fixtures/training/session-detail.json' with { type: 'json' };
import previewBase from './fixtures/training/today-preview.json' with { type: 'json' };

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
 *
 * ⚠️ Every payload is built by spreading a base from `fixtures/training/*.json`,
 * the shapes `tests/test_web_training_fixture_shapes.py` holds equal to what
 * the real routes return (ticket 142 D4). Add a key by editing the JSON, never
 * inline here, or a mock can again agree with a client that misreads the server.
 */

export const DEFAULT_PROGRAM = {
  id: 1,
  area_id: 1,
  habit_id: 1,
  name: 'Push/Pull/Legs',
  active: true,
  deleted: false,
};

const [{ prescribed_set: PRESCRIBED_BASE, logged_sets: [LOGGED_BASE] }] = sessionBase.exercises;

const EXERCISE_NAMES: Record<number, string> = {
  101: 'Bench Press',
  102: 'Back Squat',
  103: 'Barbell Row',
  104: 'Lateral Raise',
  120: 'Plank',
};

/** Holds (ticket 155): the catalogue's `force: 'static'`, which the server turns into `timed`. */
export const PLANK_EXERCISE_ID = 120;
const isTimed = (exerciseId: number) => exerciseId === PLANK_EXERCISE_ID;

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

export function exerciseDetail(id: number, overrides: Partial<typeof exerciseBase> = {}) {
  return {
    ...exerciseBase,
    id,
    slug: `exercise-${id}`,
    name: EXERCISE_NAMES[id] ?? `Exercise ${id}`,
    mechanic: id === 104 || isTimed(id) ? 'isolation' : 'compound',
    equipment: isTimed(id) ? 'body only' : id === 104 ? 'dumbbell' : 'barbell',
    force: isTimed(id) ? 'static' : exerciseBase.force,
    timed: isTimed(id),
    images: [],
    demo_url: null,
    ...overrides,
  };
}

/** A Slot as the mock serves it. `bodyweight` is the server's history-and-equipment
 * verdict (ticket 144); the mock adds the open Session's own all-zero sets itself. */
export interface SlotFixture {
  id: number;
  card_id: number;
  exercise_id: number;
  position: number;
  target_sets: number;
  rep_lo: number;
  rep_hi: number;
  load: number;
  increment?: number | null;
  deleted: boolean;
  bodyweight?: boolean;
}

const [SLOT_BASE] = previewBase.slots;

export const DEFAULT_SLOTS: SlotFixture[] = [
  { ...SLOT_BASE },
  { ...SLOT_BASE, id: 12, exercise_id: 102, position: 1, rep_lo: 5, rep_hi: 8, load: 1850 },
];

export const DEFAULT_PREVIEW = {
  ...previewBase,
  slots: DEFAULT_SLOTS.map((s) => ({ ...SLOT_BASE, ...s, bodyweight: false })),
};

/** `1000 + slot.id` everywhere a test needs to name a `prescribed_set`
 * id directly (e.g. seeding `initialLogged`). */
export const psIdForSlot = (slotId: number) => 1000 + slotId;

export type Rir = 0 | 1 | 2 | 3 | null;

interface LoggedEntry {
  reps: number;
  load: number;
  rir?: Rir;
  /** The row's `logged_at`; default is before the mock's `finished_at`. */
  loggedAt?: string | null;
}

const LOGGED_BEFORE_FINISHING = '2026-11-09T18:30:00.000Z';
const LOGGED_AFTER_FINISHING = '2026-11-09T19:30:00.000Z';

/** What the mock server keeps per logged row. A voided row stays (soft
 * delete), `set_no` is never reused, and a correction's replacement keeps
 * its original's `set_no`, exactly like `core.training.session_log`. */
interface StoredSet extends LoggedEntry {
  id: number;
  set_no: number;
  rir: Rir;
  voided: boolean;
  replaces_id: number | null;
  logged_at: string | null;
}

/** Every write the page sent, in order, for assertions on request bodies. */
export interface TrainingCalls {
  posts: { prescribed_set_id: number; reps: number; load: number; rir?: Rir }[];
  puts: { id: number; body: unknown }[];
  deletes: number[];
  /** `POST /sessions/:id/sets/backfill` bodies (ticket 149). */
  backfills: TrainingCalls['posts'];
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
  slots?: SlotFixture[];
  /** Seed logged sets by `prescribed_set_id` (see `psIdForSlot`), as if
   * logged before the page loaded. */
  initialLogged?: Record<number, LoggedEntry[]>;
  logSetStatus?: number;
  /** Artificial network delay before `POST .../sets` resolves, so a test
   * can assert the UI already moved optimistically before the write
   * actually lands. */
  logSetDelayMs?: number;
  finishStatus?: number;
  /** The `gains` the finish response carries (ticket 158); default none. */
  finishGains?: FinishGain[];
  /** The cardio verdicts the finish response carries (ticket 177); default none. */
  finishCardio?: CardioVerdict[];
  /** The cardio Gains the finish response carries (ticket 178); default none. */
  finishCardioGains?: CardioGain[];
  /** The open Session is already finished when the page loads (the
   * `/train/sessions/:id` review screen). Needs `openSessionId`. */
  startFinished?: boolean;
  /** Cardio Slots and Bouts (ticket 176); default none. */
  cardio?: CardioMock;
}

export async function mockTraining(
  page: Page,
  scenario: TrainingScenario = {},
): Promise<{ calls: TrainingCalls }> {
  let sessionId: number | null = scenario.openSessionId ?? null;
  let finished = scenario.startFinished ?? false;
  const slots = scenario.slots ?? DEFAULT_SLOTS;
  const cardio = scenario.cardio ?? cardioMock();
  let nextLoggedId = 9001;
  const calls: TrainingCalls = { posts: [], puts: [], deletes: [], backfills: [] };
  const stored: Record<number, StoredSet[]> = {};
  for (const [psId, entries] of Object.entries(scenario.initialLogged ?? {})) {
    stored[Number(psId)] = entries.map((e, i) => ({
      reps: e.reps,
      load: e.load,
      rir: e.rir ?? null,
      id: 5000 + Number(psId) * 10 + i,
      set_no: i + 1,
      voided: false,
      replaces_id: null,
      logged_at: e.loggedAt === undefined ? LOGGED_BEFORE_FINISHING : e.loggedAt,
    }));
  }
  const findSet = (id: number) =>
    Object.values(stored)
      .flat()
      .find((s) => s.id === id);

  /** Mirrors `core.training.bodyweight`: load 0, and either the server's own
   * verdict or this Session's live sets all at 0. */
  function bodyweightFor(slot: SlotFixture) {
    if (slot.load !== 0) return false;
    const own = (stored[psIdForSlot(slot.id)] ?? []).filter((s) => !s.voided);
    return own.length > 0 ? own.every((s) => s.load === 0) : (slot.bodyweight ?? false);
  }

  function prescribedSetFromSlot(slot: SlotFixture) {
    return {
      ...PRESCRIBED_BASE,
      id: psIdForSlot(slot.id),
      session_id: sessionId,
      exercise_id: slot.exercise_id,
      position: slot.position,
      target_sets: slot.target_sets,
      rep_lo: slot.rep_lo,
      rep_hi: slot.rep_hi,
      load: slot.load,
      bodyweight: bodyweightFor(slot),
      timed: isTimed(slot.exercise_id),
    };
  }

  /** Mirrors `core.training.session_log.require_no_effort_on_timed` (ticket 155). */
  const refusesEffort = (prescribedSetId: number, rir: unknown) =>
    rir != null && slots.some((s) => psIdForSlot(s.id) === prescribedSetId && isTimed(s.exercise_id));

  function warmupsFor(slot: SlotFixture) {
    return slot.load === 0 ? [] : (WARMUPS_BY_EXERCISE[slot.exercise_id] ?? []);
  }

  function sessionRow() {
    return {
      ...sessionBase.session,
      id: sessionId,
      program_id: DEFAULT_PROGRAM.id,
      finished_at: finished ? '2026-11-09T19:00:00.000Z' : null,
    };
  }

  function sessionDetail() {
    const exercises = slots.map((slot) => {
      const prescribed = prescribedSetFromSlot(slot);
      const logged = (stored[prescribed.id] ?? [])
        .filter((s) => !s.voided)
        .map((s) => ({
          ...LOGGED_BASE,
          id: s.id,
          session_id: sessionId,
          prescribed_set_id: prescribed.id,
          set_no: s.set_no,
          reps: s.reps,
          load: s.load,
          rir: s.rir,
          replaces_id: s.replaces_id,
          logged_at: s.logged_at,
        }));
      return {
        prescribed_set: prescribed,
        logged_sets: logged,
        warmups: warmupsFor(slot),
      };
    });
    return {
      session: sessionRow(),
      exercises,
      prescribed_sets: exercises.reduce((n, e) => n + e.prescribed_set.target_sets, 0),
      logged_sets: exercises.reduce((n, e) => n + e.logged_sets.length, 0),
      bouts: cardio.blocks(sessionId),
    };
  }

  function currentOpenDetail() {
    return { status: 'open' as const, session: sessionDetail() };
  }

  await page.route('**/programs', (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    return route.fulfill({ json: scenario.programs ?? [DEFAULT_PROGRAM] });
  });

  await page.route('**/sessions/today*', (route) =>
    route.fulfill({
      json:
        sessionId != null && !finished
          ? currentOpenDetail()
          : {
            status: 'preview' as const,
            card: DEFAULT_PREVIEW.card,
            slots: slots.map((s) => ({
              ...SLOT_BASE,
              ...s,
              bodyweight: s.load === 0 && (s.bodyweight ?? false),
              timed: isTimed(s.exercise_id),
            })),
            cardio_slots: cardio.slots,
          },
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
    const body = route.request().postDataJSON() as TrainingCalls['posts'][number];
    calls.posts.push(body);
    if (refusesEffort(body.prescribed_set_id, body.rir)) return route.fulfill({ status: 400, body: 'timed' });
    const rows = stored[body.prescribed_set_id] ?? [];
    nextLoggedId += 1;
    stored[body.prescribed_set_id] = [
      ...rows,
      {
        reps: body.reps,
        load: body.load,
        rir: body.rir ?? null,
        id: nextLoggedId,
        set_no: Math.max(0, ...rows.map((r) => r.set_no)) + 1,
        voided: false,
        replaces_id: null,
        logged_at: LOGGED_BEFORE_FINISHING,
      },
    ];
    return route.fulfill({ status: 201, json: { id: nextLoggedId } });
  });

  // A Backfill (ticket 149): only a FINISHED Session takes one, as the server
  // answers 400 for an open one. The body is a whitelist, like the real route.
  await page.route('**/sessions/*/sets/backfill', (route) => {
    if (!finished) return route.fulfill({ status: 400, body: 'session is not finished' });
    const body = route.request().postDataJSON() as TrainingCalls['posts'][number];
    calls.backfills.push(body);
    const keys = Object.keys(body).sort().join();
    if (keys !== 'load,prescribed_set_id,reps,rir') return route.fulfill({ status: 422, body: 'bad keys' });
    if (refusesEffort(body.prescribed_set_id, body.rir)) return route.fulfill({ status: 400, body: 'timed' });
    const rows = stored[body.prescribed_set_id] ?? [];
    nextLoggedId += 1;
    stored[body.prescribed_set_id] = [
      ...rows,
      {
        reps: body.reps,
        load: body.load,
        rir: body.rir ?? null,
        id: nextLoggedId,
        set_no: Math.max(0, ...rows.map((r) => r.set_no)) + 1,
        voided: false,
        replaces_id: null,
        logged_at: LOGGED_AFTER_FINISHING,
      },
    ];
    return route.fulfill({ status: 201, json: { id: nextLoggedId } });
  });

  await page.route('**/sessions/*/finish', (route) => {
    if (scenario.finishStatus && scenario.finishStatus >= 400) {
      return route.fulfill({ status: scenario.finishStatus, body: 'rejected' });
    }
    finished = true;
    return route.fulfill({
      json: {
        ok: true,
        gains: scenario.finishGains ?? [],
        cardio: scenario.finishCardio ?? [],
        cardio_gains: scenario.finishCardioGains ?? [],
      },
    });
  });

  // `/train/sessions/501` is also a page URL, so answer the fetch and let the
  // browser's own navigation through to the SPA.
  await page.route(/\/sessions\/\d+$/, (route) => {
    if (route.request().method() !== 'GET' || route.request().resourceType() !== 'fetch') {
      return route.fallback();
    }
    return route.fulfill({ json: sessionDetail() });
  });

  await page.route(/\/sessions\?program_id=\d+$/, (route) =>
    route.fulfill({ json: sessionId != null ? [sessionRow()] : [] }),
  );

  // The two set Corrections (ticket 140). PUT's body is a whitelist: the full
  // triple and nothing else, or a 422, never a silent drop.
  await page.route('**/sets/*', (route) => {
    // `/sessions/:id/sets/backfill` also matches this glob; it has its own handler.
    if (route.request().url().includes('/sessions/')) return route.fallback();
    const method = route.request().method();
    const id = Number(route.request().url().split('/').pop());
    const row = findSet(id);
    if (row == null || row.voided) return route.fulfill({ status: 404, body: 'no such set' });
    if (method === 'DELETE') {
      calls.deletes.push(id);
      row.voided = true;
      return route.fulfill({ status: 204 });
    }
    if (method !== 'PUT') return route.fallback();
    const body = route.request().postDataJSON() as Record<string, unknown>;
    calls.puts.push({ id, body });
    const keys = Object.keys(body).sort().join();
    if (keys !== 'load,reps,rir') return route.fulfill({ status: 422, body: 'bad keys' });
    const owner = Object.entries(stored).find(([, rows]) => rows.includes(row));
    if (owner && refusesEffort(Number(owner[0]), body.rir)) return route.fulfill({ status: 400, body: 'timed' });
    row.voided = true;
    nextLoggedId += 1;
    for (const rows of Object.values(stored)) {
      if (!rows.includes(row)) continue;
      rows.push({
        reps: body.reps as number,
        load: body.load as number,
        rir: body.rir as Rir,
        id: nextLoggedId,
        set_no: row.set_no,
        voided: false,
        replaces_id: id,
        logged_at: row.logged_at,
      });
      rows.sort((a, b) => a.set_no - b.set_no);
    }
    return route.fulfill({ json: { id: nextLoggedId } });
  });

  await page.route('**/exercises/*', (route) => {
    const last = route.request().url().split('/').pop() ?? '';
    // Ticket 123: `/train` now also reads `GET /exercises/unavailable` (a
    // list, not a detail). Default: nothing flagged. `mockAvailability`
    // (availabilityFixtures.ts), registered later, overrides this.
    if (last === 'unavailable') return route.fulfill({ json: [] });
    return route.fulfill({ json: exerciseDetail(Number(last)) });
  });
  await cardio.install(page, () => finished);
  return { calls };
}
