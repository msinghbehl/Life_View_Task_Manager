/**
 * Typed wrappers over ticket 107c's training HTTP API
 * (`api_routes/training_programs.py`, `training_slots.py`,
 * `training_sessions.py`, `training_exercises.py`) -- read directly from
 * those route handlers. Every route here already exists on the server.
 *
 * ⚠️ `reps`/`load`/`rir` are sent as plain numbers, never booleans.
 * `core.training.session_log._validate_reps_and_load`/`set_rir` both guard against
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
   * by hand; go through `formatAmount(load, 'POUNDS')` (lib/units.ts).
   * `0` means **unknown**, never a real target -- ticket 112's ramp-in
   * seed (every Slot in the one seeded Program starts at `load = 0`).
   * Render through `loadIsUnknown`/the Slot's own logged history, never
   * as `formatAmount(0, 'POUNDS')` ("0 lb" reads as a real target, which
   * is the one lie this ticket exists to prevent). */
  load: number;
  /** A scaled integer load-jump override, or `null` for "no override --
   * fall back to the equipment-class default, or `needs_increment` if
   * that table doesn't know either" (`core/training/progression_rule.py`'s own
   * `resolve_increment_kind`). Never guess a value for this client-side;
   * `null` is a real, displayable state. */
  increment: number | null;
  deleted: boolean;
}

export interface CardWithSlots {
  id: number;
  program_id: number;
  name: string;
  position: number;
  deleted: boolean;
  slots: SlotSummary[];
}

/** `GET /programs/{id}`'s shape -- a Program's own summary plus its live
 * Cards, each with its own live Slots embedded. The one place this app
 * can resolve "which live Slot id backs this (card_id, exercise_id)
 * pair" -- `prescribed_set` carries no `slot_id` of its own (frozen off
 * `(card_id, exercise_id)` at session-open time, `core/training/progression.py`'s
 * own docstring), so the increment-editing prompt (ticket 112b) reads
 * this to find the Slot it needs to `PATCH`. */
export interface ProgramDetail extends ProgramSummary {
  cards: CardWithSlots[];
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
  warmups: { load: number; reps: number }[]; // ticket 131, display only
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

/** One exercise's slice of `GET /sessions/{id}/progression` (ticket 108;
 * surfaced to the UI in ticket 112b). `status: 'needs_increment'` is the
 * one this phase renders as a prompt -- "earned a jump, but the smallest
 * real jump for this equipment isn't known" (`core/training/progression_rule.py`'s
 * own `resolve_increment_kind`, never re-derived here). */
export interface ExerciseProgression {
  exercise_id: number;
  exercise_name: string;
  prescribed_set_id: number;
  status: 'hold' | 'progress' | 'needs_increment';
  reason: string;
  increments: number;
  next_load: number | null;
  next_rep_lo: number;
  next_rep_hi: number;
  next_target_reps: number;
  basis: { reps: number[]; rir: 0 | 1 | 3 | null };
  summary: string;
  e1rm: number | null;
  pr_e1rm: number | null;
}

export interface SessionProgression {
  session_id: number;
  exercises: ExerciseProgression[];
}

/** One of the 12 fixed `exercise.equipment` classes and whether the
 * apartment-gym inventory (ticket 112a) currently has it (`core.training.equipment`
 * -- consulted live, never versioned, LVTM-0024's test). */
export interface EquipmentRow {
  equipment: string;
  available: boolean;
}

/** One exercise the user has flagged "not available at my gym" (ticket
 * 123, `core.training.exercise_availability`). A live planning aid -- never read by
 * a closed-period fold, never rewrites a frozen Session. */
export interface UnavailableExercise {
  exercise_id: number;
  name: string;
  equipment: string | null;
  /** ISO date the exercise was flagged. */
  noted_on: string;
  note: string | null;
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

/** One `GET /coverage` muscle row (ticket 110). `band` is `null` for an
 * unbanded support muscle (`forearms`/`neck`/`traps`/`lower back`/
 * `abductors`/`adductors`) -- reported, never scored (ADR 0035's
 * amendment). */
export interface CoverageItem {
  muscle: string;
  /** Weighted weekly-equivalent sets: primary 1.0, secondary 0.5 (a
   * declared convention -- see `secondary_weight_note` on the response
   * this item lives in, never hardcode "0.5" again at a render site
   * without that note alongside it). */
  weekly_sets: number;
  status: 'below_mv' | 'maintaining' | 'in_band' | 'above_mav' | 'unbanded';
  banded: boolean;
  band: { mv: number; mev: number; mav: number } | null;
}

export type CoverageWindow = '7d' | '30d';

export interface CoverageResponse {
  program_id: number;
  window: CoverageWindow;
  /** Always `0.5` -- sent as data, not just prose, so a render site can
   * assert it rather than hardcode it. */
  secondary_weight: number;
  secondary_weight_note: string;
  items: CoverageItem[];
}

export interface SwapCandidate {
  id: number;
  slug: string;
  name: string;
  equipment: string | null;
}

export interface SwapSuggestionResponse {
  muscle: string;
  secondary_weight_note: string;
  items: SwapCandidate[];
}

export const trainingApi = {
  programs: () => api.get<ProgramSummary[]>('/programs'),
  /** ⚠️ `GET /coverage/{muscle}`'s sibling route is a GET and never
   * writes (`api_routes/training_coverage.py`'s own docstring, asserted
   * directly in `tests/test_api_coverage.py`) -- the swap it returns is
   * an offer, never applied from here (ADR 0035). */
  coverage: (programId: number, window: CoverageWindow) =>
    api.get<CoverageResponse>(`/coverage?program_id=${programId}&window=${window}`),
  suggestSwap: (muscle: string) =>
    api.get<SwapSuggestionResponse>(`/coverage/swap?muscle=${encodeURIComponent(muscle)}`),
  /** `GET /programs/{id}`'s own Cards-with-Slots shape (ticket 107c's
   * existing route) -- fetched here only to resolve a live Slot's id for
   * a given `(card_id, exercise_id)` pair, since `prescribed_set` carries
   * no `slot_id` of its own. No new server route for this; see
   * `ProgramDetail`'s own docstring. */
  programDetail: (programId: number) => api.get<ProgramDetail>(`/programs/${programId}`),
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
  sessionProgression: (sessionId: number) =>
    api.get<SessionProgression>(`/sessions/${sessionId}/progression`),
  /** The one existing prescription-editing route (`api_routes/training_
   * slots.py`), reused here for exactly one field: writing a Slot's own
   * `increment` override once the "what's the smallest jump on this
   * machine?" prompt (ticket 112b) has an answer. `increment` is already
   * a scaled int (LVTM-0007) by the time it reaches here -- `parseAmount`
   * (lib/units.ts) does that conversion at the call site, never this
   * file. */
  editSlotIncrement: (slotId: number, increment: number) =>
    api.patch<{ ok: true }>(`/slots/${slotId}`, { increment }),
  equipment: () => api.get<EquipmentRow[]>('/equipment'),
  setEquipmentAvailable: (equipment: string, available: boolean) =>
    api.patch<EquipmentRow>(`/equipment/${equipment}`, { available }),
  unavailableExercises: () => api.get<UnavailableExercise[]>('/exercises/unavailable'),
  setExerciseUnavailable: (exerciseId: number, unavailable: boolean) =>
    api.patch<{ exercise_id: number; unavailable: boolean }>(
      `/exercises/${exerciseId}/availability`,
      { unavailable },
    ),
};
