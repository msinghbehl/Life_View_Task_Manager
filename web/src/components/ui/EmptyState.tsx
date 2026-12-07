import './empty-state.css';
import type { EmptyReason } from '../../lib/types';

export type FailureKind = EmptyReason | 'unreachable';

interface EmptyStateProps {
  kind: FailureKind;
  title: string;
  body: React.ReactNode;
  actionLabel?: string;
  onAction?: () => void;
  /** Most call sites nest this inside a `<section>` under its own `h2`
   * (default `h3` fits there); a handful stand directly under a page's
   * `h1` with no `h2` in between (a fully drained/empty page, or an
   * `unreachable` page with no other heading at all) and must pass
   * `level` explicitly or axe-core's `heading-order`/`page-has-heading-one`
   * rules correctly flag the skipped level -- a real gap this phase's
   * own accessibility pass caught across `/inbox`, `/areas`, the sweep
   * and motivation library pages, and `OfflineGate`. */
  level?: 'h1' | 'h2' | 'h3';
}

const GLYPH: Record<FailureKind, string> = {
  'empty-and-correct': '–',
  'empty-and-complete': '✓',
  'empty-and-broken': '!',
  unreachable: '⊘',
};

const ZONE_CLASS: Record<FailureKind, string> = {
  'empty-and-correct': 'estate--plain',
  'empty-and-complete': 'estate--good',
  // ⚠️ Corrected during review: an earlier pass read the prototype's
  // default cold-open UI state (`?opt=sharedZone`) as its recorded
  // decision and gave both failure states one shared, `--bad`-free zone.
  // The actual settled decision
  // (updates/shipped/21-empty-states-and-app-shell.md, D1) is the
  // opposite: "broken borrows `--bad`, unreachable stays neutral" won,
  // matching the ticket's own explicit test requirement. `empty-and-broken`
  // is a genuine fetch failure and earns the alarm treatment;
  // `unreachable` is routine (LVTM-0005's own framing) and must stay
  // calmer, naming Tailscale rather than looking like an app bug.
  'empty-and-broken': 'estate--bad',
  unreachable: 'estate--zone',
};

/**
 * The one shared component rendering all four empty/failure states
 * (ticket 28's cross-cutting requirement). `empty-and-broken` and
 * `unreachable` share a visual zone but are told apart by glyph and copy
 * — `unreachable` is deliberately calmer and always names Tailscale by
 * name, never `--bad`-tinted (LVTM-0005/LVTM-0028).
 */
export function EmptyState({ kind, title, body, actionLabel, onAction, level = 'h3' }: EmptyStateProps) {
  const Heading = level;
  return (
    <div
      className={`estate ${ZONE_CLASS[kind]}`}
      data-empty-kind={kind}
      role={kind === 'empty-and-broken' || kind === 'unreachable' ? 'alert' : undefined}
    >
      <div className="estate__glyph" aria-hidden="true">
        {GLYPH[kind]}
      </div>
      <Heading className="estate__title">{title}</Heading>
      <p className="estate__body">{body}</p>
      {actionLabel && onAction && (
        <button type="button" className="estate__action" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

/** Maps a widget's own `EmptyState` envelope straight onto the shared
 * component, adding the `fix_action` label when the server sent one. */
export function EmptyStateFromServer({
  reason,
  message,
  fixAction,
  onFix,
  level,
}: {
  reason: EmptyReason;
  message: string;
  fixAction?: string;
  onFix?: () => void;
  level?: 'h1' | 'h2' | 'h3';
}) {
  return (
    <EmptyState
      kind={reason}
      title={
        reason === 'empty-and-complete'
          ? 'Nothing outstanding'
          : reason === 'empty-and-broken'
            ? "Couldn't load this"
            : 'Nothing here yet'
      }
      body={message}
      actionLabel={fixAction}
      onAction={onFix}
      level={level}
    />
  );
}

/** A drained list inside a panel: one quiet line, not a card. The panel is
 * already the surface, and a big green block inside it would shout over
 * the rows that still need doing (LVTM-0036). Keeps the empty-state kind
 * attribute so the shared tests and styling hooks still find it. */
export function QuietWin({ text }: { text: string }) {
  return (
    <p className="quiet-win" data-empty-kind="empty-and-complete">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M5 12.5l4.5 4.5L19 7.5" />
      </svg>
      {text}
    </p>
  );
}

/** An empty-and-correct slot inside a panel: one quiet line, not a circle
 * and a headline. Nothing is wrong, so nothing is made to look like an
 * event (LVTM-0036). */
export function QuietNote({ title, body }: { title: string; body: string }) {
  return (
    <p className="quiet-note" data-empty-kind="empty-and-correct">
      <strong>{title}.</strong> {body}
    </p>
  );
}
