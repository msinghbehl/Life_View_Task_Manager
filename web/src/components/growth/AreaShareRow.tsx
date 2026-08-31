import { useEffect } from 'react';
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
  onTotal: (denominator: number) => void;
}

/** One row of the per-Area breakdown. Each row calls `useAreaShare`
 * itself (rules-of-hooks forbids calling it in a loop from the parent),
 * scoped to exactly one Area per the widget's own single-area contract. */
export function AreaShareRow({ area, since, until, onTotal }: AreaShareRowProps) {
  const { data } = useAreaShare({ area_id: [area.id] }, since, until);

  useEffect(() => {
    // ⚠️ Review-fix note: `core.economy_area.area_share` correctly
    // returns `Fraction(0, 1)` when total Growth across every Area in
    // the window is genuinely zero (a documented, correct
    // divide-by-zero guard, not a bug) -- but that `denominator` is a
    // *share-fraction* denominator, not "the total Growth XP figure"
    // this panel headlines, and the two only coincide when Growth is
    // nonzero. Reporting a zero-numerator row's denominator as if it
    // were the total was what put "+1 XP" on a genuinely empty,
    // freshly-migrated database's very first Growth screen. A row can
    // only prove the *real* total is meaningful by having a nonzero
    // share of it; a zero-numerator row is consistent with either a
    // genuinely empty window (skip reporting, `total` stays `null` and
    // the header shows "—") or this one Area simply earning nothing
    // while others did (a different Area's row will still report the
    // real total when it resolves).
    if (data?.applicable && data.share.numerator > 0) onTotal(data.share.denominator);
  }, [data, onTotal]);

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
