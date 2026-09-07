import '../ui/layout.css';
import { useState } from 'react';
import { GaugeRow } from '../ui/GaugeRow';
import { LogEntrySheet } from '../forms/LogEntrySheet';
import { useFilteredList, useRemainingGauge, useStreakPanel } from '../../hooks/useWidgets';
import { TaskRow } from './TaskRow';
import { loggedFillFraction } from '../../lib/types';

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

export function CommitmentsByPeriod() {
  const { data: gauges } = useRemainingGauge({ all_areas: true });
  const { data: habits } = useStreakPanel({ all_areas: true }, 'habit', 'today');
  // Tasks due today belong IN today, not in a separate section at the
  // bottom of the page. "What do I owe today" is one question.
  const { data: dueToday } = useFilteredList(
    { all_areas: true },
    { status: 'Open', window: 'today', sort: 'urgency' },
  );
  const [logTarget, setLogTarget] = useState<{ id: number; name: string; unit: string } | null>(
    null,
  );

  if (!gauges || !habits) return null;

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

        return (
          <section className="section" key={key} aria-labelledby={`period-${key}`}>
            <h2 className="eyebrow" id={`period-${key}`}>
              <span>{label}</span>
              <span className="n">{total}</span>
            </h2>

            {groupHabits.length > 0 && (
              <>
                <p className="subhead">
                  <span>Habits</span>
                  <span className="num">{groupHabits.length}</span>
                </p>
              <ul className="rows">
                {groupHabits.map((h) => {
                  const done = h.period_done ?? 0;
                  const required = h.period_required ?? 0;
                  // ⚠️ `required === 0` is "nothing due", not "unmet"
                  // (LVTM-0022's own distinction). It must not read as an
                  // outstanding obligation.
                  const notDue = required === 0;
                  const complete = !notDue && done >= required;
                  return (
                    <li key={h.entity_id} data-done={complete ? 'yes' : 'no'}>
                      <span className="row-name">{h.name}</span>
                      {(h.shields_held ?? 0) > 0 && (
                        <span className="row-badge" title="Shields held">
                          🛡 <span className="num">{h.shields_held}</span>
                        </span>
                      )}
                      <span className="row-age num">
                        {notDue
                          ? '—'
                          : /* ⚠️ For an n-per-week Habit the streak is 0
                               until the week is satisfied (ticket 37 D2),
                               so "streak 0" after a gym visit reads as
                               "that did not register". Show the progress
                               that is actually moving. */
                            h.cadence === 'week'
                            ? `${done}/${required}`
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

            {groupGauges.length > 0 && (
              <>
                <p className="subhead">
                  <span>Allowances</span>
                  <span className="num">{groupGauges.length}</span>
                </p>
              <ul className="rows">
                {groupGauges.map((g) => (
                  <GaugeRow
                    key={g.allowance_id}
                    name={g.name}
                    remaining={g.remaining}
                    unit={g.unit}
                    period={g.period}
                    breached={g.breached}
                    pace={g.pace}
                    fillFraction={loggedFillFraction(g)}
                    direction={g.direction}
                    onLog={() =>
                      setLogTarget({ id: g.allowance_id, name: g.name, unit: g.unit })
                    }
                  />
                ))}
              </ul>
              </>
            )}

            {groupTasks.length > 0 && (
              <>
                <p className="subhead">
                  <span>Tasks</span>
                  <span className="num">{groupTasks.length}</span>
                </p>
                <ul className="rows">
                  {groupTasks.map((item) => (
                    <TaskRow
                      key={item.id}
                      id={item.id}
                      body={item.body}
                      areaId={item.area_id}
                      completable={item.kind === 'Task'}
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
