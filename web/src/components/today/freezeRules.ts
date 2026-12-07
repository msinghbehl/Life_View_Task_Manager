/** Days frozen this calendar month at which the count stops living only in
 * the Freeze action and shows on the row itself (ticket 98/117).
 *
 * ⚠️ Deliberately NOT a tuned urgency threshold of the kind LVTM-0021
 * forbids: it gates *disclosure*, never an alert or a refusal, and the
 * number it reveals was always true. */
export const FREEZE_VISIBLE_AT = 3;

export function freezeIsLoud(daysThisMonth: number | undefined): boolean {
  return (daysThisMonth ?? 0) >= FREEZE_VISIBLE_AT;
}

/** The freeze fields a streak-panel Habit and a remaining-gauge Allowance
 * both carry. ⚠️ `pauseUndoableHere` is computed server-side (ticket 119);
 * never re-derive it from the other flags. */
export interface FreezeState {
  paused: boolean;
  pauseId?: number | null;
  pauseUndoableHere?: boolean;
  pauseDayFrozen?: boolean;
  pauseRestDay?: boolean;
  frozenDaysThisMonth?: number;
}

interface FreezeFields {
  paused: boolean;
  pause_id?: number | null;
  pause_undoable_here?: boolean;
  pause_day_frozen?: boolean;
  pause_rest_day?: boolean;
  frozen_days_this_month?: number;
}

export function freezeStateOf(item: FreezeFields): FreezeState {
  return {
    paused: !!item.paused,
    pauseId: item.pause_id,
    pauseUndoableHere: item.pause_undoable_here,
    pauseDayFrozen: item.pause_day_frozen,
    pauseRestDay: item.pause_rest_day,
    frozenDaysThisMonth: item.frozen_days_this_month,
  };
}
