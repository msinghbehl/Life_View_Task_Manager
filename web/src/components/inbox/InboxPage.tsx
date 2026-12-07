import './inbox.css';
import '../ui/layout.css';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { useUnclassified } from '../../hooks/useGaps';
import { useQueueCount } from '../../hooks/useWidgets';
import { usePendingChangeSet, useReshapes } from '../../hooks/useChangeSets';
import { EmptyState } from '../ui/EmptyState';
import { unclassifiedApi } from '../../lib/inboxApi';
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
 * Served by `api_routes/inbox.py`, through `lib/inboxApi.ts`. Retry 501s
 * by design; it bridges to Telegram's `/retry` instead.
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
  const { data: unclassified } = useUnclassified();
  const { data: unsorted } = useQueueCount({ all_areas: true });
  const { data: changeSet } = usePendingChangeSet();
  const { data: reshapes = [] } = useReshapes();

  const [keeping, setKeeping] = useState<{ id: number; rawText: string } | null>(null);

  const keep = useMutation({
    mutationFn: (v: { id: number; kind: string; body: string; area_id: number | null }) =>
      unclassifiedApi.keep(v.id, { kind: v.kind, body: v.body, area_id: v.area_id }),
    onSuccess: () => setKeeping(null),
  });

  const dismiss = useMutation({
    mutationFn: (id: number) => unclassifiedApi.dismiss(id),
  });

  const unclassifiedCount = unclassified?.length ?? 0;
  const unsortedCount = unsorted?.count ?? 0;
  const drained = unclassifiedCount === 0 && unsortedCount === 0 && !changeSet && reshapes.length === 0;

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
            {changeSet && (
              <section className="section panel" aria-labelledby="change-set-heading" data-testid="inbox-change-set">
                <h2 className="eyebrow" id="change-set-heading">
                  <span>A Change set awaits review</span>
                  <span className="n">{changeSet.lines.length}</span>
                </h2>
                <ul className="rows">
                  <li>
                    <span className="row-name cs-inbox__summary">
                      {changeSet.summary} · {changeSet.lines.length} line{changeSet.lines.length === 1 ? '' : 's'}
                    </span>
                    <Link className="btn btn--secondary btn--inline cs-inbox__review" to="/changes">
                      Review →
                    </Link>
                  </li>
                </ul>
              </section>
            )}
            {reshapes.length > 0 && (
              <section className="section panel" aria-labelledby="reshape-heading" data-testid="inbox-reshapes">
                <h2 className="eyebrow" id="reshape-heading">
                  <span>Ask your agent to re-shape</span>
                  <span className="n">{reshapes.length}</span>
                </h2>
                {/* No button drafts anything: the agent runs in your own chat client. */}
                <ul className="rows">
                  {reshapes.map((r) => (
                    <li key={`${r.goal_id}-${r.event_date}`}>
                      <span className="row-name cs-inbox__summary">{r.question}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <section className="section panel" aria-labelledby="unclassified-heading">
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

            <section className="section panel" aria-labelledby="unsorted-heading">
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
