import '../ui/layout.css';
import './block-review.css';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button } from '../ui/Button';
import { EmptyState } from '../ui/EmptyState';
import { ApiError } from '../../lib/apiClient';
import { formatShort } from '../../lib/dates';
import { formatAmount } from '../../lib/units';
import type { BlockReviewDiffEntry } from '../../lib/blockReviewApi';
import {
  useApplyBlockReview,
  useBlockReviewStatus,
  useGenerateBlockReview,
} from '../../hooks/useBlockReview';

/**
 * `/block-review?program_id=X` -- ticket 113's whole-Program diff
 * confirmation surface (LVTM-0033). Standalone, outside `ShellLayout`,
 * matching `/train`'s own precedent: this is neither Today's act
 * surface nor Growth's review surface.
 *
 * ⚠️ **The data-gate refusal is the state a user sees for weeks** (the
 * ticket's own framing) -- rendered with `EmptyState kind="empty-and-
 * correct"`, the neutral zone, never `--bad`. A gate refusal is not a
 * breach; it is "here is what's still needed", exactly the tone
 * LVTM-0028 reserves `--bad` from.
 *
 * ⚠️ **No prompt box, no free-form model input anywhere on this page**
 * (ticket 113's own constraint). The ONLY affordances are: a single
 * "Generate review" tap (no text entry), and a per-Slot checkbox list
 * whose own Apply button IS the ✅ confirmation gate
 * (LVTM-0009/LVTM-0029's *shape*) -- there is no second "are you sure"
 * step, because the tap itself names every field being changed, in
 * full, on one screen.
 */
export function BlockReviewPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const programId = Number(searchParams.get('program_id'));

  const status = useBlockReviewStatus(Number.isFinite(programId) ? programId : undefined);
  const generate = useGenerateBlockReview(programId);
  const apply = useApplyBlockReview(programId);

  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [appliedWritten, setAppliedWritten] = useState<number | null>(null);

  const toggleSlot = (slotId: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(slotId)) next.delete(slotId);
      else next.add(slotId);
      return next;
    });

  const diff: BlockReviewDiffEntry[] = generate.data?.diff ?? [];
  const applicableSlotIds = diff.filter((entry) => entry.applicable).map((entry) => entry.slot_id);

  return (
    <main className="page standalone-page" data-testid="block-review-page">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate(-1)} aria-label="Back">
          ‹
        </button>
        <h1>Block review</h1>
      </header>
      <div className="page__scroll">
        {!Number.isFinite(programId) ? (
          <EmptyState
            kind="empty-and-broken"
            level="h2"
            title="No Program named"
            body="This page needs a program_id in its URL."
          />
        ) : status.isLoading ? (
          <p className="section-hint">Loading…</p>
        ) : status.isError || !status.data ? (
          <EmptyState
            kind="empty-and-broken"
            level="h2"
            title="Couldn't load this"
            body="The Block Review status couldn't be fetched."
          />
        ) : (
          <>
            <section className="section panel block-review-block-info">
              <p className="section-hint">
                Current Block opened{' '}
                <span className="num">{formatShort(status.data.block.started_on)}</span>
              </p>
            </section>

            {!status.data.gate.ok ? (
              <section className="section panel">
                <EmptyState
                  kind="empty-and-correct"
                  level="h2"
                  title="Not enough data yet"
                  body="The Block Review refuses to guess. Still short:"
                />
                <ul className="block-review-shortfalls">
                  {status.data.gate.shortfalls.map((s) => (
                    <li key={s} className="num">
                      {s}
                    </li>
                  ))}
                </ul>
              </section>
            ) : !status.data.due ? (
              <section className="section panel">
                <p className="section-hint" data-testid="block-review-not-due">
                  Every series has enough data. The next review fires when this Block ends.
                </p>
              </section>
            ) : !generate.data ? (
              <section className="section panel">
                <p className="section-hint">This Block is ready for review.</p>
                {generate.isError && (
                  <p className="form-notice" role="alert">
                    {generate.error instanceof ApiError
                      ? "Couldn't generate yet — try again shortly."
                      : 'Something went wrong.'}
                  </p>
                )}
                <div className="form-actions">
                  <Button
                    variant="primary"
                    onClick={() => generate.mutate()}
                    disabled={generate.isPending}
                  >
                    {generate.isPending ? 'Generating…' : 'Generate review'}
                  </Button>
                </div>
              </section>
            ) : null}

            {generate.data && generate.data.status === 'generated' && (
              <section className="section panel block-review-result">
                <h2 className="eyebrow">Note</h2>
                <p className="block-review-note" data-testid="block-review-note">
                  {generate.data.note}
                </p>

                {diff.length === 0 ? (
                  <p className="section-hint">No changes proposed this Block.</p>
                ) : appliedWritten !== null ? (
                  <p className="block-review-applied" data-testid="block-review-applied">
                    Applied <span className="num">{appliedWritten}</span> change
                    {appliedWritten === 1 ? '' : 's'}.
                  </p>
                ) : (
                  <>
                    <h2 className="eyebrow">Proposed changes</h2>
                    <ul className="block-review-diff">
                      {diff.map((entry) => (
                        <li key={entry.slot_id} className="block-review-diff__row">
                          <label className="block-review-diff__toggle">
                            <input
                              type="checkbox"
                              checked={selected.has(entry.slot_id)}
                              disabled={!entry.applicable}
                              onChange={() => toggleSlot(entry.slot_id)}
                              aria-label={`Apply the proposed change to ${entry.exercise_name}`}
                            />
                            <span className="block-review-diff__name">
                              {entry.card_name} · {entry.exercise_name}
                            </span>
                          </label>
                          <span className="block-review-diff__summary">{entry.summary}</span>
                          {entry.applicable && entry.next.load != null ? (
                            <span className="block-review-diff__change num">
                              {formatAmount(entry.current.load, 'POUNDS')} →{' '}
                              {formatAmount(entry.next.load, 'POUNDS')}
                            </span>
                          ) : (
                            <span className="block-review-diff__change">no increment set</span>
                          )}
                        </li>
                      ))}
                    </ul>
                    {apply.isError && (
                      <p className="form-notice" role="alert">
                        {apply.error instanceof ApiError
                          ? "Couldn't apply yet — try again shortly."
                          : 'Something went wrong.'}
                      </p>
                    )}
                    <div className="form-actions">
                      <Button
                        variant="secondary"
                        onClick={() => setSelected(new Set(applicableSlotIds))}
                        disabled={applicableSlotIds.length === 0}
                      >
                        Select all
                      </Button>
                      <Button
                        variant="primary"
                        onClick={() =>
                          apply.mutate(Array.from(selected), {
                            onSuccess: (result) => setAppliedWritten(result.written),
                          })
                        }
                        disabled={apply.isPending}
                      >
                        {apply.isPending
                          ? 'Applying…'
                          : `Apply (${selected.size} selected)`}
                      </Button>
                    </div>
                  </>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </main>
  );
}
