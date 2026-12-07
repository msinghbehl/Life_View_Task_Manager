import { useState } from 'react';
import { CloseGoalButton, formatCloseDate } from './CloseGoal';
import { LinkSheet } from '../links/LinkSheet';
import { CountdownSwitch } from './CountdownSwitch';
import { GoalCheckpoints } from './GoalCheckpoints';
import { GoalMeasure } from './GoalMeasure';
import { PlanGoalSheet } from './PlanGoalSheet';
import { ServesList } from './ServesList';
import { fractionPercent, measureFigures } from '../../lib/measureSeries';
import { formatAmount } from '../../lib/units';
import type { RowLookup } from './areaRows';
import type { GoalProgressItem, MeasureChartItem } from '../../lib/types';

function measuredSub(m: MeasureChartItem): string {
  if (m.measure_kind === 'sum') return 'Measured · running total';
  const verb = m.target_value < m.start_value ? 'lose' : 'gain';
  return `Measured · ${verb} to ${formatAmount(m.target_value, m.unit)}`;
}

/** The pill and sub-line for a Goal with no measure: its rung's own
 * information, never the raw internal rung string. */
function plainHeader(g: GoalProgressItem): { sub: string; pill: string | null } {
  const dated = g.kind === 'dated' ? 'dated' : 'open-ended';
  if (g.rung === 'task_share' && g.fraction) {
    return { sub: 'Goal · share of its tasks done', pill: `${fractionPercent(g.fraction)}%` };
  }
  const status = g.status.charAt(0).toUpperCase() + g.status.slice(1);
  return { sub: `Goal · ${dated}`, pill: status };
}

/** A closed Goal's pill: its outcome and the day it was closed (ticket 161 D3). */
function closedPill(g: GoalProgressItem): string | null {
  if (g.status !== 'achieved' && g.status !== 'missed') return null;
  const word = g.status === 'achieved' ? 'Achieved' : 'Missed';
  return g.closed_on ? `${word} · ${formatCloseDate(g.closed_on)}` : word;
}

/** One Goal and everything that serves it (LVTM-0019): the numbers, the
 * chart and the linked Habits/Allowances live in this block alone. */
export function GoalBlock({
  goal,
  measure,
  lookup,
}: {
  goal: GoalProgressItem;
  measure: MeasureChartItem | undefined;
  lookup: RowLookup;
}) {
  const [linking, setLinking] = useState(false);
  const [planning, setPlanning] = useState(false);
  // Convert is once, and only before the first Reading (147b D1).
  const plannable = goal.kind === 'open_ended' && goal.status === 'active' && !measure?.readings.length;
  const f = measure ? measureFigures(measure) : null;
  const plain = measure ? null : plainHeader(goal);
  const closed = closedPill(goal);
  const active = goal.status === 'active';
  const open = f ? (f.percent === null ? null : `${f.reached ? '✓ ' : ''}${f.percent}%`) : plain?.pill;
  const pill = closed ?? open;
  const taskShare = !measure && goal.rung === 'task_share' && goal.fraction;
  return (
    <section className="panel goal" aria-labelledby={`goal-${goal.goal_id}`}>
      <div className="goal__top">
        <h2 className="goal__name" id={`goal-${goal.goal_id}`}>
          {goal.name}
          <small>{measure ? measuredSub(measure) : plain?.sub}</small>
        </h2>
        {pill && (
          <span
            className="goal__pill num"
            data-reached={(!closed && f?.reached) || undefined}
            data-closed={closed ? goal.status : undefined}
          >
            {pill}
          </span>
        )}
      </div>
      {measure ? (
        <GoalMeasure m={measure} />
      ) : (
        taskShare && (
          <div className="goal-bar" aria-hidden="true">
            <i style={{ transform: `scaleX(${Math.min(1, goal.fraction!.numerator / goal.fraction!.denominator)})` }} />
          </div>
        )
      )}
      {goal.kind === 'dated' && measure && (
        <GoalCheckpoints goalId={goal.goal_id} startValue={measure.start_value} targetValue={measure.target_value} />
      )}
      {goal.kind === 'dated' && active && <CountdownSwitch goalId={goal.goal_id} on={goal.countdown} />}
      {goal.kind === 'dated' && active && goal.target_date && (
        <CloseGoalButton goalId={goal.goal_id} goalName={goal.name} targetDate={goal.target_date} slipCount={goal.slip_count} />
      )}
      <ServesList linked={goal.linked} lookup={lookup} />
      <button type="button" className="goal__link" onClick={() => setLinking(true)}>
        + Link a habit or allowance
      </button>
      {plannable && (
        <button type="button" className="goal__link goal__plan" onClick={() => setPlanning(true)}>
          Plan it
        </button>
      )}
      {linking && <LinkSheet mode="goal" goal={goal} onClose={() => setLinking(false)} />}
      {planning && <PlanGoalSheet goalId={goal.goal_id} goalName={goal.name} onClose={() => setPlanning(false)} />}
    </section>
  );
}

