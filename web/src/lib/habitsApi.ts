/**
 * Ticking, un-ticking and backfilling a Habit's completion.
 */
import { api } from './apiClient';

export interface BackfillPayload {
  occurred_on: string;
  note?: string;
}

export const backfillApi = {
  habitCompletion: (habitId: number, payload: BackfillPayload) =>
    api.post<{ id: number }>(`/habits/${habitId}/completions`, payload),
};

export const habitsApi = {
  /** Tick a Habit for a day. ⚠️ The same call serves today's ordinary
   * completion and a past day's Backfill — `core` treats both identically
   * and neither can lower a high-water mark. */
  complete: (habitId: number, day: string) =>
    api.post<{ id: number }>(`/habits/${habitId}/completions`, { occurred_on: day }),
  /** Un-tick it. ⚠️ NOT the inverse: this is a Correction ("that never
   * happened") and *may lower* `best_streak`, where completing never can
   * (LVTM-0027). Un-ticking a mis-tap has to be able to take the streak
   * back, or the stored peak becomes a record of mis-taps. */
  uncomplete: (habitId: number, day: string) =>
    api.delete<void>(`/habits/${habitId}/completions/${day}`),
};
