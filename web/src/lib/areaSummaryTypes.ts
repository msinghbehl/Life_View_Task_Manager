import type { HeatmapDay } from './types';
/** GET /areas/summary -- one row per Area on the hub. Its own file:
 * `types.ts` is over the size budget and may only shrink. */

export type AreaHighlight =
  | { kind: 'goal_progress'; name: string; percent: number }
  | {
      kind: 'allowance_remaining';
      name: string;
      direction: 'cap' | 'floor' | string;
      period: string;
      unit: string;
      remaining: number;
    }
  | { kind: 'goal_due'; name: string; days_left: number };

export interface AreaSummary {
  area_id: number;
  name: string;
  counts: { goals: number; habits: number; allowances: number };
  highlights: AreaHighlight[];
  /** Oldest first, the last seven days ending today. */
  week: HeatmapDay[];
  best_streak: { name: string; days: number } | null;
}
