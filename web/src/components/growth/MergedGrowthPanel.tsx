import { useAreas } from '../../hooks/useAreas';
import { useGrowthTotal } from '../../hooks/useGaps';
import { AreaShareRow } from './AreaShareRow';
import { formatSince } from '../../lib/dates';
import { EmptyState } from '../ui/EmptyState';

interface MergedGrowthPanelProps {
  since: string;
  until: string;
}

/**
 * First in Growth's fixed order: `merged growth panel → Lost/Forgone →
 * heatmap → Level → coaching archive` (ticket 28). ⚠️ The windowed XP
 * figure headlining this panel **is** the per-Area breakdown's own
 * denominator, not a separately-fetched total (story 11) — every row's
 * `AreaShare` response carries the same denominator, so the first one to
 * resolve sets the header. ⚠️ The `since` date is mandatory here and on
 * every window including all-time (story 12, LVTM-0012) — it is what
 * stops this figure reading as the lifetime total the ADR forbids.
 */
export function MergedGrowthPanel({ since, until }: MergedGrowthPanelProps) {
  const { data: areas } = useAreas();
  // ⚠️ Read from `/economy/growth`, not reverse-engineered from a share
  // fraction. `area-share` returns a *reduced* fraction — Fitness at
  // `1/2` means 50%, and that denominator has nothing to do with the XP
  // total — so the headline read "+3 XP" against a real 120.
  const { data: growth } = useGrowthTotal(since, until);
  const total = growth?.growth_xp ?? null;

  return (
    <section className="section panel" aria-labelledby="growth-heading">
      <h2 className="eyebrow" id="growth-heading">
        <span>Growth</span>
      </h2>
      <div className="growth-header">
        <span className="growth-header__xp num" data-testid="growth-total-xp">
          {total != null ? `+${total}` : '—'}{' '}
          <small className="growth-header__unit">XP</small>
        </span>
        <span className="growth-header__since num">{formatSince(since)}</span>
      </div>
      {!areas || areas.length === 0 ? (
        <EmptyState
          kind="empty-and-correct"
          title="No Areas yet"
          body="Growth has nothing to break down until an Area exists."
        />
      ) : (
        <ul className="area-share-list">
          {areas.map((area) => (
            <AreaShareRow key={area.id} area={area} since={since} until={until} />
          ))}
        </ul>
      )}
    </section>
  );
}
