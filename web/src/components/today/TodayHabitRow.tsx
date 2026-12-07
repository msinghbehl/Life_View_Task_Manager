import { TrainEntryLink } from '../training/TrainEntryLink';
import { StreakRing } from '../streak/StreakRing';
import { streakView } from '../streak/streakModel';
import { HabitTick } from './HabitTick';
import { FrozenCount, RestingChip, RowMoreButton, RowSheets } from './RowSheets';
import { useRowSheet } from './useRowSheet';
import { freezeStateOf } from './freezeRules';
import type { StreakPanelItem } from '../../lib/types';

/** `· resets Mon` for a weekly Habit (ticket 116), when its group's
 * heading does not already say it. ⚠️ Parsed as LOCAL midnight, never
 * `new Date(iso)`, which is UTC and names the wrong weekday west of
 * Greenwich (the defect ticket 56 fixed in `todayIso`). */
function resetsSuffix(h: StreakPanelItem): string {
  if (h.cadence !== 'week' || !h.period_resets_on) return '';
  const d = new Date(`${h.period_resets_on}T00:00:00`);
  return ` · resets ${d.toLocaleDateString(undefined, { weekday: 'short' })}`;
}

interface TodayHabitRowProps {
  habit: StreakPanelItem;
  day: string;
  past: boolean;
  /** The group heading already says when the week resets. */
  resetStatedOnce: boolean;
}

/** One Habit on Today: tick, name, streak ring, `⋯`. */
export function TodayHabitRow({ habit: h, day, past, resetStatedOnce }: TodayHabitRowProps) {
  const [sheet, setSheet] = useRowSheet();
  const done = h.period_done ?? 0;
  const required = h.period_required ?? 0;
  // ⚠️ `required === 0` is "nothing due", not "unmet" (LVTM-0022).
  const notDue = required === 0;
  // ⚠️ Ticket 102. `complete` is "this PERIOD is satisfied"; `doneToday`
  // is "I logged one TODAY". They coincide for a daily Habit and diverge
  // for an n-per-week one, so the row's *state* reads from the period
  // while the *tick* reads from today. Driving the tick from the period
  // made a fourth gym session in a 3/week Habit unloggable.
  const complete = !notDue && done >= required;
  const doneToday = h.done_today ?? complete;
  const view = streakView(h, h.cadence ?? 'day', doneToday);
  const frozen = freezeStateOf(h);
  const restingWhy = h.pause_rest_day
    ? 'Not due today: a rest day'
    : h.pause_day_frozen
      ? 'Not due today: the whole day is frozen'
      : 'Not due today: frozen';
  return (
    <li
      className="habit-row"
      data-done={complete ? 'yes' : 'no'}
      data-paused={h.paused ? 'yes' : undefined}
    >
      {/* ⚠️ The tick leads the row, as a Task's does (ticket 50), so both
          kinds of "done" share one column. A period that is not SCHEDULED
          gets the blank slot. A PAUSED one keeps its tick (ticket 115):
          LVTM-0024's "met wins over paused" means logging it still closes
          MET and still earns. */}
      <HabitTick habitId={h.entity_id} day={day} done={doneToday} name={h.name} notDue={notDue} />
      <span className="row-name">
        {h.name}
        {h.cadence === 'week' && !notDue && !resetStatedOnce && (
          <small className="row-name__sub">{resetsSuffix(h).replace(' · ', '')}</small>
        )}
      </span>
      {/* Ticket 107: renders nothing unless a live, active Program is
          linked to this Habit. */}
      {!past && <TrainEntryLink habitId={h.entity_id} />}
      {h.paused ? <RestingChip why={restingWhy} /> : notDue ? <span className="row-age num">—</span> : (
        <StreakRing name={h.name} view={view} onOpen={() => setSheet('streak')} />
      )}
      {!past && <FrozenCount days={h.frozen_days_this_month} />}
      {!past && <RowMoreButton name={h.name} onOpen={() => setSheet('menu')} />}
      <RowSheets
        sheet={sheet} onSheet={setSheet} kind="habit" entityId={h.entity_id} name={h.name}
        day={day} freeze={frozen} view={notDue ? null : view} past={past} period={h.cadence ?? 'day'}
      />
    </li>
  );
}
