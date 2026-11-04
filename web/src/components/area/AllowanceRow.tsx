import { StreakStrip } from '../ui/StreakStrip';
import { StreakChipSheet } from '../streak/StreakChipSheet';
import { VersionManager } from '../forms/VersionManager';
import { allowanceText } from './areaRows';
import type { PeriodOutcome, RemainingGaugeItem, StreakPanelItem } from '../../lib/types';

/** One Allowance as one row: who and how much is left, the gauge, then its
 * strip. The bound editor (`VersionManager`) stays attached to the row. */
export function AllowanceRow({
  name,
  gauge,
  outcomes,
  now,
}: {
  name: string;
  gauge: RemainingGaugeItem | undefined;
  outcomes: PeriodOutcome[] | undefined;
  now?: StreakPanelItem;
}) {
  const text = gauge ? allowanceText(gauge) : null;
  return (
    <li className="area-row" data-state={text?.state}>
      <span className="area-row__name" data-row-name>
        {name}
        {text && <small>{text.sub}</small>}
      </span>
      {text && (
        <span className="area-row__fig num">
          {text.main}
          <small>{text.small}</small>
        </span>
      )}
      {gauge && (
        <span className="area-row__streak">
          <StreakChipSheet name={name} item={now} unit={gauge.period as 'day' | 'week' | 'month'} />
        </span>
      )}
      {text && (
        <span className="area-row__wide" aria-hidden="true">
          <span className="area-gauge">
            <i style={{ width: `${text.fill * 100}%` }} />
          </span>
        </span>
      )}
      {outcomes && outcomes.length > 0 && (
        <span className="area-row__wide">
          <StreakStrip outcomes={outcomes} />
        </span>
      )}
      {gauge && (
        <span className="area-row__wide">
          <VersionManager
            entityKind="allowance"
            entityId={gauge.allowance_id}
            field="bound"
            currentValue={String(gauge.bound)}
            unit={gauge.unit}
            granularity={gauge.period === 'day' ? 'day' : gauge.period === 'month' ? 'month' : 'week'}
          />
        </span>
      )}
    </li>
  );
}
