import type { Page } from '@playwright/test';
import listBase from './fixtures/training/exercise-list.json' with { type: 'json' };
import previewBase from './fixtures/training/today-preview.json' with { type: 'json' };
import recentBase from './fixtures/training/recent-bouts.json' with { type: 'json' };
import sessionBase from './fixtures/training/session-detail.json' with { type: 'json' };

/**
 * Cardio route mocks (ticket 176), server-shaped and mutable like
 * `trainingFixtures.ts`: a logged, corrected or voided Bout changes what the
 * next read serves. Every row spreads a base from `fixtures/training/*.json`,
 * the shapes `tests/test_web_training_fixture_shapes.py` holds equal to the
 * real routes. `mockTraining` installs one of these in every spec, empty by
 * default, because `/train` always reads Recent cardio.
 */
const [{ prescribed_bout: PRESCRIBED_BASE, bouts: [BOUT_BASE] }] = sessionBase.bouts;
const [CARDIO_SLOT_BASE] = previewBase.cardio_slots;
const [RECENT_BASE] = recentBase;
const [EXERCISE_BASE] = listBase.items;

export const CARDIO_CATALOGUE = [
  { id: 150, name: 'Stationary Bike', equipment: 'machine' },
  { id: 151, name: 'Rowing Machine', equipment: 'machine' },
];

type StoredBout = typeof BOUT_BASE & { exercise_name: string; gain?: boolean };

export interface CardioCalls {
  logs: Record<string, unknown>[];
  backfills: Record<string, unknown>[];
  standalone: Record<string, unknown>[];
  corrections: { id: number; body: Record<string, unknown> }[];
  voids: number[];
}

export interface CardioScenario {
  /** The Card's cardio Slots, frozen onto the Session as its prescriptions. */
  slots?: Partial<typeof CARDIO_SLOT_BASE>[];
  /** Bouts already logged, against `prescribedIdFor(slot.id)`, or standalone (`prescribed_bout_id: null`). */
  bouts?: Partial<StoredBout>[];
}

export const prescribedIdFor = (slotId: number) => 2000 + slotId;

export function cardioMock(scenario: CardioScenario = {}) {
  const slots = (scenario.slots ?? []).map((s) => ({ ...CARDIO_SLOT_BASE, ...s }));
  let nextId = 7500;
  const bouts: StoredBout[] = (scenario.bouts ?? []).map((b) => ({ ...BOUT_BASE, exercise_name: 'Stationary Bike', ...b }));
  const calls: CardioCalls = { logs: [], backfills: [], standalone: [], corrections: [], voids: [] };
  const live = () => bouts.filter((b) => b.voided_at == null);
  const strip = ({ exercise_name: _, gain: __, ...bout }: StoredBout) => bout;

  function blocks(sessionId: number | null) {
    return slots.map((slot) => ({
      prescribed_bout: {
        ...PRESCRIBED_BASE,
        id: prescribedIdFor(slot.id),
        session_id: sessionId ?? PRESCRIBED_BASE.session_id,
        exercise_id: slot.exercise_id,
        exercise_name: slot.exercise_name,
        position: slot.position,
        min_lo: slot.min_lo,
        min_hi: slot.min_hi,
        zone: slot.zone,
        notes: slot.notes,
      },
      bouts: live()
        .filter((b) => b.prescribed_bout_id === prescribedIdFor(slot.id))
        .map((b) => strip({ ...b, session_id: sessionId ?? b.session_id })),
    }));
  }

  function store(body: Record<string, unknown>, extra: Partial<StoredBout>): number {
    nextId += 1;
    bouts.push({
      ...BOUT_BASE,
      exercise_name: 'Stationary Bike',
      id: nextId,
      duration_s: body.duration_s as number,
      zone: body.zone as number,
      distance_m: body.distance_m as number,
      avg_hr: body.avg_hr as number,
      ...extra,
    });
    return nextId;
  }

  async function install(page: Page, isFinished: () => boolean) {
    await page.route(/\/exercises\?.*kind=cardio/, (route) => {
      const q = (new URL(route.request().url()).searchParams.get('q') ?? '').toLowerCase();
      const items = CARDIO_CATALOGUE.filter((e) => e.name.toLowerCase().includes(q)).map((e) => ({
        ...EXERCISE_BASE, ...e, slug: `cardio-${e.id}`, force: null, mechanic: null, timed: false,
      }));
      return route.fulfill({ json: { ...listBase, items, total: items.length } });
    });
    await page.route(/\/sessions\/\d+\/bouts(\/backfill)?$/, (route) => {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      const backfill = route.request().url().endsWith('/backfill');
      (backfill ? calls.backfills : calls.logs).push(body);
      if (backfill !== isFinished()) return route.fulfill({ status: 400, json: { detail: 'wrong act' } });
      const id = store(body, { prescribed_bout_id: body.prescribed_bout_id as number });
      return route.fulfill({ status: 201, json: { id } });
    });
    await page.route(/^https?:\/\/[^/]+\/bouts(\?since=[\d-]+)?$/, (route) => {
      if (route.request().method() === 'GET') {
        const json = live()
          .filter((b) => b.prescribed_bout_id == null)
          .map((b) => ({ ...RECENT_BASE, ...b }));
        return route.fulfill({ json });
      }
      const body = route.request().postDataJSON() as Record<string, unknown>;
      calls.standalone.push(body);
      const picked = CARDIO_CATALOGUE.find((e) => e.id === body.exercise_id);
      const id = store(body, {
        session_id: null, prescribed_bout_id: null, exercise_id: body.exercise_id as number,
        exercise_name: picked?.name ?? 'Cardio', performed_on: body.performed_on as string,
      });
      return route.fulfill({ status: 201, json: { id } });
    });
    await page.route(/^https?:\/\/[^/]+\/bouts\/\d+$/, (route) => {
      const id = Number(route.request().url().split('/').pop());
      const bout = live().find((b) => b.id === id);
      if (bout == null) return route.fulfill({ status: 404, json: { detail: 'no such bout' } });
      if (route.request().method() === 'DELETE') {
        calls.voids.push(id);
        bout.voided_at = '2026-11-09T20:00:00.000Z';
        return route.fulfill({ status: 204, body: '' });
      }
      const body = route.request().postDataJSON() as Record<string, unknown>;
      calls.corrections.push({ id, body });
      if (Object.keys(body).sort().join() !== 'avg_hr,distance_m,duration_s,zone') {
        return route.fulfill({ status: 422, json: { detail: 'bad keys' } });
      }
      Object.assign(bout, body);
      return route.fulfill({ json: { ok: true } });
    });
  }

  return { slots, blocks, install, calls };
}

export type CardioMock = ReturnType<typeof cardioMock>;
