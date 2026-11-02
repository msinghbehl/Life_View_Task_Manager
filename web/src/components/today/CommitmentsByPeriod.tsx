import '../ui/layout.css';
import { useState } from 'react';
import { GaugeRow } from '../ui/GaugeRow';
import { LogEntrySheet } from '../forms/LogEntrySheet';
import { useFilteredList, useRemainingGauge, useStreakPanel } from '../../hooks/useWidgets';
import { TaskRow } from './TaskRow';
import { FreezeButton } from './FreezeButton';
import { HabitTick } from './HabitTick';
import { EntriesForAllowance } from './EntriesForAllowance';
import { todayIso } from '../../lib/dates';
import { EmptyState, EmptyStateFromServer } from '../ui/EmptyState';
import { bufferBandStart, loggedAmount, loggedFillFraction } from '../../lib/types';
import { TrainEntryLink } from '../training/TrainEntryLink';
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
function gaugeResetLabel(gauges: RemainingGaugeItem[]): string {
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
function habitGroupResetLabel(habits: StreakPanelItem[]): string {
  const weekly = habits.filter((h) => h.cadence === 'week' && h.period_resets_on);
  if (weekly.length === 0) return '';
  const resets = new Set(weekly.map((h) => h.period_resets_on));
  if (resets.size !== 1) return '';
  const d = new Date(`${[...resets][0]}T00:00:00`);
  return ` · resets ${d.toLocaleDateString(undefined, { weekday: 'short' })}`;
}

function resetsSuffix(h: StreakPanelItem): string {
  if (h.cadence !== 'week' || !h.period_resets_on) return '';
  const d = new Date(`${h.period_resets_on}T00:00:00`);
  return ` · resets ${d.toLocaleDateString(undefined, { weekday: 'short' })}`;
}


/**
 * Today's commitments, grouped by **cadence** rather than by entity type
 * (ticket 48).
 *
 * ⚠️ This replaces the old `Gauges` + `Habits` split, which sorted by
 * what a thing *is* rather than by when it is due — so a daily calorie
 * cap sat next to a monthly savings floor, and a daily habit was in a
 * different section from the daily allowance it belongs beside. Fourteen
 * gauges and fifteen habits in two undifferentiated lists is a wall.
 *
 * The user reads this page to answer "what do I still owe *today*", so
 * the day/week/month boundary is the one that matters and habits and
 * allowances belong together inside each.
 *
 * ⚠️ Still one scope, still `window=today`, still no range control —
 * LVTM-0020 keeps `Today` acting and `Growth` reviewing, and this
 * changes only how the same live figures are ordered on the page.
 */

const GROUPS = [
  { key: 'day', label: 'Today' },
  { key: 'week', label: 'This week' },
  { key: 'month', label: 'This month' },
] as const;

interface CommitmentsByPeriodProps {
  /** Report on a PAST day instead of today (ticket 104). Absent on
   * `Today`, which LVTM-0020 fixes at `window=today` with no range
   * control — the historical read lives on the review side.
   *
   * ⚠️ Passing this also puts the section in **read-mostly** mode: a
   * past day's verdict is closed, so writing there is a Backfill or a
   * Correction (LVTM-0025), not the same act as ticking today. The
   * freeze control disappears entirely — it refuses past days anyway
   * (ticket 84), and offering a button that always refuses is worse
   * than offering none. */
  asOf?: string;
}

export function CommitmentsByPeriod({ asOf }: CommitmentsByPeriodProps = {}) {
  const day = asOf ?? todayIso();
  const past = asOf !== undefined;
  const {
    data: gauges,
    isLoading: gaugesLoading,
    isError: gaugesError,
  } = useRemainingGauge({ all_areas: true }, asOf);
  const {
    data: habits,
    isLoading: habitsLoading,
    isError: habitsError,
  } = useStreakPanel({ all_areas: true }, 'habit', 'today', asOf);
  // Tasks due today belong IN today, not in a separate section at the
  // bottom of the page. "What do I owe today" is one question.
  const { data: dueToday } = useFilteredList(
    { all_areas: true },
    // ⚠️ `all`, not `Open`. Completing a Task used to make it vanish,
    // which is poor feedback and makes "1 of 5 done" impossible to show:
    // the finished ones are exactly what the counter needs to count.
    { status: 'all', window: 'today', sort: 'urgency' },
    asOf,
  );
  const [logTarget, setLogTarget] = useState<{ id: number; name: string; unit: string } | null>(
    null,
  );
  // ⚠️ One open row at a time. Today is already a long page (ticket 53);
  // letting every gauge expand at once would bury the thing being looked
  // for under the rows either side of it.
  const [openEntries, setOpenEntries] = useState<number | null>(null);
  // ⚠️ Only the day group opens. `Today` grew to ~32 rows once week and
  // month joined it, which is the "too busy" the user hit.
  //
  // A fourth bottom-bar tab was the obvious alternative and is refused
  // here: LVTM-0020 fixes the bar at three slots (Today · Growth ·
  // Areas), and a weekly Allowance is not a *review* surface — its
  // current period is live right now, which is `Today`'s own job. The
  // page stays one page; the horizons you are not acting on this minute
  // are folded away with their counters still visible.
  const [open, setOpen] = useState<Record<string, boolean>>({ day: true });

  if (gaugesLoading || habitsLoading) return null;

  // ⚠️ A failure here used to `return null`, so `Today`'s main section
  // simply vanished — no error, no empty state, just a page missing its
  // largest block. Ticket 21 settled the four empty/failure states as a
  // required, shared component precisely so a failure can never render as
  // absence, and the regrouping in ticket 57 dropped that branch when it
  // replaced `GaugesSection`.
  //
  // ⚠️ The server's own `empty` envelope is honoured when it sends one:
  // it distinguishes `empty-and-broken` from `unreachable`, and only the
  // server knows which (ticket 21 D1 — broken borrows `--bad`,
  // unreachable stays neutral and names Tailscale).
  if (gaugesError || habitsError || !gauges || !habits) {
    return (
      <section className="section" aria-labelledby="commitments-broken-heading">
        <h2 className="eyebrow" id="commitments-broken-heading">
          <span>Today</span>
        </h2>
        <EmptyState
          kind="empty-and-broken"
          title="Couldn't load this"
          body="Today's commitments couldn't be fetched."
        />
      </section>
    );
  }

  // ⚠️ A *failure* envelope surfaces even when the other half loaded
  // fine, because half a section rendering normally is precisely how a
  // failure disguises itself as absence — the user sees their habits and
  // never learns the gauges are missing. `empty-and-correct` /
  // `empty-and-complete` are the opposite case: they are legitimate
  // states, so they only take over the section when there is genuinely
  // nothing else in it.
  const failure = [gauges.empty, habits.empty].find(
    (e) => e?.reason === 'empty-and-broken',
  );
  const benign = gauges.empty ?? habits.empty;
  // ⚠️ "Nothing else in it" includes Tasks due today: they render in the
  // `day` group below, and leaving them out of this test hid a due Task
  // behind "No Allowances in this scope yet" on any day with no Habits
  // or Allowances (LVTM-0021: Today truncates nothing).
  const nothingDue = (dueToday?.items.length ?? 0) === 0;
  const serverEmpty =
    failure ??
    (gauges.items.length === 0 && habits.items.length === 0 && nothingDue ? benign : undefined);
  if (serverEmpty) {
    return (
      <section className="section" aria-labelledby="commitments-empty-heading">
        <h2 className="eyebrow" id="commitments-empty-heading">
          <span>Today</span>
        </h2>
        <EmptyStateFromServer
          reason={serverEmpty.reason}
          message={serverEmpty.message}
          fixAction={serverEmpty.fix_action}
        />
      </section>
    );
  }

  return (
    <>
      {GROUPS.map(({ key, label }) => {
        // A Habit has no "month" cadence — only Allowances do — so that
        // group is allowances-only, and renders nothing when empty
        // rather than showing a heading over a void.
        const groupHabits = habits.items.filter((h) => h.cadence === key);
        const groupGauges = gauges.items.filter((g) => g.period === key);
        const groupTasks = key === 'day' ? (dueToday?.items ?? []) : [];
        const total = groupHabits.length + groupGauges.length + groupTasks.length;
        if (total === 0) return null;

        // ⚠️ Both Allowance directions count as achieved, at opposite
        // ends of the same bar (ticket 55, user decision — this reverses
        // 52 D2, which had excluded Caps on the argument that you cannot
        // "complete" a limit).
        //
        // The reversal is right: staying under a ceiling IS the thing
        // succeeding, and unlike a Floor it is true at every moment
        // rather than only once a threshold is crossed. A Cap counts
        // while `remaining >= 0`; a Floor counts only once it has
        // reached its minimum (`remaining <= 0`). Same comparison,
        // opposite sign, because the bound means opposite things.
        const habitsDone = groupHabits.filter(
          (h) =>
            (h.period_required ?? 0) > 0 &&
            !h.paused &&
            (h.period_done ?? 0) >= (h.period_required ?? 0),
        ).length;
        // ⚠️ A paused Habit is not DUE, so it leaves the denominator —
        // otherwise "8/11 done" would keep counting something the user
        // has explicitly set aside, and the count would never reach its
        // total however much they did.
        const habitsDue = groupHabits.filter(
          (h) => (h.period_required ?? 0) > 0 && !h.paused,
        ).length;
        const tasksDone = groupTasks.filter((i) => i.status === 'Done').length;
        const gaugesOk = groupGauges.filter(
          (g) => !g.paused && (g.direction === 'cap' ? g.remaining >= 0 : g.remaining <= 0),
        ).length;
        // ⚠️ Paused gauges leave the denominator for the same reason
        // paused Habits do: a counter that includes what you have set
        // aside can never reach its own total.
        const gaugesDue = groupGauges.filter((g) => !g.paused).length;
        const over = groupGauges.filter((g) => g.direction === 'cap' && g.remaining < 0).length;

        const isOpen = open[key] ?? false;
        return (
          <section className="section" key={key} aria-labelledby={`period-${key}`}>
            <h2 className="eyebrow" id={`period-${key}`}>
              <button
                type="button"
                className="eyebrow__toggle"
                aria-expanded={isOpen}
                onClick={() => setOpen((o) => ({ ...o, [key]: !isOpen }))}
              >
                <span className="eyebrow__caret" aria-hidden="true">
                  {isOpen ? '▾' : '▸'}
                </span>
                {label}
              </button>
              <span className="n">
                {habitsDone + tasksDone + gaugesOk}/
                {habitsDue + groupTasks.length + gaugesDue} done
              </span>
            </h2>

            {isOpen && groupHabits.length > 0 && (
              <>
                <p className="subhead">
                  {/* ⚠️ Ticket 118 — stated once here when every weekly
                      Habit in the group agrees, instead of suffixed onto
                      each of six identical rows. Falls back to per-row
                      the moment they diverge (see
                      `habitGroupResetLabel`). */}
                  <span>Habits{habitGroupResetLabel(groupHabits)}</span>
                  <span className="num">
                    {habitsDone}/{habitsDue} done
                  </span>
                </p>
              <ul className="rows">
                {groupHabits.map((h) => {
                  const done = h.period_done ?? 0;
                  const required = h.period_required ?? 0;
                  // ⚠️ `required === 0` is "nothing due", not "unmet"
                  // (LVTM-0022's own distinction). It must not read as an
                  // outstanding obligation.
                  const notDue = required === 0;
                  // ⚠️ Ticket 102. `complete` is "this PERIOD is
                  // satisfied"; `doneToday` is "I logged one TODAY".
                  // They coincide for a daily Habit and diverge for an
                  // n-per-week one, so the row's *state* reads from the
                  // period while the *tick* reads from today — a tick
                  // driven by the period showed as ticked on an untouched
                  // day and flipped its own click to untick, making a
                  // fourth gym session in a 3/week Habit unloggable.
                  const complete = !notDue && done >= required;
                  const doneToday = h.done_today ?? complete;
                  return (
                    <li
                      key={h.entity_id}
                      className="habit-row"
                      data-done={complete ? 'yes' : 'no'}
                      data-paused={h.paused ? 'yes' : undefined}
                    >
                      {/* ⚠️ The tick leads the row, exactly as a Task's
                          does (ticket 50), so the two kinds of "done"
                          share one column and the page scans down a
                          single line of checkboxes rather than two. A
                          period that is not SCHEDULED gets the blank
                          slot, because there is no period to log against.

                          ⚠️ A PAUSED period is not that (ticket 115). It
                          exists, it is simply not owed — and LVTM-0024's
                          "met wins over paused" means logging it still
                          closes MET and still earns. Folding `paused`
                          into `notDue` removed the tick on every rest
                          day, so the one thing a rest day explicitly
                          promises ("I still want to do some of these and
                          earn from it") was the one thing it prevented.
                          This is LVTM-0022's `nothing_due != paused`
                          applied to the control. */}
                      <HabitTick
                        habitId={h.entity_id}
                        day={day}
                        done={doneToday}
                        name={h.name}
                        notDue={notDue}
                      />
                      <span className="row-name">{h.name}</span>
                      {/* Ticket 107: the one named entry point into
                          `/train` on this page. Renders nothing unless a
                          live, active Program is actually linked to this
                          Habit (TrainEntryLink's own guard) -- most
                          Habits are not "Gym" and must not grow a dead
                          link. */}
                      {!past && <TrainEntryLink habitId={h.entity_id} />}
                      {/* ⚠️ A word, not a colour alone — the same reason
                          the heatmap encodes by shape (LVTM-0022). */}
                      {h.paused && (
                        <span className="row-paused" title="Not due today — paused">
                          paused
                        </span>
                      )}
                      {(h.shields_held ?? 0) > 0 && (
                        <span className="row-badge" title="Shields held">
                          🛡 <span className="num">{h.shields_held}</span>
                        </span>
                      )}
                      {/* ⚠️ Ticket 98. Sits beside the streak on
                          purpose: the freeze count is only honest where
                          it can be read against the number it protected. */}
                      {!past && (
                      <FreezeButton
                        kind="habit"
                        entityId={h.entity_id}
                        day={day}
                        name={h.name}
                        paused={!!h.paused}
                        pauseId={h.pause_id}
                        pauseUndoableHere={h.pause_undoable_here}
                        pauseDayFrozen={h.pause_day_frozen}
                        pauseRestDay={h.pause_rest_day}
                        frozenDaysThisMonth={h.frozen_days_this_month}
                      />
                      )}
                      <span className="row-age num">
                        {notDue
                          ? '—'
                          : /* ⚠️ For an n-per-week Habit the streak is 0
                               until the week is satisfied (ticket 37 D2),
                               so "streak 0" after a gym visit reads as
                               "that did not register". Show the progress
                               that is actually moving.

                               ⚠️ Past the target it keeps counting rather
                               than pinning at `required` (ticket 102):
                               4/3 is the honest record of a fourth gym
                               session, and clamping it would hide the
                               very thing the user could not log. */
                            h.cadence === 'week'
                            ? `${done}/${required}${
                                habitGroupResetLabel(groupHabits) ? '' : resetsSuffix(h)
                              }`
                            : complete
                              ? `✓ ${h.current_streak ?? 0}d`
                              : `${h.current_streak ?? 0}d`}
                      </span>
                    </li>
                  );
                })}
              </ul>
              </>
            )}

            {isOpen && groupGauges.length > 0 && (
              <>
                <p className="subhead">
                  {/* ⚠️ Ticket 118. The reset belongs HERE, not on each
                      row. Every Allowance in a period group shares the
                      same fixed calendar boundary (LVTM-0008), so the
                      row repeated one fact N times — and
                      `.gauge-row__per` is a 34px two-line column, so the
                      third token overflowed into the FREEZE button and
                      rendered `RESETS NOV 1FREEZE`. A heading has the
                      room the row does not. */}
                  <span>Allowances{gaugeResetLabel(groupGauges)}</span>
                  <span className="num">
                    {/* Every Allowance is now countable, so the ratio
                        covers the whole list and needs no qualifier —
                        the mismatch that forced "floors met" is gone. */}
                    {gaugesOk}/{gaugesDue} ok
                    {over > 0 && ` · ${over} over`}
                  </span>
                </p>
              <ul className="rows">
                {groupGauges.map((g) => (
                  <GaugeRow
                    key={g.allowance_id}
                    /* ⚠️ Expanding shows what was LOGGED, with the
                       control that takes a row back. The row had `+` and
                       nothing else, so its only affordance could make the
                       number bigger and never smaller (ticket 90). */
                    expanded={openEntries === g.allowance_id}
                    onToggleEntries={() =>
                      setOpenEntries((cur) => (cur === g.allowance_id ? null : g.allowance_id))
                    }
                    entries={
                      openEntries === g.allowance_id ? (
                        <EntriesForAllowance allowanceId={g.allowance_id} day={day} />
                      ) : null
                    }
                    name={g.name}
                    remaining={g.remaining}
                    unit={g.unit}
                    period={g.period}
                    breached={g.breached}
                    paused={g.paused}
                    pace={g.pace}
                    fillFraction={loggedFillFraction(g)}
                    logged={loggedAmount(g)}
                    buffer={g.buffer}
                    bufferBandStart={bufferBandStart(g)}
                    direction={g.direction}
                    onLog={() =>
                      setLogTarget({ id: g.allowance_id, name: g.name, unit: g.unit })
                    }
                    freeze={
                      past ? null : (
                      <FreezeButton
                        kind="allowance"
                        entityId={g.allowance_id}
                        day={day}
                        name={g.name}
                        paused={!!g.paused}
                        pauseId={g.pause_id}
                        pauseUndoableHere={g.pause_undoable_here}
                        pauseDayFrozen={g.pause_day_frozen}
                        pauseRestDay={g.pause_rest_day}
                        frozenDaysThisMonth={g.frozen_days_this_month}
                      />
                      )
                    }
                  />
                ))}
              </ul>
              </>
            )}

            {isOpen && groupTasks.length > 0 && (
              <>
                <p className="subhead">
                  <span>Tasks</span>
                  <span className="num">
                    {tasksDone}/{groupTasks.length} done
                  </span>
                </p>
                <ul className="rows">
                  {groupTasks.map((item) => (
                    <TaskRow
                      key={item.id}
                      id={item.id}
                      body={item.body}
                      areaId={item.area_id}
                      completable={item.kind === 'Task'}
                      done={item.status === 'Done'}
                    />
                  ))}
                </ul>
              </>
            )}
          </section>
        );
      })}

      {logTarget && (
        <LogEntrySheet
          allowanceId={logTarget.id}
          allowanceName={logTarget.name}
          allowanceUnit={logTarget.unit}
          onClose={() => setLogTarget(null)}
        />
      )}
    </>
  );
}
