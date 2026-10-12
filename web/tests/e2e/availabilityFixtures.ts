import type { Page } from '@playwright/test';

/**
 * `GET /exercises/unavailable` / `PATCH /exercises/{id}/availability`
 * (ticket 123), tracking real state so a no-op PATCH can be told apart
 * from a real toggle -- the same discipline as `mockEquipment`.
 *
 * ⚠️ Register AFTER `mockTraining`/`mockExerciseEquipment`: their
 * `**\/exercises/*` handlers would otherwise also match
 * `/exercises/unavailable`. Playwright tries the latest-registered route
 * first, so this one wins for the paths it names.
 */
export interface UnavailableRow {
  exercise_id: number;
  name: string;
  equipment: string | null;
  noted_on: string;
  note: string | null;
}

export interface AvailabilityScenario {
  rows?: UnavailableRow[];
  patchStatus?: number;
  /** Names for ids flagged through the mock, since PATCH carries only an id. */
  names?: Record<number, { name: string; equipment: string | null }>;
}

export async function mockAvailability(page: Page, scenario: AvailabilityScenario = {}) {
  const rows = structuredClone(scenario.rows ?? []);

  await page.route('**/exercises/unavailable', (route) => {
    if (route.request().method() !== 'GET') return route.fallback();
    return route.fulfill({ json: rows });
  });

  await page.route('**/exercises/*/availability', (route) => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    if (scenario.patchStatus && scenario.patchStatus >= 400) {
      return route.fulfill({ status: scenario.patchStatus, body: 'rejected' });
    }
    const id = Number(route.request().url().split('/').slice(-2)[0]);
    const body = route.request().postDataJSON() as { unavailable: boolean };
    const idx = rows.findIndex((r) => r.exercise_id === id);
    if ((idx >= 0) === body.unavailable) {
      const state = body.unavailable ? 'unavailable' : 'available';
      return route.fulfill({ status: 400, json: { detail: `exercise ${id} is already marked ${state}` } });
    }
    if (body.unavailable) {
      const meta = scenario.names?.[id] ?? { name: `Exercise ${id}`, equipment: null };
      rows.push({ exercise_id: id, ...meta, noted_on: '2026-10-12', note: null });
    } else {
      rows.splice(idx, 1);
    }
    return route.fulfill({ json: { exercise_id: id, unavailable: body.unavailable } });
  });

  return { rows: () => structuredClone(rows) };
}
