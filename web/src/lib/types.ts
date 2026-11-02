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
  /** The daily buffer for what never gets logged (ticket 69) — 0 for
   * every Allowance except the one(s) it is actually set on. Already
   * subtracted out of `remaining`/`breached` server-side
   * (`core.allowance_log.remaining`); carried separately here purely so
   * the UI can draw it *as a buffer* — a band before the bound — rather
   * than back-computing it from two numbers that have already been
   * combined. */
  buffer: number;
  pace: Fraction | null;
  breached: boolean;
  /** Not owed for the current period — this entity's own pause, or a
   * whole-day freeze (ticket 87). ⚠️ Independent of `breached`/met: a
   * paused period satisfied anyway still folds to MET. */
  paused: boolean;
  /** Days frozen in the last 30 (ticket 98) — see `StreakPanelItem`. */
  frozen_days_30d?: number;
  /** Days frozen in the current CALENDAR month (ticket 117). The 30-day
   * figure never resets — it only drops days off the back — so "when
   * does this clear?" had no answer. */
  frozen_days_this_month?: number;

  /** Why it is paused, and whether this row can undo it (ticket 119).
   * ⚠️ `pause_undoable_here` is computed server-side: three different
   * things pause a period and only an own pause is voidable here, so a
   * client re-deriving it would drift from `core`'s rule. */
  pause_id?: number | null;
  pause_undoable_here?: boolean;
  pause_day_frozen?: boolean;
  pause_rest_day?: boolean;
  /** The last day of the period in force and the day the next begins
   * (ticket 117). ⚠️ An Allowance week is a FIXED Sunday-start calendar
   * week while an n-per-week Habit anchors to its own start day
   * (LVTM-0008); on a Sunday the two are maximally out of phase, so both
   * rows have to say it or the difference reads as a bug. */
  period_end?: string;
  period_resets_on?: string;
  pinned: boolean;
}

/** How full a `GaugeRow`'s bar should read — **what you have logged**,
 * `1 − remaining / bound`, clamped to [0, 1].
 *
 * ⚠️ It used to be `remaining / bound`, which rendered an untouched
 * 2500-calorie Cap as a completely full bar that then *drained* as you
 * ate. Read by anyone who has seen a progress bar, that says you have
 * already consumed 2500. The earlier version was fixing a different bug
 * (a fixed half-full guess when `pace` was null) and picked the
 * denominator that made an untouched gauge look "complete"; it solved
 * that and introduced this.
 *
 * ⚠️ The same formula serves a Cap and a Floor, which looks wrong and
 * is not: `remaining` is "left before the ceiling" for a Cap and "left
 * before the minimum" for a Floor, so `bound − remaining` is consumed in
 * one and contributed in the other — in both, the thing you actually
 * did. The directions differ in what a *full* bar means, which is a
 * colour decision made in `gauge-row.css`, not a geometry one. */
/** How much has been logged against an Allowance this period —
 * consumed for a Cap, contributed for a Floor. `bound − remaining` in
 * both directions, for the reason `loggedFillFraction` explains.
 *
 * ⚠️ Ticket 69: `remaining` now has the buffer already subtracted out
 * server-side (`core.allowance_log.remaining`), so `bound − remaining`
 * alone would read as `consumed + buffer` — overstating what was
 * actually logged by exactly the buffer, the one number this function
 * exists to report honestly. Adding `buffer` back cancels it out; for
 * any Allowance with no buffer (`buffer === 0`) this is byte-identical
 * to the pre-ticket formula.
 *
 * ⚠️ Clamped at 0 so an over-budget Cap (negative `remaining`) reports
 * more consumed than its bound rather than something nonsensical, and
 * never a negative "done". */
export const loggedAmount = (
  item: Pick<RemainingGaugeItem, 'remaining' | 'bound' | 'buffer'>
): number => Math.max(0, item.bound - item.remaining - item.buffer);

export const loggedFillFraction = (
  item: Pick<RemainingGaugeItem, 'remaining' | 'bound' | 'buffer'>
): number =>
  item.bound > 0
    ? Math.min(1, Math.max(0, 1 - (item.remaining + item.buffer) / item.bound))
    : 0;

/** Where the buffer band starts, as a fraction of `bound` — the point
 * past which logging more counts against the reserved margin rather
 * than real room (ticket 69). `1` (an empty, invisible band) for any
 * Allowance with no buffer set; clamped to `0` for the degenerate case
 * of a buffer at or beyond the bound itself, which draws as a band
 * covering the entire bar rather than overflowing past its left edge. */
