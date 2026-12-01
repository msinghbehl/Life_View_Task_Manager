import { MeasureChart } from '../ui/MeasureChart';
import { formatAmount, formatAmountNoSuffix } from '../../lib/units';
import { headlineLabel, measureFigures, signed, weighIns, type MeasureKind } from '../../lib/measureSeries';
import type { MeasureChartItem } from '../../lib/types';

/** The numbers of a measured Goal, all from the server (LVTM-0011):
 * `current_value` is the last completed week's average for a level Goal
 * (LVTM-0041) and start + total for a sum Goal; the change is measured from the start
 * value; the percentage is the server's `progress`, uncapped. The grain
 * of the chart below can move none of them. */
export function GoalMeasure({ m }: { m: MeasureChartItem }) {
  const f = measureFigures(m);
  const unit = m.unit;
  const kind = m.measure_kind as MeasureKind;
  // A sum Goal that starts at zero would print its own headline twice.
  const showDelta = !(kind === 'sum' && m.start_value === 0);
  const label = headlineLabel(m);
  const soFar = m.current_source === 'completed_week' ? m.week_so_far : null;
  return (
    <>
      <div className="goal-now">
        <span className="goal-now__value num" data-testid="goal-current">
          {formatAmount(f.current, unit)}
        </span>
        {showDelta && (
          <span className="goal-now__delta num" data-good={f.good ?? undefined}>
            {signed(f.delta, unit)} <small>since start</small>
          </span>
        )}
      </div>
      {label && (
        <p className="goal-now__label" data-testid="goal-current-label">
          {label}
          {soFar && (
            <small data-testid="goal-week-so-far">
              {' · '}this week so far <span className="num">{formatAmountNoSuffix(soFar.value, unit)}</span>
              {' · '}<span className="num">{weighIns(soFar.count)}</span>
            </small>
          )}
        </p>
      )}
      <div className="goal-bar" data-reached={f.reached || undefined} aria-hidden="true">
        <i style={{ transform: `scaleX(${f.fill})` }} />
      </div>
      <div className="goal-ends num">
        <span>{formatAmount(m.start_value, unit)} start</span>
        <span>
          {f.done < 0 ? '−' : ''}
          {formatAmountNoSuffix(Math.abs(f.done), unit)} of {formatAmount(f.of, unit)}
        </span>
        <span>{formatAmount(m.target_value, unit)} target</span>
      </div>
      <MeasureChart
        readings={m.readings}
        weekly={m.weekly ?? []}
        unit={unit}
        kind={kind}
        targetValue={m.target_value}
        startValue={m.start_value}
      />
    </>
  );
}
