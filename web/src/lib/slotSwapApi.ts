/**
 * Swapping an exercise, for good or just this Session (tickets 150, 152): the catalogue search the
 * picker reads (`GET /exercises`, `api_routes/training_exercises.py`) and the
 * one write (`POST /sessions/{id}/swap`). Split out of `trainingApi.ts` to
 * keep that file from growing.
 */
import { api, ApiError } from './apiClient';

/** One row of `GET /exercises`' page. */
export interface ExerciseSummary {
  id: number;
  slug: string;
  name: string;
  force: string | null;
  mechanic: string | null;
  equipment: string | null;
  level: string | null;
  /** A hold (ticket 155): counted in seconds. */
  timed: boolean;
}

export interface ExercisePage {
  items: ExerciseSummary[];
  /** Matches before paging, so the picker can say how many it is not showing. */
  total: number;
  limit: number;
  offset: number;
}

export interface SwapResult {
  /** `null` for a just-this-Session swap: no Slot changed. */
  slot_id: number | null;
  prescribed_set_id: number;
  exercise_id: number;
}

export const SEARCH_LIMIT = 50;

export type ExerciseKind = 'strength' | 'cardio';

/** The server's own refusal reason (`{"detail": "..."}`), or `null`. */
export function refusalReason(error: unknown): string | null {
  if (!(error instanceof ApiError)) return null;
  try {
    const detail = (JSON.parse(error.message) as { detail?: unknown }).detail;
    return typeof detail === 'string' ? detail : null;
  } catch {
    return null;
  }
}

export const slotSwapApi = {
  /** `kind` is the Exercise's kind (ticket 175); the route defaults to strength. */
  searchExercises: (q: string, kind: ExerciseKind = 'strength') =>
    api.get<ExercisePage>(`/exercises?kind=${kind}&q=${encodeURIComponent(q)}&limit=${SEARCH_LIMIT}`),
  swapExercise: (sessionId: number, prescribedSetId: number, exerciseId: number, forGood: boolean) =>
    api.post<SwapResult>(`/sessions/${sessionId}/swap`, {
      prescribed_set_id: prescribedSetId,
      exercise_id: exerciseId,
      for_good: forGood,
    }),
};
