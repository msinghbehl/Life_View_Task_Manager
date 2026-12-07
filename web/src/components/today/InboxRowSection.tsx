import { Link } from 'react-router-dom';
import { useQueueCount } from '../../hooks/useWidgets';
import { useUnclassified } from '../../hooks/useGaps';

/**
 * Last in Today's fixed order -- a single row, never a section with its
 * own empty state, since it always resolves to exactly one of two
 * readings: a queue with a count, or a drained queue read as a small win
 * (ticket 28's "`/inbox` has no bottom-nav slot" -- this row and a
 * Check-in's `+N more →` are its only two entry points). Combines
 * `Unsorted` (`QueueCount`) with `Unclassified` (`lib/inboxApi.ts`)
 * since both drain into the same `/inbox` page.
 */
export function InboxRowSection() {
  const { data: unsorted } = useQueueCount({ all_areas: true });
  const { data: unclassified } = useUnclassified();

  const unsortedCount = unsorted?.count ?? 0;
  const unclassifiedCount = unclassified?.length ?? 0;
  const total = unsortedCount + unclassifiedCount;

  if (total === 0) {
    return (
      <Link to="/inbox" className="inbox-row inbox-row--clear">
        <svg className="inbox-row__check" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 12.5l4.5 4.5L19 7.5" />
        </svg>
        <span>Inbox clear</span>
        <span className="inbox-row__chev" aria-hidden="true">
          ›
        </span>
      </Link>
    );
  }

  return (
    <Link to="/inbox" className="inbox-row" data-testid="inbox-row">
      <span>
        <span className="num">{total}</span> in Inbox — <span className="num">{unclassifiedCount}</span> unclassified,{' '}
        <span className="num">{unsortedCount}</span> unsorted
      </span>
      <span className="inbox-row__chev" aria-hidden="true">
        ›
      </span>
    </Link>
  );
}
