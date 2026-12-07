import type { Page } from '@playwright/test';
import progressionBase from './fixtures/training/progression.json' with { type: 'json' };
import { DEFAULT_PROGRAM, DEFAULT_SLOTS, exerciseDetail, type SlotFixture } from './trainingFixtures';

const [PROGRESSION_BASE] = progressionBase.exercises;

/**
 * Extra `/train` route mocks for ticket 112b -- the equipment inventory
 * (112a), a Slot's own `increment` override (`GET /programs/{id}`), and
 * `GET /sessions/{id}/progression`'s `needs_increment` status (108).
 * Layered on top of `trainingFixtures.ts`'s `mockTraining` rather than
 * folded into it: no spec before this ticket touches any of these three
 * routes, and `mockTraining` already covers everything else `/train`
 * needs.
 *
 * ⚠️ Register these AFTER `mockTraining(page, ...)` in a spec. Playwright
 * tries the most-recently-registered matching route first, so
 * `mockExerciseEquipment`'s own `**\/exercises/*` handler -- which exists
 * only to override the equipment CLASS for specific ids -- can
 * `route.fallback()` for ids it doesn't care about and let `mockTraining`
 * `'s own handler answer those, rather than needing its own full
 * duplicate of `exerciseDetail`.
 */

/** A brand-new Slot/exercise seeded at `load: 0` -- ticket 112's ramp-in.
 * `exercise_id: 104` is otherwise unused by `trainingFixtures.ts`'s own
 * `DEFAULT_SLOTS`/`EXERCISE_NAMES`, so it falls back to `Exercise 104`
 * there unless `mockExerciseEquipment` below names it. */
export const UNKNOWN_LOAD_SLOT: SlotFixture = {
  id: 13,
  card_id: 1,
  exercise_id: 104,
  position: 2,
  target_sets: 3,
  rep_lo: 8,
  rep_hi: 10,
  load: 0,
  deleted: false,
};

/** Hanging Leg Raise: library equipment `body only`, so load 0 is bodyweight
 * before a single set exists (ticket 144). `exercise_id: 105` is named by
 * `mockExerciseEquipment`. */
export const BODYWEIGHT_SLOT: SlotFixture = {
  id: 14,
  card_id: 1,
  exercise_id: 105,
  position: 3,
  target_sets: 3,
  rep_lo: 10,
  rep_hi: 15,
  load: 0,
  deleted: false,
  bodyweight: true,
};

export const DEFAULT_EQUIPMENT = [
  { equipment: 'bands', available: false },
  { equipment: 'barbell', available: false },
  { equipment: 'body only', available: true },
  { equipment: 'cable', available: true },
  { equipment: 'dumbbell', available: true },
  { equipment: 'e-z curl bar', available: false },
  { equipment: 'exercise ball', available: false },
  { equipment: 'foam roll', available: false },
  { equipment: 'kettlebells', available: true },
  { equipment: 'machine', available: true },
  { equipment: 'medicine ball', available: false },
  { equipment: 'other', available: true },
];

export interface EquipmentScenario {
  rows?: typeof DEFAULT_EQUIPMENT;
  patchStatus?: number;
}

/** `GET /equipment` / `PATCH /equipment/{class}`, tracking real state
 * (mirroring `mockTraining`'s own "a mock that always echoes the pre-
 * write snapshot would make a rollback assertion pass for the wrong
 * reason" discipline) so a genuinely-no-op PATCH can be told apart from
 * a real toggle, exactly like the live `core.training.equipment.set_available`
 * this mock stands in for. */
export async function mockEquipment(page: Page, scenario: EquipmentScenario = {}) {
  const rows = structuredClone(scenario.rows ?? DEFAULT_EQUIPMENT);

  await page.route('**/equipment', (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    return route.fulfill({ json: rows });
  });

  await page.route('**/equipment/*', (route) => {
    if (route.request().method() !== 'PATCH') return route.continue();
    if (scenario.patchStatus && scenario.patchStatus >= 400) {
      return route.fulfill({ status: scenario.patchStatus, body: 'rejected' });
    }
    const className = decodeURIComponent(route.request().url().split('/').pop() ?? '');
    const body = route.request().postDataJSON() as { available: boolean };
    const row = rows.find((r) => r.equipment === className);
    if (row == null) {
      return route.fulfill({ status: 400, json: { detail: `${className} is not one of ...` } });
    }
    if (row.available === body.available) {
      const state = body.available ? 'available' : 'unavailable';
      return route.fulfill({ status: 400, json: { detail: `${className} is already marked ${state}` } });
    }
    row.available = body.available;
    return route.fulfill({ json: { equipment: className, available: body.available } });
  });
}

