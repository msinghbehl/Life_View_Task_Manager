import type { RemainingGaugeItem, StreakPanelItem } from '../../lib/types';

/** `· resets Mon` for a weekly Habit (ticket 116).
 *
 * ⚠️ An n-per-week Habit's week is anchored to its own `start_date`
 * (LVTM-0008), so two Habits created on different weekdays reset on
 * different days — and neither matches the Sunday-start week that weekly
 * Allowances and the heatmap use. That is deliberate and it was
 * invisible: the row said `4/3` and nothing about when the 3 resets, so a
 * considered design read as a bug.
 *
 * ⚠️ Only for `week` rows. A daily Habit resets at midnight like
 * everything else; saying so on every row would bury the one case where
 * it matters.
 *
 * ⚠️ Parsed as LOCAL midnight, never `new Date(iso)`, which is UTC and
 * would name the wrong weekday west of Greenwich — the defect ticket 56
 * fixed in `todayIso`, which this suite has already re-learned once.
 */
/** `· resets Sun` for a whole Allowance group (ticket 118).
 *
 * ⚠️ Every Allowance in a period group shares one fixed calendar
 * boundary, so this is stated once per group rather than once per row.
 * Returns nothing when the group disagrees — which cannot happen today
 * and must not silently claim otherwise if it ever does.
 *
 * ⚠️ `day` says nothing: it resets every midnight like everything else,
 * and naming a weekday there implies it were weekly — the error shipped
 * in 117 as `Fruit portions · day · resets Mon`. */
export function gaugeResetLabel(gauges: RemainingGaugeItem[]): string {
  const period = gauges[0]?.period;
  if (!period || period === 'day') return '';
  const resets = new Set(gauges.map((g) => g.period_resets_on).filter(Boolean));
  if (resets.size !== 1) return '';
  const iso = [...resets][0] as string;
  // Local midnight, never `new Date(iso)` — UTC would name the wrong day
  // west of Greenwich (the defect ticket 56 fixed in `todayIso`).
  const d = new Date(`${iso}T00:00:00`);
  const when =
    period === 'month'
      ? d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
      : d.toLocaleDateString(undefined, { weekday: 'short' });
  return ` · resets ${when}`;
}

/** `· resets Mon` for a whole Habit group, when they agree (ticket 118).
 *
 * ⚠️ Unlike an Allowance, an n-per-week Habit's week is anchored to its
 * OWN start_date (LVTM-0008), so two Habits really can reset on
 * different days. When they all agree — the normal case, and true of
 * every Habit here — stating it once on the heading beats repeating it
 * on six rows. When they disagree the heading says nothing and each row
 * carries its own, because a heading that spoke for all of them would
 * then be lying about some. */
export function habitGroupResetLabel(habits: StreakPanelItem[]): string {
  const weekly = habits.filter((h) => h.cadence === 'week' && h.period_resets_on);
  if (weekly.length === 0) return '';
  const resets = new Set(weekly.map((h) => h.period_resets_on));
  if (resets.size !== 1) return '';
  const d = new Date(`${[...resets][0]}T00:00:00`);
  return ` · resets ${d.toLocaleDateString(undefined, { weekday: 'short' })}`;
}
