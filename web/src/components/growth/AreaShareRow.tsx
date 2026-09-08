import { useAreaShare } from '../../hooks/useWidgets';
import { fractionToNumber } from '../../lib/types';
import type { AreaRow } from '../../lib/types';

interface AreaShareRowProps {
  area: AreaRow;
  since: string;
  until: string;
  /** Reports this area's share denominator up to `MergedGrowthPanel` once
   * it resolves -- the windowed total *is* the breakdown's own
   * denominator (ticket 28), never a separately-fetched figure. */
}

/** One row of the per-Area breakdown. Each row calls `useAreaShare`
 * itself (rules-of-hooks forbids calling it in a loop from the parent),
 * scoped to exactly one Area per the widget's own single-area contract. */
export function AreaShareRow({ area, since, until }: AreaShareRowProps) {
  const { data } = useAreaShare({ area_id: [area.id] }, since, until);


  if (!data || !data.applicable) return null;
  const pct = Math.round((fractionToNumber(data.share) ?? 0) * 100);

  return (
    <li className="area-share-row">
      <span className="area-share-row__name">{area.name}</span>
      <span className="area-share-row__bar">
        <i style={{ width: `${pct}%` }} />
      </span>
      <span className="area-share-row__pct num">{pct}%</span>
    </li>
  );
}
