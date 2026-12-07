import type { Fraction, ReadingRow } from './types';

export interface MeasureChartItem {
  goal_id: number;
  name: string;
  area_id: number;
  unit: string;
  measure_kind: string;
  start_value: number;
  target_value: number;
  current_value: number;
  progress: Fraction | null;
  readings: ReadingRow[];
  pinned: boolean;
  /** LVTM-0041: a `level` Goal's `current_value` is a weekly average. All of
   * these are null / empty for a `sum` Goal. */
  current_week_start: string | null;
  current_source: 'completed_week' | 'week_so_far' | 'start' | null;
  week_so_far: { value: number; count: number } | null;
  weekly: WeeklyPoint[];
}

export interface WeeklyPoint {
  week_start: string;
  value: number;
  count: number;
}
