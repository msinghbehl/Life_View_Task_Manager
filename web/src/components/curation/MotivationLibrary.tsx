import './curation.css';
import '../ui/layout.css';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { motivationApi, type MotivationItem } from '../../lib/gapApi';
import { Button } from '../ui/Button';
import { EmptyState } from '../ui/EmptyState';

/**
 * The Motivation library (story 33) — curation only, never capture; a
 * quote or clip is only ever added through Telegram. Retire, edit and
 * re-tag are the only writes here, and "recently shown" is folded from
 * the shown log (`last_shown_on`/`shown_count`), never a stored `seen`
 * flag this project's own rules forbid.
 *
 * ⚠️ Clips are stored as Telegram `file_id`s (story 33) — this screen
 * cannot fetch or render that media locally (no Telegram Bot API token
 * lives in this frontend, nor should it), so a clip renders a deliberate
 * "can't preview here — open in Telegram" placeholder rather than a
 * broken image icon.
 *
 * ⚠️ NOT_YET_ON_SERVER: `GET/PATCH /motivation` (lib/gapApi.ts).
 */
export function MotivationLibrary() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data, isError } = useQuery({
    queryKey: ['motivation'],
    queryFn: () => motivationApi.list(),
    retry: false,
  });

  const retire = useMutation({
    mutationFn: (id: number) => motivationApi.retire(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['motivation'] }),
  });

  const items = (data ?? []).filter((m) => !m.retired);

  return (
    <main className="page standalone-page" data-testid="motivation-library">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate('/areas')} aria-label="Back">
          ‹
        </button>
        <h1>Motivation library</h1>
      </header>
      <div className="page__scroll">
        <section className="section">
          {isError ? (
            <EmptyState
              kind="empty-and-broken"
              level="h2"
              title="Couldn't load the library"
              body="The motivation route isn't live yet."
            />
          ) : items.length === 0 ? (
            <EmptyState
              kind="empty-and-correct"
              level="h2"
              title="Nothing curated yet"
              body="Quotes and clips arrive through Telegram capture."
            />
          ) : (
            <ul className="motivation-list">
              {items.map((m) => (
                <MotivationRow key={m.id} item={m} onRetire={() => retire.mutate(m.id)} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </main>
  );
}

function MotivationRow({ item, onRetire }: { item: MotivationItem; onRetire: () => void }) {
  return (
    <li className="motivation-row">
      {item.kind === 'clip' ? (
        <div className="motivation-row__clip-placeholder" data-testid="clip-placeholder">
          <span aria-hidden="true">▶</span>
          <span>{item.clip_type ?? 'clip'} — can't preview here</span>
          {item.telegram_message_link && (
            <a href={item.telegram_message_link} target="_blank" rel="noreferrer">
              Open in Telegram
            </a>
          )}
        </div>
      ) : (
        <p className="motivation-row__text">"{item.text}"</p>
      )}
      <div className="motivation-row__meta">
        <span className="motivation-row__recency">
          {item.last_shown_on ? `last shown ${item.last_shown_on}` : 'never shown'} · {item.shown_count}×
        </span>
        <div className="motivation-row__tags">
          {item.tags.map((t) => (
            <span key={t} className="row-badge">
              {t}
            </span>
          ))}
        </div>
      </div>
      <Button variant="secondary" onClick={onRetire}>
        Retire
      </Button>
    </li>
  );
}
