import { Link } from 'react-router-dom';
import { EmptyStateFromServer } from '../ui/EmptyState';
import { HabitRow } from './HabitRow';
import { AllowanceRow } from './AllowanceRow';
import type {
  EmptyState as EmptyStateShape,
  PeriodOutcome,
  RemainingGaugeItem,
  StreakPanelItem,
} from '../../lib/types';

export function CreateAffordance({ kind, areaId, label }: { kind: string; areaId: number; label: string }) {
  return (
    <Link to={`/create?kind=${kind}&area_id=${areaId}`} className="area-create-affordance">
      + {label}
    </Link>
  );
}

function Empty({ empty }: { empty: EmptyStateShape }) {
  return <EmptyStateFromServer reason={empty.reason} message={empty.message} fixAction={empty.fix_action} />;
}

/** Habits that serve no Goal. The server already removed the linked ones
 * from this Area-scoped read (LVTM-0019), so nothing is listed twice. */
export function LooseHabits({
  areaId,
  items,
  empty,
  now,
}: {
  areaId: number;
  items: StreakPanelItem[];
  empty: EmptyStateShape | null | undefined;
  now: Map<number, StreakPanelItem>;
}) {
  return (
    <section className="section panel" aria-labelledby="area-habits-heading">
      <h2 className="eyebrow" id="area-habits-heading">
        <span>Habits</span>
        <span className="n">{items.length}</span>
      </h2>
      {empty ? <Empty empty={empty} /> : (
        <ul className="area-rows">
          {items.map((h) => (
            <HabitRow key={h.entity_id} name={h.name} outcomes={h.period_outcomes} now={now.get(h.entity_id)} />
          ))}
        </ul>
      )}
      {(!empty || empty.reason === 'empty-and-correct') && (
        <CreateAffordance kind="habit" areaId={areaId} label="Add a Habit" />
      )}
    </section>
  );
}

export function LooseAllowances({
  areaId,
  gauges,
  empty,
  outcomes,
  now,
}: {
  areaId: number;
  gauges: RemainingGaugeItem[];
  empty: EmptyStateShape | null | undefined;
  outcomes: Map<number, PeriodOutcome[]>;
  now: Map<number, StreakPanelItem>;
}) {
  return (
    <section className="section panel" aria-labelledby="area-gauges-heading">
      <h2 className="eyebrow" id="area-gauges-heading">
        <span>Allowances</span>
        <span className="n">{gauges.length}</span>
      </h2>
      {empty ? <Empty empty={empty} /> : (
        <ul className="area-rows">
          {gauges.map((g) => (
            <AllowanceRow key={g.allowance_id} name={g.name} gauge={g} outcomes={outcomes.get(g.allowance_id)} now={now.get(g.allowance_id)} />
          ))}
        </ul>
      )}
      {(!empty || empty.reason === 'empty-and-correct') && (
        <CreateAffordance kind="allowance" areaId={areaId} label="Add an Allowance" />
      )}
    </section>
  );
}
