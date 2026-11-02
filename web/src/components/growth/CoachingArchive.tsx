import { useState } from 'react';
import { useCoachingArchive } from '../../hooks/useGaps';
import type { CoachingNote } from '../../lib/economyApi';
import { EmptyState } from '../ui/EmptyState';

/** Ticket 113. `fitness-<block_id>` is a wholly separate series from the
 * monthly `YYYY-MM` key -- a Block Review and the monthly note describe
 * different windows entirely (a Block runs 4-6 weeks against no fixed
 * calendar alignment) and must never read as one series with the other
 * superseding it. */
function isFitnessPeriod(periodKey: string): boolean {
  return periodKey.startsWith('fitness-');
}

/** One series' own current + superseded split -- the SAME shape the
 * single-series version used, just scoped to the rows of ONE series
 * rather than the whole mixed archive. `GET /coaching-notes` already
 * marks `current` per `period_key` (the newest row of EACH distinct
 * key), so finding the first `current` row WITHIN a series-filtered
 * list is correct where finding it across the whole unfiltered list was
 * not: a different series' own current row would otherwise get swept
 * into "superseded" just for being older than today's single most
 * recent note overall. */
function splitSeries(notes: CoachingNote[]): { current: CoachingNote | undefined; superseded: CoachingNote[] } {
  const current = notes.find((n) => n.current) ?? notes[0];
  return { current, superseded: notes.filter((n) => n !== current) };
}

function SeriesBlock({
  label,
  emptyTitle,
  emptyBody,
  notes,
  testId,
}: {
  label: string;
  emptyTitle: string;
  emptyBody: string;
  notes: CoachingNote[];
  testId: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const { current, superseded } = splitSeries(notes);

  return (
    <div className="coaching-archive__series" data-testid={testId}>
      <h3 className="coaching-archive__series-label">{label}</h3>
      {!current ? (
        <EmptyState kind="empty-and-correct" level="h3" title={emptyTitle} body={emptyBody} />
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
    </div>
  );
}

/**
 * Last in Growth's fixed order. ⚠️ Commentary rendered **beside** the
 * folded numbers above it, never as a number itself — visually
 * subordinate is a design problem here, not a copy one (story 16).
 * ⚠️ More than one note per month is possible (a repair appends); latest
 * by `created_at` is `current` and shown expanded, superseded notes stay
 * reachable and readable through a version strip of the same shape as a
 * bound's (story 17).
 *
 * ⚠️ Ticket 113: a Block Review's `fitness-<block_id>` note and the
 * monthly `YYYY-MM` note are rendered as two DISTINCT, separately
 * labelled series — never merged into one current/superseded list. See
 * `splitSeries`'s own docstring for the bug this replaced: picking a
 * single globally-newest "current" row across both series made whichever
 * series was NOT most recently written look like a superseded version of
 * the other, when the two describe unrelated windows entirely.
 *
 * Served by `api_routes/coaching.py`, through `lib/economyApi.ts::coachingApi`.
 */
export function CoachingArchive() {
  const { data } = useCoachingArchive();

  if (!data) return null;
  const fitnessNotes = data.filter((n) => isFitnessPeriod(n.period_key));
  const monthlyNotes = data.filter((n) => !isFitnessPeriod(n.period_key));

  return (
    <section className="section coaching-archive" aria-labelledby="coaching-heading">
      <h2 className="eyebrow" id="coaching-heading">
        <span>Coaching note</span>
      </h2>
      <SeriesBlock
        label="Monthly"
        emptyTitle="Nothing generated yet"
        emptyBody="The monthly coaching note arrives once a period closes."
        notes={monthlyNotes}
        testId="coaching-archive-monthly"
      />
      <SeriesBlock
        label="Block review"
        emptyTitle="Nothing generated yet"
        emptyBody="A Block Review note arrives once a training Block ends with enough data."
        notes={fitnessNotes}
        testId="coaching-archive-fitness"
      />
    </section>
  );
}
