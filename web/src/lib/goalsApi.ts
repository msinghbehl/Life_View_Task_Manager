/**
 * Overdue Goals, for the Alert zone.
 */
import { api } from './apiClient';

/**
 * `GoalStatus` in `core/goals.py` is only `active | achieved | missed` —
 * there is no `overdue` value, and slip-count/days-overdue (needed for
 * the Alert zone's "slips-exhausted-first, then longest-overdue" order,
 * LVTM-0021) are not fields any of the nine widgets return. So overdue
 * Goals have their own route, `api_routes/goals_overdue.py`, rather than
 * being mis-derived from `GoalProgress`'s `status` field.
 */
export interface OverdueGoalRow {
  goal_id: number;
  name: string;
  area_id: number;
  days_overdue: number;
  slips_exhausted: boolean;
}

export const overdueGoalsApi = {
  list: () => api.get<OverdueGoalRow[]>('/goals/overdue'),
};

/** Close a dated Goal (ticket 161). Irreversible, no body: the server dates it
 * today. ⚠️ Nothing here refreshes a screen: `lib/queryClient.ts` does. */
export type CloseKind = 'achieved' | 'missed';

export const closeGoalApi = {
  close: (goalId: number, kind: CloseKind) =>
    api.post<{ ok: true; status: CloseKind }>(`/goals/${goalId}/${kind}`),
};

/** Extend a dated Goal (ticket 163): a new date and a written reason; the
 * server dates it today and refuses a past date, a fourth extension and a
 * closed Goal. */
export const extendGoalApi = {
  extend: (goalId: number, body: { target_date: string; reason: string }) =>
    api.post<{ ok: true; target_date: string; slip_count: number; max: number }>(`/goals/${goalId}/extend`, body),
};

/** Mirrors `core.goal_extensions.MAX_EXTENSIONS`. */
export const MAX_EXTENSIONS = 3;
