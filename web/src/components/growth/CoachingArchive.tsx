import { useState } from 'react';
import { useCoachingArchive } from '../../hooks/useGaps';
import { EmptyState } from '../ui/EmptyState';

/**
 * Last in Growth's fixed order. ⚠️ Commentary rendered **beside** the
 * folded numbers above it, never as a number itself — visually
 * subordinate is a design problem here, not a copy one (story 16).
 * ⚠️ More than one note per month is possible (a repair appends); latest
 * by `created_at` is `current` and shown expanded, superseded notes stay
 * reachable and readable through a version strip of the same shape as a
 * bound's (story 17).
 *
 * ⚠️ Read-side gap: `GET /coaching-notes` (see lib/gapApi.ts).
 */
export function CoachingArchive() {
  const { data } = useCoachingArchive();
  const [expanded, setExpanded] = useState(false);

  if (!data) return null;
  const current = data.find((n) => n.current) ?? data[0];
  const superseded = data.filter((n) => n !== current);

  return (
    <section className="section coaching-archive" aria-labelledby="coaching-heading">
      <h2 className="eyebrow" id="coaching-heading">
        <span>Coaching note</span>
      </h2>
      {!current ? (
        <EmptyState
          kind="empty-and-correct"
          title="Nothing generated yet"
          body="The monthly coaching note arrives once a period closes."
        />
      ) : (
        <>
          <p className="coaching-archive__note">{current.body}</p>
          {superseded.length > 0 && (
            <>
              <button
                type="button"
                className="coaching-archive__toggle"
                aria-expanded={expanded}
                onClick={() => setExpanded((v) => !v)}
              >
                {expanded ? 'Hide' : 'Show'} {superseded.length} superseded note
                {superseded.length === 1 ? '' : 's'}
              </button>
              {expanded && (
                <ul className="version-strip" data-testid="coaching-version-strip">
                  {superseded.map((n) => (
                    <li key={n.id} className="version-strip__row">
                      <span className="version-strip__date num">{n.period_key}</span>
                      <span className="version-strip__value">{n.body}</span>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
