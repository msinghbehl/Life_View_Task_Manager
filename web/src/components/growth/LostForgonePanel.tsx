import { useLostForgone } from '../../hooks/useGaps';
import { formatSince } from '../../lib/dates';

interface LostForgonePanelProps {
  since: string;
  until: string;
}

/**
 * Second in Growth's fixed order. ⚠️ Lost and Forgone are rendered side
 * by side in two visually distinct cards — never stacked as one figure
 * doubled (story 13). **Lost** (LVTM-0014: realized destruction of
 * accumulated state) and **Forgone** (LVTM-0013: the pre-commitment
 * counterfactual of what an un-earned action would have paid) answer
 * different questions and must never be summed into one number.
 *
 * ⚠️ Read-side gap: `GET /economy/lost-forgone` (see lib/gapApi.ts).
 */
export function LostForgonePanel({ since, until }: LostForgonePanelProps) {
  const { data } = useLostForgone(since, until);

  return (
    <section className="section" aria-labelledby="lost-forgone-heading">
      <h2 className="eyebrow" id="lost-forgone-heading">
        <span>Lost &amp; Forgone</span>
        <span className="growth-header__since num">{formatSince(since)}</span>
      </h2>
      <div className="lost-forgone" data-testid="lost-forgone">
        <div className="lost-forgone__card lost-forgone__card--lost">
          <span className="lost-forgone__label">Lost</span>
          <span className="lost-forgone__value num">{data?.lost_xp ?? 0} XP</span>
          <span className="lost-forgone__hint">Structure already punished this — see 09/14.</span>
        </div>
        <div className="lost-forgone__card lost-forgone__card--forgone">
          <span className="lost-forgone__label">Forgone</span>
          <span className="lost-forgone__value num">{data?.forgone_xp ?? 0} XP</span>
          <span className="lost-forgone__hint">What an un-earned action would have paid.</span>
        </div>
      </div>
    </section>
  );
}
