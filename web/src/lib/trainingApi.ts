/**
 * Typed wrappers over ticket 107c's training HTTP API
 * (`api_routes/training_programs.py`, `training_slots.py`,
 * `training_sessions.py`, `training_exercises.py`) -- read directly from
 * those route handlers, not guessed. Every route here already exists on
 * the server; this phase (107d) adds no new route.
 *
 * ⚠️ `reps`/`load`/`rir` are sent as plain numbers, never booleans.
 * `core.session_log._validate_reps_and_load`/`set_rir` both guard against
 * a JSON `true`/`false` laundering through as `1`/`0` -- see those
 * modules' own docstrings. This file's job is to never construct that
 * shape in the first place: every call site below takes a typed `number`
 * parameter, not `boolean | number`.
 */
import { api } from './apiClient';

export interface ProgramSummary {
  id: number;
  area_id: number;
  habit_id: number | null;
  name: string;
  active: boolean;
  deleted: boolean;
}

export interface SlotSummary {
  id: number;
  card_id: number;
  exercise_id: number;
  position: number;
  target_sets: number;
  rep_lo: number;
  rep_hi: number;
  /** A scaled integer (LVTM-0007) -- 22.5 lb is `225`. Never divide this
   * by hand; go through `formatAmount(load, 'POUNDS')` (lib/units.ts). */
  load: number;
  deleted: boolean;
}

export interface PrescribedSet {
  id: number;
  session_id: number;
  exercise_id: number;
  position: number;
  target_sets: number;
  rep_lo: number;
  rep_hi: number;
  load: number;
}

export interface LoggedSet {
  id: number;
  session_id: number;
  prescribed_set_id: number;
  set_no: number;
  reps: number;
  load: number;
  source: string;
  voided_at: string | null;
}

export interface SessionRow {
  id: number;
  program_id: number;
  card_id: number;
  occurred_on: string;
  opened_at: string;
  finished_at: string | null;
  source: string;
  deleted_at: string | null;
}

export interface SessionExerciseDetail {
  prescribed_set: PrescribedSet;
  logged_sets: LoggedSet[];
  /** 0 (failed) / 1 (1-2 left) / 3 (3+ left) -- `null` until set once. */
  rir: 0 | 1 | 3 | null;
}

export interface SessionDetail {
  session: SessionRow;
  exercises: SessionExerciseDetail[];
  /** SUM of `target_sets` across this Session's frozen prescription. */
  prescribed_sets: number;
  /** COUNT of live (non-voided) logged sets, across every exercise. */
  logged_sets: number;
}

/** `GET /sessions/today`'s own two-shape response -- a `preview` is a
 * pure read (no Session exists yet), an `open` one already has a frozen
 * `prescribed_set` per Slot. See `api_routes/training_sessions.py`'s
 * `get_today_session_route` docstring: this route never writes. */
export type TodaySessionResponse =
  | { status: 'open'; session: SessionDetail }
  | {
      status: 'preview';
      card: { id: number; name: string; position: number };
      slots: SlotSummary[];
    };

export interface ExerciseDetail {
  id: number;
  slug: string;
  name: string;
  force: string | null;
  mechanic: string | null;
  equipment: string | null;
  level: string | null;
  cues: string[];
  /** Paths relative to the vendored dataset's own image root -- e.g.
   * `"3_4_Sit-Up/0.jpg"`, never a full URL. `exerciseImageUrl` below is
   * the one place that turns one into something an `<img>` can load. */
  images: string[];
  demo_url: string | null;
  muscles: { muscle: string; role: 'primary' | 'secondary' }[];
  deleted: boolean;
}

/** `GET /exercises/{id}`'s `images` are `yuhonas/free-exercise-db` paths
 * relative to that repo's own `exercises/` directory (confirmed against a
 * seeded row's `images_json` -- `data/README.md` undersells this as
 * "relative path" without saying relative to what). Ticket 111 ships
 * these unvendored (97 MB of images is not worth carrying for a
 * single-user app), so the Sheet resolves each path against the same
 * upstream raw host the dataset itself was fetched from, and nowhere
 * else -- this is the only call site in the app that constructs an
 * exercise image URL. */
const EXERCISE_IMAGE_ROOT = 'https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises/';

export function exerciseImageUrl(relativePath: string): string {
  return `${EXERCISE_IMAGE_ROOT}${relativePath}`;
}

export const trainingApi = {
  programs: () => api.get<ProgramSummary[]>('/programs'),
  todaySession: (programId: number) =>
    api.get<TodaySessionResponse>(`/sessions/today?program_id=${programId}`),
  openSession: (programId: number) =>
    api.post<{ id: number }>('/sessions', { program_id: programId }),
  logSet: (sessionId: number, prescribedSetId: number, reps: number, load: number) =>
    api.post<{ id: number }>(`/sessions/${sessionId}/sets`, {
      prescribed_set_id: prescribedSetId,
      reps,
      load,
    }),
  voidSet: (loggedSetId: number) => api.delete<void>(`/sets/${loggedSetId}`),
  setRir: (sessionId: number, prescribedSetId: number, rir: 0 | 1 | 3) =>
    api.put<{ ok: true }>(`/sessions/${sessionId}/rir`, {
      prescribed_set_id: prescribedSetId,
      rir,
    }),
  finishSession: (sessionId: number) => api.post<{ ok: true }>(`/sessions/${sessionId}/finish`),
  exercise: (exerciseId: number) => api.get<ExerciseDetail>(`/exercises/${exerciseId}`),
};
