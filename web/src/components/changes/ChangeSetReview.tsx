import './changes.css';
import '../ui/layout.css';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useChangeSetActions, usePendingChangeSet } from '../../hooks/useChangeSets';
import type { ChangeSetLine, PendingChangeSet } from '../../lib/changeSetsApi';
import { Button } from '../ui/Button';
import { EmptyState } from '../ui/EmptyState';
import { ChangeSetLineRow } from './ChangeSetLineRow';
import { RememberedFacts } from './RememberedFacts';

/**
 * `/changes`: review the one pending Change set (ticket 167, LVTM-0042).
 *
 * ⚠️ This screen never approves. It deselects, discards, and asks: "Approve
 * in Telegram" records a request carrying a fingerprint of exactly what is
 * shown here, and only the ✅ on the bot's reply applies it. Reached from the
 * Inbox; like `/inbox` it has no nav slot (LVTM-0020).
 */
export function ChangeSetReview() {
  const navigate = useNavigate();
  const { data, isPending } = usePendingChangeSet();

  return (
    <main className="page standalone-page" data-testid="change-set-review">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate(-1)} aria-label="Back">
          ‹
        </button>
        <h1>Review changes</h1>
      </header>
      <div className="page__scroll">
        {data ? (
          <Review changeSet={data} />
        ) : isPending ? null : (
          <EmptyState
            kind="empty-and-complete"
            level="h2"
            title="Nothing awaiting review."
            body="When the agent proposes a Change set, it waits here until you look."
          />
        )}
        <RememberedFacts />
      </div>
    </main>
  );
}

function Review({ changeSet }: { changeSet: PendingChangeSet }) {
  const { select, requestApproval, discard } = useChangeSetActions(changeSet.id);
  const [confirmingDiscard, setConfirmingDiscard] = useState(false);
  const selected = changeSet.lines.filter((line) => line.selected).length;
  const error = select.error ?? requestApproval.error ?? discard.error;
  const rows = (lines: ChangeSetLine[]) =>
    lines.map((line) => (
      <ChangeSetLineRow
        key={line.position}
        line={line}
        busy={select.isPending}
        onToggle={(next) => select.mutate({ position: line.position, selected: next })}
      />
    ));
  const history = changeSet.lines.filter((line) => line.rewrites_history);

  return (
    <section className="section panel cs-review" aria-labelledby="cs-summary">
      <h2 id="cs-summary" className="cs-review__summary">{changeSet.summary}</h2>
      <p className="cs-review__count" data-testid="cs-count">
        <span className="num">{selected}</span> of <span className="num">{changeSet.lines.length}</span> lines selected
      </p>
      <ul className="cs-review__lines">{rows(changeSet.lines.filter((line) => !line.rewrites_history))}</ul>
      {history.length > 0 && (
        <section className="cs-history" aria-labelledby="cs-history-heading" data-testid="cs-history">
          <h3 id="cs-history-heading" className="cs-history__heading">Rewrites history</h3>
          <p className="cs-history__note">These change days already closed — streaks, Best and coaching notes move.</p>
          <ul className="cs-review__lines">{rows(history)}</ul>
        </section>
      )}
      {error && <p className="cs-review__error" role="alert">{error.message}</p>}
      <footer className="cs-review__footer">
        <Button
          disabled={selected === 0 || requestApproval.isPending}
          onClick={() => requestApproval.mutate()}
        >
          Approve in Telegram
        </Button>
        {changeSet.approval_requested && (
          <p className="cs-review__sent" role="status">Sent to Telegram — tap ✅ there.</p>
        )}
        {confirmingDiscard ? (
          <div className="cs-review__discard" role="group" aria-label="Confirm discard">
            <span>Discard this Change set? Nothing will be applied.</span>
            <Button variant="secondary" className="btn--inline" onClick={() => discard.mutate()} disabled={discard.isPending}>
              Discard
            </Button>
            <Button variant="quiet" className="btn--inline" onClick={() => setConfirmingDiscard(false)}>
              Keep
            </Button>
          </div>
        ) : (
          <Button variant="quiet" className="cs-review__discard-open" onClick={() => setConfirmingDiscard(true)}>
            Discard
          </Button>
        )}
      </footer>
    </section>
  );
}
