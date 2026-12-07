/**
 * Freezing one commitment (ticket 98) or a whole day, and the pause history.
 */
import { api } from './apiClient';

export interface FreezePayload {
  day: string;
  until?: string;
  reason?: string;
}

export interface PauseMonth {
  month: string;
  days: number;
  reasons: string[];
}

export interface PauseHistory {
  frozen_days: number;
  window_days: number;
  reasons: string[];
  /** Days frozen in the current calendar month, and the last six months
   * oldest-first including the empty ones (ticket 117) — a trend with
   * the zeroes stripped out is a list of bad months, not a trend. */
  this_month: number;
  months: PauseMonth[];
}

/**
 * Freezing ONE commitment for a day (ticket 98).
 *
 * ⚠️ The server refuses a day before today, and that refusal — not the
 * `reason` field — is what stops this becoming a save-from-slip-up
 * button. A freeze of a still-winnable day is a prediction; one taken
 * after the day closed is a Correction (LVTM-0025) and belongs on its
 * own surface. The UI must never re-derive that rule locally; it asks
 * and renders what comes back.
 */
export const pauseApi = {
  freezeHabit: (habitId: number, payload: FreezePayload) =>
    api.post<{ id: number; frozen: true }>(`/habits/${habitId}/pause`, payload),
  unfreezeHabit: (habitId: number, pauseId: number) =>
    api.delete<void>(`/habits/${habitId}/pause/${pauseId}`),
  freezeAllowance: (allowanceId: number, payload: FreezePayload) =>
    api.post<{ id: number; frozen: true }>(`/allowances/${allowanceId}/pause`, payload),
  unfreezeAllowance: (allowanceId: number, pauseId: number) =>
    api.delete<void>(`/allowances/${allowanceId}/pause/${pauseId}`),
  history: (kind: 'habit' | 'allowance', id: number, days = 30) =>
    api.get<PauseHistory>(`/${kind}/${id}/pause-history?days=${days}`),
};

export interface DayFreeze {
  day: string;
  frozen: boolean;
  reason: string | null;
  /** ⚠️ Whether this day may still be frozen or un-frozen — a past day
   * may not, because that would rewrite a settled verdict. Comes from the
   * server so the UI never keeps its own copy of the rule. */
  can_change: boolean;
}

export const daysApi = {
  freezeState: (day: string) => api.get<DayFreeze>(`/days/${day}/freeze`),
  freeze: (day: string, reason?: string) =>
    api.post<{ id: number }>(`/days/${day}/freeze`, reason ? { reason } : {}),
  unfreeze: (day: string) => api.delete<void>(`/days/${day}/freeze`),
};
