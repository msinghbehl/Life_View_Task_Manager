import './areas.css';
import '../ui/layout.css';
import { Link } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { useAreas } from '../../hooks/useAreas';
import { pinningApi } from '../../lib/viewsApi';
import { EmptyState } from '../ui/EmptyState';
import { ThemeToggle } from '../shell/ThemeToggle';

/**
 * The Areas hub behind the third bottom-bar slot (LVTM-0020) — a
 * scrolling hub with `pinned` Areas floated to the top, so fifteen Areas
 * never need fifteen nav slots (story 19). Also the entry point into the
 * curation surfaces (Sweep preview, Motivation library), which have no
 * bottom-nav slot of their own.
 */
export function AreasHub() {
  const { data: areas } = useAreas();

  const togglePin = useMutation({
    mutationFn: ({ id, pinned }: { id: number; pinned: boolean }) =>
      pinningApi.setPinned('area', id, pinned),
  });

  const pinned = (areas ?? []).filter((a) => a.pinned);
  const rest = (areas ?? []).filter((a) => !a.pinned);

  return (
    <main className="page" data-testid="areas-hub">
      <div className="page__scroll">
        <header className="page__head">
          <h1>Areas</h1>
        </header>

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
            <>
              {pinned.length > 0 && (
                <section className="section panel" aria-labelledby="pinned-areas-heading">
                  <h2 className="eyebrow" id="pinned-areas-heading">
                    <span>Pinned</span>
                  </h2>
                  <ul className="rows">
                    {pinned.map((a) => (
                      <AreaRow key={a.id} id={a.id} name={a.name} pinned onTogglePin={togglePin.mutate} />
                    ))}
                  </ul>
                </section>
              )}
              <section className="section panel" aria-labelledby="all-areas-heading">
                <h2 className="eyebrow" id="all-areas-heading">
                  <span>All Areas</span>
                  <span className="n">{rest.length}</span>
                </h2>
                <ul className="rows">
                  {rest.map((a) => (
                    <AreaRow key={a.id} id={a.id} name={a.name} pinned={false} onTogglePin={togglePin.mutate} />
                  ))}
                </ul>
              </section>
            </>
          )}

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
    </main>
  );
}

function AreaRow({
  id,
  name,
  pinned,
  onTogglePin,
}: {
  id: number;
  name: string;
  pinned: boolean;
  onTogglePin: (v: { id: number; pinned: boolean }) => void;
}) {
  return (
    <li>
      <Link to={`/areas/${id}`} className="row-name">
        {name}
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
