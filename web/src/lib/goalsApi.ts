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
