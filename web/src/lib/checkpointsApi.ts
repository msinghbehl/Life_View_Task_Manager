/**
 * A Goal's Checkpoints (ticket 147b): planning a Goal into months and reading
 * the monthly verdicts. Served by
 * `api_routes/goal_checkpoints.py`. Every amount is a scaled integer
 * (LVTM-0007) in the Goal's unit; loads are scaled POUNDS.
 *
 * ⚠️ Nothing here refreshes a screen: `lib/queryClient.ts` invalidates every
 * query after any mutation.
 */
import { api } from './apiClient';

export type Verdict = 'in_progress' | 'met' | 'missed';

interface CheckpointBase {
  id: number;
  due_on: string;
  window_start: string;
  current: boolean;
  editable: boolean;
  verdict: Verdict;
}

export interface WeightCheckpoint extends CheckpointBase {
  kind: 'weight';
  target_value: number;
  start_target: number;
  current_value: number;
  closing_value: number | null;
  /** Monday of the week whose average `closing_value` is (LVTM-0041). */
  closing_week_start: string | null;
  current_week_start: string | null;
  current_source: 'completed_week' | 'week_so_far' | 'start';
  expected_today: number;
  /** Positive when the current reading is worse than the straight line. */
  behind_by: number;
}

export interface CheckpointLift {
  exercise_id: number;
  name: string;
  kind: 'weighted' | 'bodyweight' | 'timed';
  bar: { load: number; reps: number; on: string } | null;
  last_gain_on: string | null;
  gain_due_on: string | null;
  missed: boolean;
  /** This window's due date: 147a's, never before the window's start + 14
   * days, so a lift overdue before the month opens gets a fair 2 weeks. */
  window_due_on: string | null;
  window_missed: boolean;
  /** `[load, reps]` pairs: the fewest reps that count at each load. */
  next_gain: [number, number][];
  missed_on: string[];
}

export interface StrengthCheckpoint extends CheckpointBase {
  kind: 'strength';
  exercises: CheckpointLift[];
}

export type Checkpoint = WeightCheckpoint | StrengthCheckpoint;

export interface CheckpointFolds {
  goal_id: number;
  today: string;
  current_due_on: string | null;
  checkpoints: Checkpoint[];
}

export interface PlanPayload {
  target_date: string;
  start_value: number;
  target_value: number;
  weight_targets: number[];
}

export const checkpointsApi = {
  list: (goalId: number) => api.get<CheckpointFolds>(`/goals/${goalId}/checkpoints`),
  plan: (goalId: number, payload: PlanPayload) =>
    api.post<CheckpointFolds>(`/goals/${goalId}/plan`, payload),
};