export const bufferBandStart = (item: Pick<RemainingGaugeItem, 'bound' | 'buffer'>): number =>
  item.bound > 0 ? Math.min(1, Math.max(0, 1 - item.buffer / item.bound)) : 1;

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
  /** Not owed for the current period — this entity's own pause, or a
   * whole-day freeze (ticket 87). ⚠️ Independent of `breached`/met: a
   * paused period satisfied anyway still folds to MET. */
  paused: boolean;
  /** Days frozen in the last 30 (ticket 98). ⚠️ Rendered beside the
   * streak on purpose: a 13-day streak with 6 frozen days in it is not a
   * 13-day streak, and the count is the only thing that says so. A
   * freeze button whose use is invisible IS the save-from-slip-up button
   * it was meant not to be. */
  frozen_days_30d?: number;
  /** Habit only, `window=today`: the last day of the period in force,
   * and the day the next one begins (ticket 116).
   *
   * ⚠️ An n-per-week Habit's week is anchored to its own `start_date`
   * (LVTM-0008), so two Habits created on different weekdays reset on
   * different days, and neither matches the Sunday-start week that
   * weekly Allowances and the heatmap use. The row has to say so — `4/3`
   * alone makes a deliberate difference look like a bug. */
  period_end?: string;
  period_resets_on?: string;
  /** Days frozen in the current calendar month (ticket 117). */
  frozen_days_this_month?: number;
  /** Why it is paused, and whether this row can undo it (ticket 119).
   * ⚠️ `pause_undoable_here` is computed server-side: three different
   * things pause a period and only an own pause is voidable here, so a
   * client re-deriving it would drift from `core`. */
  pause_id?: number | null;
  pause_undoable_here?: boolean;
  pause_day_frozen?: boolean;
  pause_rest_day?: boolean;

  current_streak?: number;
  shields_held?: number;
  best_streak?: number;
  period_outcomes?: PeriodOutcome[];
  /** Habit only, `window=today`: is there a live Completion for TODAY.
   *
   * ⚠️ Not the same question as `period_done >= period_required`, and
   * the difference is the whole of ticket 102. For a daily Habit the two
   * coincide; for a 3-per-week Habit sitting at 3/3 the period is
   * satisfied while today may well be empty. Deriving the tick from the
   * period made it read as ticked on an untouched day and, worse, made
   * its click *untick* — so a fourth gym session could never be logged. */
  done_today?: boolean;
  /** Habit only, `window=today`. `"day"` for a weekday-set Habit and
   * `"week"` for an n-per-week one — what lets Today group daily and
   * weekly commitments apart, and what decides whether a streak or a
   * `2/3 this week` figure is the useful number to show. */
  cadence?: 'day' | 'week';
  /** Completions in the current period, and how many it needs.
   * `period_required === 0` means nothing is due today, which is not the
   * same as due-and-unmet and must not be drawn as an obligation. */
  period_done?: number;
  period_required?: number;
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

/** The UI's shape vocabulary — what `Mark` draws and what `mark.css`
 * keys its six shapes off. */
export type MarkState = 'none' | 'miss' | 'part' | 'met' | 'shield' | 'pause';

/** ⚠️ What the SERVER sends, which is a different vocabulary:
 * `core.economy.heatmap.MarkState`'s own six values. These are the domain's
 * names, and they are not interchangeable with the UI's.
 *
 * `HeatmapDay.state` used to be typed `MarkState`, which was simply
 * false — and it is why nothing caught the bug. TypeScript happily
 * accepted `all_satisfied` flowing into a `Mark`, `data-s="all_satisfied"`
 * matched no rule in `mark.css`, and every cell rendered at the correct
 * 29×29px with no background and no border. The whole consistency grid
 * had been invisible since it shipped. */
export type HeatmapState =
  | 'nothing_due'
  | 'none_met'
  | 'partial'
  | 'all_satisfied'
  | 'shielded'
  | 'paused';

/** The one translation between them. `StreakStrip` has had the
 * equivalent (`OUTCOME_TO_MARK`) for period outcomes since it shipped;
 * the heatmap needed the same and never got one. */
export const HEATMAP_STATE_TO_MARK: Record<HeatmapState, MarkState> = {
  nothing_due: 'none',
  none_met: 'miss',
  partial: 'part',
  all_satisfied: 'met',
  shielded: 'shield',
  paused: 'pause',
};

export interface HeatmapDay {
  date: string;
  state: HeatmapState;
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
