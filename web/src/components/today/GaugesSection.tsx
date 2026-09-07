import { useState } from 'react';
import { GaugeRow } from '../ui/GaugeRow';
import { EmptyStateFromServer } from '../ui/EmptyState';
import { useRemainingGauge } from '../../hooks/useWidgets';
import { loggedFillFraction } from '../../lib/types';
import { LogEntrySheet } from '../forms/LogEntrySheet';

/**
 * `Today`'s first section — gauges take the fold because a live gauge is
 * the one thing chat cannot hold (LVTM-0020). Fixed `window=today`
 * across `Today`, so this section never takes a range control.
 *
 * Each gauge's fill is computed from the real `remaining / bound` ratio
 * via `loggedFillFraction()`, using the configured bound amount now
 * included in `RemainingGaugeItem` (added alongside `remaining` in phase 7
 * D14 to replace the earlier `pace`-based approximation).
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
              fillFraction={loggedFillFraction(g)}
              direction={g.direction}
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
