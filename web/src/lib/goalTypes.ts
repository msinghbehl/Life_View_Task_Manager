/** A Goal as `GET /widgets/goal-progress` returns it (LVTM-0019's absorbing
 * side). Split out of `types.ts`, which is pinned and may only shrink. */
import type { Fraction } from './types';

export interface LinkedEntity {
  id: number;
  name: string;
  home_area_id: number;
  badged_home_area: boolean;
}

export interface GoalProgressItem {
  goal_id: number;
  name: string;
  area_id: number;
  kind: string;
  status: string;
  /** A dated Goal's target date; null when open-ended. */
  target_date: string | null;
  /** The day it was closed (Achieved or Missed); null while Active. */
  closed_on: string | null;
  pinned: boolean;
  /** "Count down every morning" (ticket 147c D1); only a Dated Goal may be on. */
  countdown: boolean;
  /** Extensions used so far (ticket 163); the cap is 3. */
  slip_count: number;
  rung: string;
  fraction: Fraction | null;
  linked: {
    habits: LinkedEntity[];
    allowances: LinkedEntity[];
    tasks: (LinkedEntity & { status: string; due_date: string | null })[];
  };
}
