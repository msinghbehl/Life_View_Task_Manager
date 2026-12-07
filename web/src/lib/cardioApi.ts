/**
 * Cardio (ticket 176, LVTM-0043): cardio Slots on a Card, Bouts in a Session
 * and standalone Bouts. Thin over `api_routes/training_cardio_slots.py` and
 * `api_routes/training_bouts.py`.
 *
 * Every measure is an integer on the wire (LVTM-0007): seconds, metres, a Zone,
 * beats per minute. `lib/boutEntry.ts` is the one place that turns typed
 * minutes, seconds and miles into these.
 */
import { api } from './apiClient';

export type Zone = 1 | 2 | 3 | 4 | 5;
export const ZONES: readonly Zone[] = [1, 2, 3, 4, 5];

/** A cardio Slot as a Card holds it: a minutes range and a Zone. */
export interface CardioSlot {
  id: number;
  card_id: number;
  exercise_id: number;
  exercise_name: string;
  position: number;
  min_lo: number;
  min_hi: number;
  zone: Zone;
  /** Whole minutes. `null` is the default of 5; `0` is an interval Slot that never grows. */
  increment: number | null;
  notes: string | null;
  deleted: boolean;
}

/** A Session's frozen copy of a cardio Slot. */
export interface PrescribedBout {
  id: number;
  session_id: number;
  exercise_id: number;
  exercise_name: string;
  position: number;
  min_lo: number;
  min_hi: number;
  zone: Zone;
  notes: string | null;
}

export interface Bout {
  id: number;
  /** `null` on a standalone Bout, with `prescribed_bout_id`. */
  session_id: number | null;
  prescribed_bout_id: number | null;
  exercise_id: number;
  performed_on: string;
  duration_s: number;
  distance_m: number | null;
  zone: Zone;
  avg_hr: number | null;
  source: string;
  voided_at: string | null;
}

export interface SessionCardioBlock {
  prescribed_bout: PrescribedBout;
  /** Live Bouts only, oldest first. */
  bouts: Bout[];
}

/** One cardio line of the finish receipt (ticket 177 D5): the verdict on the
 * Session just finished, and the range the next one opens at. */
export interface CardioVerdict {
  exercise_id: number;
  exercise_name: string;
  status: 'progress' | 'hold' | 'above_zone' | 'no_bout';
  /** An increment of 0: the range never grows. */
  interval: boolean;
  min_lo: number;
  min_hi: number;
  zone: Zone;
}

export interface StandaloneBout extends Bout {
  exercise_name: string;
  /** It beat the best Bout of the 3 weeks before it (ticket 178 D1). */
  gain: boolean;
}

/** One Exercise's best cardio Gain on the finish receipt (ticket 178 D1). */
export interface CardioGain {
  exercise_id: number;
  name: string;
  duration_s: number;
  distance_m: number | null;
  zone: Zone;
}

/** The four measures a log, a backfill or a correction sends. */
export interface BoutValues {
  duration_s: number;
  zone: Zone;
  distance_m: number | null;
  avg_hr: number | null;
}

export interface CardioSlotFields {
  min_lo: number;
  min_hi: number;
  zone: Zone;
  increment: number | null;
  notes: string | null;
}

export const cardioApi = {
  addCardioExercise: (name: string, equipment: string | null) =>
    api.post<{ id: number }>('/exercises/cardio', { name, equipment }),
  addSlot: (cardId: number, body: CardioSlotFields & { exercise_id: number }) =>
    api.post<{ id: number }>(`/cards/${cardId}/cardio-slots`, body),
  editSlot: (slotId: number, body: Partial<CardioSlotFields & { exercise_id: number }>) =>
    api.patch<{ ok: true }>(`/cardio-slots/${slotId}`, body),
  removeSlot: (slotId: number) => api.delete<void>(`/cardio-slots/${slotId}`),
  reorderSlots: (cardId: number, slotIds: number[]) =>
    api.put<{ ok: true }>(`/cards/${cardId}/cardio-slots/order`, { slot_ids: slotIds }),
  logBout: (sessionId: number, prescribedBoutId: number, values: BoutValues) =>
    api.post<{ id: number }>(`/sessions/${sessionId}/bouts`, { prescribed_bout_id: prescribedBoutId, ...values }),
  /** A Backfill (LVTM-0025): a finished Session only, on its own URL so the act is never inferred. */
  backfillBout: (sessionId: number, prescribedBoutId: number, values: BoutValues) =>
    api.post<{ id: number }>(`/sessions/${sessionId}/bouts/backfill`, {
      prescribed_bout_id: prescribedBoutId,
      ...values,
    }),
  logStandalone: (exerciseId: number, performedOn: string, values: BoutValues) =>
    api.post<{ id: number }>('/bouts', { exercise_id: exerciseId, performed_on: performedOn, ...values }),
  recent: (since: string) => api.get<StandaloneBout[]>(`/bouts?since=${since}`),
  /** A Correction, in place. Always all four measures: `null` clears distance or heart rate. */
  correctBout: (boutId: number, values: BoutValues) => api.put<{ ok: true }>(`/bouts/${boutId}`, values),
  voidBout: (boutId: number) => api.delete<void>(`/bouts/${boutId}`),
};
