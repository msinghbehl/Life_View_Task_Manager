import type { PeriodOutcome, RemainingGaugeItem, StreakPanelItem } from '../../lib/types';
import { loggedAmount, loggedFillFraction } from '../../lib/types';
import { formatAmount } from '../../lib/units';

/** What an Area page row needs to draw a Habit or Allowance that is
 * reached by id -- the all-Areas widget reads, joined client-side to a
 * Goal's `linked` ids (LVTM-0019 removes linked items from the Area-scoped
 * lists, so the Goal block has to fetch them another way). */
export interface RowLookup {
  habitOutcomes: Map<number, PeriodOutcome[]>;
  habitNow: Map<number, StreakPanelItem>;
  allowanceOutcomes: Map<number, PeriodOutcome[]>;
  allowanceNow: Map<number, StreakPanelItem>;
  gauges: Map<number, RemainingGaugeItem>;
}

export interface HabitText {
  /** Schedule line under the name, when the data knows one. */
  sub: string | null;
  /** The streak figure; `null` while the current-state read is in flight,
   * never a fabricated 0. */
  streak: { lead: string | null; text: string } | null;
}

/** ⚠️ Mirrors Today's rule (ticket 48): an n-per-week Habit shows its
 * progress through the week, because its streak stays 0 until the week is
 * satisfied and "0" after a gym visit reads as "that did not register". */
export function habitText(now: StreakPanelItem | undefined): HabitText {
  if (!now || !now.period_required) return { sub: null, streak: null };
  const done = now.period_done ?? 0;
  if (now.cadence === 'week') {
    return {
      sub: `${now.period_required}× a week`,
      streak: { lead: String(done), text: `of ${now.period_required} this week` },
    };
  }
  return { sub: null, streak: { lead: String(now.current_streak ?? 0), text: 'in a row' } };
}

export interface AllowanceText {
  sub: string;
  main: string;
  small: string;
  state: 'ok' | 'met' | 'breach';
  fill: number;
}

/** Plain wording for a gauge: how much is left, then what has been logged
 * against what -- not "2,200 cal day / 0 cal in max". */
export function allowanceText(g: RemainingGaugeItem): AllowanceText {
  const over = g.remaining < 0;
  const cap = g.direction === 'cap';
  const unit = g.unit;
  const buffer = g.buffer > 0 ? ` · ${formatAmount(g.buffer, unit)} buffer` : '';
  const small = `${formatAmount(loggedAmount(g), unit)} of ${formatAmount(g.bound, unit)} logged${buffer}`;
  const sub = `${cap ? 'cap' : 'floor'} · per ${g.period}${g.paused ? ' · paused' : ''}`;
  if (cap) {
    return {
      sub,
      small,
      main: over ? `${formatAmount(-g.remaining, unit)} over` : `${formatAmount(g.remaining, unit)} left`,
      state: over ? 'breach' : 'ok',
      fill: loggedFillFraction(g),
    };
  }
  return {
    sub,
    small,
    main: g.remaining > 0 ? `${formatAmount(g.remaining, unit)} to go` : '✓ met',
    state: g.remaining > 0 ? 'ok' : 'met',
    fill: loggedFillFraction(g),
  };
}
