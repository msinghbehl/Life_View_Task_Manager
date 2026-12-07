import './areas.css';
import '../ui/layout.css';
import { Link } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { useAreas, useAreaSummaries } from '../../hooks/useAreas';
import { pinningApi } from '../../lib/viewsApi';
import { EmptyState } from '../ui/EmptyState';
import { ThemeToggle } from '../shell/ThemeToggle';
import { AreaGlyph } from './AreaGlyph';
import { AreaRowSummary } from './AreaRowSummary';
import type { AreaSummary } from '../../lib/areaSummaryTypes';
import type { HeatmapState } from '../../lib/types';

/**
 * The Areas hub behind the third bottom-bar slot (LVTM-0020) — a
 * scrolling hub with `pinned` Areas floated to the top, so fifteen Areas
 * never need fifteen nav slots (story 19). Also the entry point into the
 * curation surfaces (Sweep preview, Motivation library), which have no
 * bottom-nav slot of their own.
 */
export function AreasHub() {
  const { data: areas } = useAreas();
  const { data: summaries } = useAreaSummaries();
  const summaryById = new Map((summaries ?? []).map((s) => [s.area_id, s]));

  const togglePin = useMutation({
    mutationFn: ({ id, pinned }: { id: number; pinned: boolean }) =>
      pinningApi.setPinned('area', id, pinned),
  });

  return (
    <main className="page" data-testid="areas-hub">
      <div className="page__scroll">
        <header className="page__head">
          <h1>Areas</h1>
        </header>

        <div className="hub-cols">
         <div className="panel-stack">
          {!areas || areas.length === 0 ? (
            <div className="section panel">
              <EmptyState
                kind="empty-and-correct"
                level="h2"
                title="No Areas yet"
                body="Areas are created from the bot's classifier, not from this page."
              />
            </div>
          ) : (
            <section className="section panel areas-list" aria-labelledby="all-areas-heading">
              <h2 className="eyebrow" id="all-areas-heading">
                <span>All Areas</span>
                <span className="n">{areas.length}</span>
              </h2>
              <ul className="area-list">
                {areas.map((a) => (
                  <AreaRow
                    key={a.id}
                    id={a.id}
                    name={a.name}
                    pinned={a.pinned}
                    summary={summaryById.get(a.id)}
                    onTogglePin={togglePin.mutate}
                  />
                ))}
              </ul>
            </section>
          )}
         </div>
         <div className="panel-stack">
          <section className="section panel" aria-labelledby="curation-heading">
            <h2 className="eyebrow" id="curation-heading">
              <span>Curation</span>
            </h2>
            <ul className="rows">
              <li>
                <Link to="/curate/sweep" className="row-name">
                  Sweep preview
                </Link>
                <span className="inbox-row__chev" aria-hidden="true">
                  ›
                </span>
              </li>
              <li>
                <Link to="/curate/motivation" className="row-name">
                  Motivation library
                </Link>
                <span className="inbox-row__chev" aria-hidden="true">
                  ›
                </span>
              </li>
            </ul>
          </section>

          {/* The phone's home for the theme control: the floating pill has no
              room for it and the Mac sidebar is not there (LVTM-0036). */}
          <section className="section panel areas-appearance" aria-label="Appearance">
            <ThemeToggle variant="hub" />
          </section>
         </div>
        </div>
      </div>
    </main>
  );
}

const WEEK_SHAPE: Record<HeatmapState, string> = {
  all_satisfied: 'met',
  shielded: 'met',
  partial: 'part',
  none_met: 'miss',
  nothing_due: 'none',
  paused: 'none',
};

function AreaRow({
  id,
  name,
  pinned,
  summary,
  onTogglePin,
}: {
  id: number;
  name: string;
  pinned: boolean;
  summary: AreaSummary | undefined;
  onTogglePin: (v: { id: number; pinned: boolean }) => void;
}) {
  return (
    <li className="area-item">
      <Link to={`/areas/${id}`} className="area-item__link" aria-label={`${name} Area`}>
        <AreaGlyph label={name} />
        <span className="area-item__text">
          <span className="area-item__name">{name}</span>
          <span className="area-item__sub">{summary ? <AreaRowSummary s={summary} /> : ' '}</span>
        </span>
        {summary && (
          <span className="area-item__side">
            <span className="area-week" aria-hidden="true">
              {summary.week.map((d) => (
                <i key={d.date} data-s={WEEK_SHAPE[d.state]} />
              ))}
            </span>
            {summary.best_streak && (
              <span className="area-item__quiet">
                <span className="num">{summary.best_streak.days}</span>-day streak
              </span>
            )}
          </span>
        )}
      </Link>
      <button
        type="button"
        className="area-row__pin"
        aria-pressed={pinned}
        aria-label={pinned ? `Unpin ${name}` : `Pin ${name}`}
        onClick={() => onTogglePin({ id, pinned: !pinned })}
      >
        {pinned ? '★' : '☆'}
      </button>
    </li>
  );
}
