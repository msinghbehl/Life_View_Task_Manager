import './inbox.css';
import '../ui/layout.css';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useUnclassified } from '../../hooks/useGaps';
import { useQueueCount } from '../../hooks/useWidgets';
import { EmptyState } from '../ui/EmptyState';
import { unclassifiedApi } from '../../lib/gapApi';
import { Button } from '../ui/Button';
import { KeepSheet } from './KeepSheet';
import { useState } from 'react';

/**
 * `/inbox` — deliberately outside the view grammar and the three-slot
 * bottom bar (LVTM-0020); reached only from Today's inbox row and a
 * Check-in's `+N more →`. ⚠️ Unclassified renders **above** Unsorted
 * (story 21) — an Unclassified row might be an Entry silently
 * under-counting a gauge or a Completion whose streak breaks at
 * midnight; Unsorted is cosmetic by comparison. ⚠️ Both read as queues
 * that drain, never as badges that live here (story 22): a fully-drained
 * inbox is the state you should see most often, and it is rendered as a
 * genuine win, not a page that looks like it failed to load.
 *
 * ⚠️ NOT_YET_ON_SERVER: `GET/POST /unclassified/*` (see lib/gapApi.ts).
 *
 * ⚠️ Review-fix note: this originally called `useFilteredList` with
 * `status: 'unsorted'` -- not a real Item status (the real ones are
 * `Open`/`Done`/`Promoted`/`Deleted`/`all`; "Unsorted" is an *Area*
 * concept, and `core.areas`' own rule is that Unsorted gets no scope
 * value anywhere, per phase 6). That 400'd against the real server. The
 * only real Unsorted figure the API exposes is a bare count
 * (`QueueCount`/`core.items.count_unsorted_items`) -- there is no
 * endpoint listing individual Unsorted items yet, so this section shows
 * the count only, not a row list, until a future phase adds one.
 */
export function InboxPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: unclassified } = useUnclassified();
  const { data: unsorted } = useQueueCount({ all_areas: true });

  const [keeping, setKeeping] = useState<{ id: number; rawText: string } | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['gap', 'unclassified'] });

  const keep = useMutation({
    mutationFn: (v: { id: number; kind: string; body: string; area_id: number | null }) =>
      unclassifiedApi.keep(v.id, { kind: v.kind, body: v.body, area_id: v.area_id }),
    onSuccess: () => {
      setKeeping(null);
      refresh();
    },
  });

  const dismiss = useMutation({
    mutationFn: (id: number) => unclassifiedApi.dismiss(id),
    onSuccess: refresh,
  });

  const unclassifiedCount = unclassified?.length ?? 0;
  const unsortedCount = unsorted?.count ?? 0;
  const drained = unclassifiedCount === 0 && unsortedCount === 0;

  return (
    <main className="page standalone-page" data-testid="inbox-page">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate(-1)} aria-label="Back">
          ‹
        </button>
        <h1>Inbox</h1>
      </header>
      <div className="page__scroll">
        {drained ? (
          <EmptyState
            kind="empty-and-complete"
            level="h2"
            title="Inbox drained"
            body="Everything captured has a home. This is the state you should see most often."
          />
        ) : (
          <>
            <section className="section" aria-labelledby="unclassified-heading">
              <h2 className="eyebrow" id="unclassified-heading">
                <span>Unclassified</span>
                <span className="n">{unclassifiedCount}</span>
              </h2>
              {unclassifiedCount === 0 ? (
                <EmptyState kind="empty-and-complete" title="None held" body="Everything you sent was logged somewhere." />
              ) : (
                <ul className="rows">
                  {unclassified?.map((row) => (
                    <li key={row.id}>
                      <span className="row-name">{row.raw_text}</span>
                      {/* ⚠️ Retry is deliberately absent: it 501s on the
                          API process, because re-classifying needs an
                          OpenRouter call only bot.py makes. Offering a
                          button that cannot work was worse than not
                          offering it -- send `/retry <id>` in Telegram
                          for that. Keep and Dismiss need no model. */}
                      <Button
                        variant="secondary"
                        className="btn--inline"
                        onClick={() => setKeeping({ id: row.id, rawText: row.raw_text })}
                      >
                        Keep
                      </Button>
                      <Button
                        variant="quiet"
                        className="btn--inline"
                        onClick={() => dismiss.mutate(row.id)}
                      >
                        Dismiss
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="section" aria-labelledby="unsorted-heading">
              <h2 className="eyebrow" id="unsorted-heading">
                <span>Unsorted</span>
                <span className="n">{unsortedCount}</span>
              </h2>
              {unsortedCount === 0 ? (
                <EmptyState kind="empty-and-complete" title="None waiting" body="Nothing is filed without an Area." />
              ) : (
                <p className="row-name">
                  {unsortedCount} item{unsortedCount === 1 ? '' : 's'} waiting to be filed — the
                  bot's classifier could not place them under any Area.
                </p>
              )}
            </section>
          </>
        )}
      </div>
      {keeping && (
        <KeepSheet
          rawText={keeping.rawText}
          onCancel={() => setKeeping(null)}
          onKeep={(payload) => keep.mutate({ id: keeping.id, ...payload })}
        />
      )}
    </main>
  );
}
