/**
 * TypeScript mirrors of the JSON shapes served by `api.py` / `api_routes/*`
 * (phase 6, ticket 27). Read directly from the route handlers — see
 * api_routes/widgets/*.py and api_routes/empty_state.py — rather than
 * inferred from a schema file, since the API ships no OpenAPI-derived
 * client of its own.
 */

export type EmptyReason =
  | 'empty-and-correct'
  | 'empty-and-complete'
  | 'empty-and-broken';

export interface EmptyState {
  reason: EmptyReason;
  message: string;
  fix_action?: string;
}

export interface ListEnvelope<T> {
  items: T[];
  empty: EmptyState | null;
}

export interface Fraction {
  numerator: number;
  denominator: number;
}

export const fractionToNumber = (f: Fraction | null | undefined): number | null =>
  f == null || f.denominator === 0 ? null : f.numerator / f.denominator;

/* ---------------------------------------------------------------- */
/* RemainingGauge                                                     */
/* ---------------------------------------------------------------- */

export interface RemainingGaugeItem {
  allowance_id: number;
  name: string;
  area_id: number;
  direction: 'cap' | 'floor' | string;
  period: string;
  unit: string;
  remaining: number;
  /** The bound in force right now, same unit as `remaining` — the real
   * denominator for a fill bar (`remaining / bound`), added alongside
   * `remaining` specifically so the UI never has to guess one from
   * `pace` (which is `null` for every `day` Allowance). */
  bound: number;
  pace: Fraction | null;
  breached: boolean;
  pinned: boolean;
}

/** How full a `GaugeRow`'s bar should read — `remaining / bound`, so a
 * fresh, untouched Allowance (`remaining === bound`) renders completely
 * full rather than the fixed half-full guess this used to fall back to
 * when `pace` was `null` (every `day` Allowance, always). */
export const remainingFillFraction = (item: Pick<RemainingGaugeItem, 'remaining' | 'bound'>): number =>
  item.bound > 0 ? item.remaining / item.bound : 0;

/* ---------------------------------------------------------------- */
/* StreakPanel — one endpoint, two entity kinds                       */
/* ---------------------------------------------------------------- */

export type PeriodOutcome = 'met' | 'failed' | 'shielded' | 'paused' | 'none';

export interface StreakPanelItem {
  entity_kind: 'habit' | 'allowance';
  entity_id: number;
  name: string;
  area_id: number;
  pinned: boolean;
  breached: boolean;
  current_streak?: number;
  shields_held?: number;
  best_streak?: number;
  period_outcomes?: PeriodOutcome[];
}

/* ---------------------------------------------------------------- */
/* FilteredList / QueueCount                                          */
/* ---------------------------------------------------------------- */

export interface ItemRow {
  id: number;
  kind: string;
  body: string;
  area_id: number | null;
  status: string;
  due_date: string | null;
  created_at: string;
}

export interface QueueCountResponse {
  count: number;
  empty: EmptyState | null;
}

/* ---------------------------------------------------------------- */
/* GoalProgress / MeasureChart                                        */
/* ---------------------------------------------------------------- */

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
  pinned: boolean;
  rung: string;
  fraction: Fraction | null;
  linked: {
    habits: LinkedEntity[];
    allowances: LinkedEntity[];
    tasks: LinkedEntity[];
  };
}

export interface ReadingRow {
  id: number;
  amount: number;
  occurred_on: string;
  note: string | null;
}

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
}

/* ---------------------------------------------------------------- */
/* Heatmap / ProgressionBadge / AreaShare                              */
/* ---------------------------------------------------------------- */

export type MarkState = 'none' | 'miss' | 'part' | 'met' | 'shield' | 'pause';

export interface HeatmapDay {
  date: string;
  state: MarkState;
}

export interface ProgressionBadgeResponse {
  level: number;
  xp_high_water: number;
}

export type AreaShareResponse =
  | {
      applicable: true;
      area_id: number;
      share: Fraction;
      top_rival_area_id: number | null;
      top_rival_share: Fraction | null;
    }
  | { applicable: false; reason?: string; empty?: EmptyState };

/* ---------------------------------------------------------------- */
/* Views / pinning                                                    */
/* ---------------------------------------------------------------- */

export interface SavedView {
  id: number;
  name: string;
  all_areas: boolean;
  area_ids: number[];
  created_at: string;
}

export type PinnableKind = 'habit' | 'allowance' | 'goal' | 'area';

/* ---------------------------------------------------------------- */
/* Areas — a small, dedicated read endpoint (GET /areas,
   api_routes/areas.py) rather than a ninth widget, mirroring the
   read-only style of the other nine. */
/* ---------------------------------------------------------------- */

export interface AreaRow {
  id: number;
  name: string;
  pinned: boolean;
}
