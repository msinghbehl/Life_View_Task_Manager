import '../ui/layout.css';
import { useState } from 'react';
import { LogEntrySheet } from '../forms/LogEntrySheet';
import { useFilteredList, useRemainingGauge, useStreakPanel } from '../../hooks/useWidgets';
import { TaskRow } from './TaskRow';
import { commitmentCounts } from './commitmentCounts';
import { TodayHabitRow } from './TodayHabitRow';
import { AllowanceGaugeRow } from './AllowanceGaugeRow';
import { todayIso } from '../../lib/dates';
import { EmptyState, EmptyStateFromServer } from '../ui/EmptyState';
import { gaugeResetLabel, habitGroupResetLabel } from './resetLabels';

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
  /** What Today's Countdown block shows instead (147c D7; LVTM-0019 per
   * surface), straight from the one `/countdown` read: never recomputed
   * here from the link set. */
  absorbed?: { habitIds: number[]; allowanceIds: number[] };
}

export function CommitmentsByPeriod({ asOf, absorbed }: CommitmentsByPeriodProps = {}) {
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
  // The Allowances' streaks, for the chip on each gauge row.
  const { data: allowanceStreaks } = useStreakPanel({ all_areas: true }, 'allowance', 'today', asOf);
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
  // ⚠️ Only the day group opens: `Today` grew to ~32 rows once week and
  // month joined it. A fourth bottom-bar tab is refused (LVTM-0020 fixes
  // three slots) because a weekly Allowance's current period is live
  // now, which is `Today`'s own job.
  const [open, setOpen] = useState<Record<string, boolean>>({ day: true });

  if (gaugesLoading || habitsLoading) return null;

  // ⚠️ A failure used to `return null`, so `Today`'s main section vanished
  // with no error or empty state. Ticket 21 made the four empty/failure
  // states a shared component so a failure can never render as absence;
  // the server's own `empty` envelope is honoured when it sends one
  // (broken borrows `--bad`, unreachable stays neutral).
  if (gaugesError || habitsError || !gauges || !habits) {
    return (
      <section className="section panel" aria-labelledby="commitments-broken-heading">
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
      <section className="section panel" aria-labelledby="commitments-empty-heading">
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
        const groupHabits = habits.items.filter(
          (h) => h.cadence === key && !absorbed?.habitIds.includes(h.entity_id),
        );
        const groupGauges = gauges.items.filter(
          (g) => g.period === key && !absorbed?.allowanceIds.includes(g.allowance_id),
        );
        const groupTasks = key === 'day' ? (dueToday?.items ?? []) : [];
        const total = groupHabits.length + groupGauges.length + groupTasks.length;
        if (total === 0) return null;

        // ⚠️ The counts are folded in `commitmentCounts` (shared with
        // Today's progress ring, so the two cannot disagree).
        const { habitsDone, habitsDue, tasksDone, gaugesOk, gaugesDue, over, done, due } =
          commitmentCounts(groupHabits, groupGauges, groupTasks);

        const isOpen = open[key] ?? false;
        return (
          <section className="section panel" key={key} aria-labelledby={`period-${key}`}>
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
                {done}/{due} done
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
                {groupHabits.map((h) => (
                  <TodayHabitRow
                    key={h.entity_id}
                    habit={h}
                    day={day}
                    past={past}
                    resetStatedOnce={habitGroupResetLabel(groupHabits) !== ''}
                  />
                ))}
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
                  <AllowanceGaugeRow
                    key={g.allowance_id}
                    gauge={g}
                    streak={allowanceStreaks?.items.find((a) => a.entity_id === g.allowance_id)}
                    day={day}
                    past={past}
                    expanded={openEntries === g.allowance_id}
                    onToggleEntries={() =>
                      setOpenEntries((cur) => (cur === g.allowance_id ? null : g.allowance_id))
                    }
                    onLog={() => setLogTarget({ id: g.allowance_id, name: g.name, unit: g.unit })}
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
