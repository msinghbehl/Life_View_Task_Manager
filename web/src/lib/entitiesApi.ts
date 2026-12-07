/**
 * Creating a Habit, Allowance, Goal or Task (`POST /entities`).
 */
import { api } from './apiClient';

export type EntityKindForCreate = 'habit' | 'goal' | 'task' | 'allowance';

export interface CreateEntityPayload {
  from_item_id?: number;
  kind: EntityKindForCreate;
  name: string;
  area_id: number;
  notes?: string;
  /** Permanent-after-creation fields (CONTEXT.md "Version"/"Archive") —
   * this form is the only place they are ever set. */
  direction?: 'cap' | 'floor';
  schedule_kind?: 'weekday_set' | 'n_per_week';
  weekdays?: number[];
  n_per_week?: number;
  period?: 'day' | 'week' | 'month';
  amount?: string;
  unit?: string;
}

export const entityApi = {
  create: (payload: CreateEntityPayload) => api.post<{ id: number }>('/entities', payload),
};
