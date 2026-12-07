import { useState } from 'react';
import { useFreezeCommitment, useUnfreezeCommitment } from '../../hooks/useCommitmentEdits';
import { SnowGlyph } from '../streak/glyphs';
import { FreezeTrend } from './FreezeTrend';
import type { FreezeState } from './freezeRules';

export type FreezePeriod = 'day' | 'week' | 'month';

interface FreezeActionProps extends FreezeState {
  kind: 'habit' | 'allowance';
  entityId: number;
  day: string;
  name: string;
  /**
   * ⚠️ Ticket 127. A pause excuses every period it touches, so freezing a
   * weekly item for one day lets its WHOLE week off. Since a whole-day
   * freeze no longer reaches weekly items, this is the way to do that, and
   * the label must say so rather than "today".
   */
  period: FreezePeriod;
  /** Closes the row menu once a freeze or un-freeze has been written. */
  onDone: () => void;
}

/**
 * Freeze one Habit or Allowance for today, from the row's `⋯` menu
 * (ticket 98; moved off the row by the streak redesign).
 *
 * > *"I think that keeps it honest otherwise it can become a save from
 * > slip up button."*
 *
 * Two things do that work, not a required reason:
 *
 * 1. **The clock.** The server refuses any day before today, so this is
 *    always a *prediction* ("I won't get to this"), never a verdict edit.
 *    Freezing a closed day is a Correction and lives elsewhere.
 * 2. **The count.** `frozenDaysThisMonth` shows on this action every time,
 *    and the confirm step shows the months before it, so the 1st never
 *    hands you a clean slate (ticket 117). It also rides the row itself
 *    once it is loud (`freezeIsLoud`).
 *
 * ⚠️ The reason is asked for, not *required*: a mandatory field
 * guarantees a sentence, not an honest one.
 *
 * ⚠️ Un-freeze is offered ONLY when this row's own pause is the sole
 * cause (ticket 119, computed server-side). Frozen by a whole-day freeze
 * or the standing rest-day rule, voiding it would change nothing, so the
 * action says which it is instead of offering a button that lies.
 */
export function FreezeAction({
  kind,
  entityId,
  day,
  name,
  period,
  onDone,
  paused,
  pauseId,
  pauseUndoableHere,
  pauseDayFrozen,
  pauseRestDay,
  frozenDaysThisMonth,
}: FreezeActionProps) {
  const [confirming, setConfirming] = useState(false);
  const [reason, setReason] = useState('');
  const freeze = useFreezeCommitment(kind, entityId);
  const unfreeze = useUnfreezeCommitment(kind, entityId);
  const thisMonth = frozenDaysThisMonth ?? 0;
  const count = <span className="act__count num">{thisMonth} this month</span>;

  if (paused) {
    if (pauseUndoableHere && pauseId != null) {
      return (
        <>
          <button
            type="button"
            className="act"
            aria-label={`Un-freeze "${name}" for ${day}`}
            disabled={unfreeze.isPending}
            onClick={() => unfreeze.mutate(pauseId, { onSuccess: onDone })}
          >
            <SnowGlyph />
            <span>
              {unfreeze.isPending ? 'Unfreezing…' : 'Unfreeze today'}
              <small>It will be due again today</small>
            </span>
            {count}
          </button>
          {unfreeze.isError && (
            <p className="act__error" role="alert">
              Couldn't un-freeze that. Try again.
            </p>
          )}
        </>
      );
    }
    const why = pauseRestDay
      ? `${day} is a rest day. Change the rest-day rule to alter that.`
      : pauseDayFrozen
        ? `The whole of ${day} is frozen. Un-freeze the day from the top of Today.`
        : `"${name}" is frozen for ${day}.`;
    return (
      <div className="act act--static">
        <SnowGlyph />
        <span>
          Resting today
          <small>{why}</small>
        </span>
        {count}
      </div>
    );
  }

  if (!confirming) {
    return (
      <button
        type="button"
        className="act"
        aria-label={period === 'day' ? `Freeze "${name}" for ${day}` : `Freeze "${name}" for this ${period}`}
        onClick={() => setConfirming(true)}
      >
        <SnowGlyph />
        <span>
          {period === 'day' ? 'Freeze today' : `Freeze this ${period}`}
          <small>
            {period === 'day' ? 'Not due today' : `This ${period} is not owed`}. The streak holds and
            nothing is earned.
          </small>
        </span>
        {count}
      </button>
    );
  }

  const submit = () => freeze.mutate({ day, reason: reason.trim() || undefined }, { onSuccess: onDone });
  return (
    <div className="act act--confirm">
      <label className="act__reason">
        <span>Why? (optional)</span>
        <input
          type="text"
          placeholder="why? (optional)"
          value={reason}
          autoFocus
          maxLength={120}
          onChange={(e) => setReason(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') submit();
          }}
        />
      </label>
      <FreezeTrend kind={kind} entityId={entityId} thisMonth={thisMonth} />
      <div className="act__buttons">
        <button type="button" className="act__go" disabled={freeze.isPending} onClick={submit}>
          {freeze.isPending ? '…' : 'confirm'}
        </button>
        <button type="button" className="act__cancel" onClick={() => setConfirming(false)}>
          cancel
        </button>
      </div>
      {freeze.isError && (
        <p className="act__error" role="alert">
          couldn't freeze that
        </p>
      )}
    </div>
  );
}
