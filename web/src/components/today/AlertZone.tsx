import './today.css';
import { Link } from 'react-router-dom';
import { useOverdueGoals, useUnclassified } from '../../hooks/useGaps';

/**
 * A strip above Today's fixed body, **absent entirely** (not rendered as
 * an empty section) on a day with nothing to admit (LVTM-0021). Admits
 * exactly two things: Unclassified ≥ 1, and Overdue Goals ordered
 * slips-exhausted-first then longest-overdue. Uncapped — never a
 * `+N more`.
 */
export function AlertZone() {
  const { data: unclassified } = useUnclassified();
  const { data: overdue } = useOverdueGoals();

  const unclassifiedCount = unclassified?.length ?? 0;
  const overdueGoals = [...(overdue ?? [])].sort((a, b) => {
    if (a.slips_exhausted !== b.slips_exhausted) return a.slips_exhausted ? -1 : 1;
    return b.days_overdue - a.days_overdue;
  });

  const hasNothingToAdmit = unclassifiedCount === 0 && overdueGoals.length === 0;
  if (hasNothingToAdmit) return null;

  return (
    <div className="zone" data-testid="alert-zone">
      <ul>
        {unclassifiedCount > 0 && (
          <li>
            <span className="zone__mark" aria-hidden="true">
              ⚠
            </span>
            <Link to="/inbox" className="zone__txt">
              {/* ⚠️ Not "held after the classifier failed" any more. Since
                  ticket 41 this queue also holds messages the classifier
                  *understood* and found nothing to record in — a stated
                  non-event, or a capture it wrongly returned empty for.
                  Calling those a failure tells the user something untrue
                  about their own message. */}
              <span className="num">{unclassifiedCount}</span> Held — nothing was logged for
              {unclassifiedCount === 1 ? ' this' : ' these'}
            </Link>
            <span className="zone__chev" aria-hidden="true">
              ›
            </span>
          </li>
        )}
        {overdueGoals.map((g) => (
          <li key={g.goal_id}>
            <span className="zone__mark" aria-hidden="true">
              ⚠
            </span>
            <Link to={`/areas/${g.area_id}`} className="zone__txt">{g.name}</Link>
            {g.slips_exhausted && <span className="zone__terminal">no road left</span>}
            <span className="zone__age num">{g.days_overdue}d</span>
            <span className="zone__chev" aria-hidden="true">
              ›
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