/** `GET /programs/{id}` -- Cards with their own Slots embedded, each
 * carrying an `increment` (default `null`, "no override set" -- the
 * `needs_increment` prompt's own starting state). */
export async function mockProgramDetail(
  page: Page,
  slots: ReadonlyArray<SlotFixture & { increment?: number | null }> = DEFAULT_SLOTS,
) {
  await page.route(`**/programs/${DEFAULT_PROGRAM.id}`, (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    return route.fulfill({
      json: {
        ...DEFAULT_PROGRAM,
        cards: [
          {
            id: 1,
            program_id: DEFAULT_PROGRAM.id,
            name: 'Push day',
            position: 0,
            deleted: false,
            slots: slots.map((s) => ({ ...s, increment: s.increment ?? null })),
          },
        ],
      },
    });
  });
}

export interface ProgressionOverride {
  status: 'hold' | 'progress' | 'needs_increment' | 'calibrating';
  reason?: string;
  /** Only meaningful with `status: 'calibrating'` (ticket 139). */
  calibrating_until?: string | null;
}

/** `GET /sessions/{id}/progression` -- one entry per Slot, `hold`/
 * `reason: 'no_data'` by default (nothing logged, matching `core
 * .progression_rule.progress_from_log`'s own first branch) unless
 * `overridesByPrescribedSetId` names a different status for a given
 * `prescribed_set_id` (see `psIdForSlot`). */
export async function mockProgression(
  page: Page,
  slots: ReadonlyArray<SlotFixture>,
  overridesByPrescribedSetId: Record<number, ProgressionOverride> = {},
) {
  await page.route('**/sessions/*/progression', (route) => {
    const match = route.request().url().match(/sessions\/(\d+)\/progression/);
    const sessionId = match ? Number(match[1]) : null;
    const exercises = slots.map((slot) => {
      const psId = 1000 + slot.id;
      const override = overridesByPrescribedSetId[psId];
      return {
        ...PROGRESSION_BASE,
        exercise_id: slot.exercise_id,
        exercise_name: `Exercise ${slot.exercise_id}`,
        prescribed_set_id: psId,
        status: override?.status ?? 'hold',
        reason: override?.reason ?? 'no_data',
        calibrating_until: override?.calibrating_until ?? null,
        bodyweight: slot.load === 0 && (slot.bodyweight ?? false),
        increments: 0,
        next_load: slot.load,
        next_rep_lo: slot.rep_lo,
        next_rep_hi: slot.rep_hi,
        next_target_reps: slot.rep_hi,
        basis: { reps: [], rir: null },
        summary: '',
        e1rm: null,
        pr_e1rm: null,
      };
    });
    return route.fulfill({ json: { session_id: sessionId, exercises } });
  });
}

/** Overrides `exerciseDetail`'s equipment CLASS (and name) for specific
 * ids -- `trainingFixtures.ts`'s own `exerciseDetail` hardcodes every
 * exercise to `equipment: 'barbell'`, which can't exercise the ⊘
 * control's "turn off the class this exercise actually needs" behaviour.
 * Registered AFTER `mockTraining`, so it wins for the ids it names and
 * falls back to `mockTraining`'s own handler for every other id. */
export async function mockExerciseEquipment(
  page: Page,
  byExerciseId: Record<number, { name: string; equipment: string | null }>,
) {
  await page.route('**/exercises/*', (route) => {
    const id = Number(route.request().url().split('/').pop());
    const override = byExerciseId[id];
    if (!override) return route.fallback();
    return route.fulfill({
      json: exerciseDetail(id, {
        name: override.name,
        equipment: override.equipment,
        cues: [],
        muscles: { primary: [], secondary: [] },
      }),
    });
  });
}
