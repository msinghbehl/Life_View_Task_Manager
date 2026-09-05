import './gauge-row.css';
import { formatAmount } from '../../lib/units';
import { fractionToNumber, type Fraction } from '../../lib/types';

interface GaugeRowProps {
  name: string;
  remaining: number;
  unit: string;
  period: string;
  breached: boolean;
  pace: Fraction | null;
  /** `remaining / bound`, clamped to [0, 1] by this component — the
   * caller computes it (see `useWidgets.ts`'s `RemainingGauge` mapping)
   * since `bound` lives on the API response, not here; this prop is
   * display-only and never a second source of truth for `remaining`
   * itself. */
  fillFraction: number;
  onLog?: () => void;
}

/** 12 D8 / LVTM-0028: a gauge is a dense row, never a card. Name column
 * fixed at 104px so `Discretionary` never truncates to `Discretion…`. */
export function GaugeRow({
  name,
  remaining,
  unit,
  period,
  breached,
  pace,
  fillFraction,
  onLog,
}: GaugeRowProps) {
  const paceNum = fractionToNumber(pace);
  return (
    <li className="gauge-row" data-state={breached ? 'breach' : 'ok'}>
      <span className="gauge-row__flag" aria-hidden="true">
        {breached ? '⚠' : ''}
      </span>
      <span className="gauge-row__name" title={name}>
        {name}
      </span>
      <span className="gauge-row__bar">
        <i style={{ width: `${Math.min(1, Math.max(0, fillFraction)) * 100}%` }} />
        {paceNum != null && (
          <b style={{ left: `${Math.min(1, Math.max(0, paceNum)) * 100}%` }} />
        )}
      </span>
      <span className="gauge-row__num num">{formatAmount(remaining, unit)}</span>
      <span className="gauge-row__per">{period}</span>
      {onLog && (
        <button
          type="button"
          className="gauge-row__add"
          aria-label={`Log an entry against ${name}`}
          onClick={onLog}
        >
          +
        </button>
      )}
    </li>
  );
}
