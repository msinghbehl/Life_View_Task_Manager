import { useState } from 'react';
import { GaugeRow } from '../ui/GaugeRow';
import { EmptyStateFromServer } from '../ui/EmptyState';
import { useRemainingGauge } from '../../hooks/useWidgets';
import { fractionToNumber } from '../../lib/types';
import { LogEntrySheet } from '../forms/LogEntrySheet';

/**
 * `Today`'s first section — gauges take the fold because a live gauge is
 * the one thing chat cannot hold (LVTM-0020). Fixed `window=today`
 * across `Today`, so this section never takes a range control.
 *
 * ⚠️ `RemainingGaugeItem` carries `remaining` but not the configured
 * bound amount, so there is no real consumed/bound ratio to size the
 * fill bar from. `pace` (the ideal-consumption fraction) is used as a
 * presentational stand-in, documented as an approximation rather than
 * the true fill — flagged in this phase's report as a widget-shape gap.
 */
export function GaugesSection() {
  const { data, isLoading } = useRemainingGauge({ all_areas: true });
  const [logTarget, setLogTarget] = useState<{ id: number; name: string; unit: string } | null>(
    null,
  );

  if (isLoading || !data) return null;

  return (
    <section className="section" aria-labelledby="gauges-heading">
      <h2 className="eyebrow" id="gauges-heading">
        <span>What's left</span>
        <span className="n">{data.items.length}</span>
      </h2>
      {data.empty ? (
        <EmptyStateFromServer
          reason={data.empty.reason}
          message={data.empty.message}
          fixAction={data.empty.fix_action}
        />
      ) : (
        <ul className="rows" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
          {data.items.map((g) => (
            <GaugeRow
              key={g.allowance_id}
              name={g.name}
              remaining={g.remaining}
              unit={g.unit}
              period={g.period}
              breached={g.breached}
              pace={g.pace}
              fillFraction={fractionToNumber(g.pace) ?? 0.5}
              onLog={() => setLogTarget({ id: g.allowance_id, name: g.name, unit: g.unit })}
            />
          ))}
        </ul>
      )}
      {logTarget && (
        <LogEntrySheet
          allowanceId={logTarget.id}
          allowanceName={logTarget.name}
          allowanceUnit={logTarget.unit}
          onClose={() => setLogTarget(null)}
        />
      )}
    </section>
  );
}
