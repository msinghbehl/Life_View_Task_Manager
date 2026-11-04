import { useState } from 'react';
import { useFreezeCommitment, useUnfreezeCommitment } from '../../hooks/useCommitmentEdits';
import { FreezeTrend } from './FreezeTrend';

interface FreezeButtonProps {
  kind: 'habit' | 'allowance';
  entityId: number;
  day: string;
  name: string;
  /** Already frozen for this day — the control says so and stops
   * offering, rather than silently writing a second overlapping pause. */
  paused: boolean;
  /** The pause covering this day, when the commitment's OWN pause is what
   * covers it (ticket 119). `null` when it is frozen for another reason. */
  pauseId?: number | null;
  /** Whether that pause is the SOLE reason, i.e. whether voiding it here
   * would actually unfreeze anything.
   *
   * ⚠️ Computed server-side, never re-derived from the flags below. A
   * client copy of the rule would drift from `core`'s. */
  pauseUndoableHere?: boolean;
  /** Frozen because the whole day is (ticket 83) — undone for the day,
   * not for one commitment. */
  pauseDayFrozen?: boolean;
  /** Frozen by the standing rest-day rule (ticket 103) — undone by
   * changing the rule, not this row. */
  pauseRestDay?: boolean;
  /** Days frozen in the current CALENDAR month (ticket 117).
   *
   * ⚠️ Replaces the trailing-30-day figure this control used to show.
   * That one never RESET — it only dropped days off the back — so "when
   * does this clear?" had no answer at all. The month answers it; the
   * trend in the confirm step is what stops the answer being a clean
   * slate on the 1st (ticket 98's count exists to be uncomfortable). */
  frozenDaysThisMonth?: number;
}

/** Above this many frozen days in 30, the count renders on the button
 * itself instead of only in the confirm step. Not a penalty and not a
 * limit — you can still freeze. It just stops being invisible.
 *
 * ⚠️ Deliberately NOT a tuned urgency threshold of the kind LVTM-0021
 * forbids: it gates *disclosure*, never an alert or a refusal, and the
 * number it reveals was always true. */
const VISIBLE_AT = 3;

/**
 * Freeze one Habit or Allowance for today (ticket 98).
 *
 * > *"I think that keeps it honest otherwise it can become a save from
 * > slip up button."*
 *
 * The worry is right; the note is not what answers it. A reason is
 * self-reported justification, written by the only reader, at the moment
 * of maximum motivation to justify — LVTM-0014 already refuses to let a
 * self-reported magnitude price anything, and a self-reported reason is
 * the same class of input.
 *
 * Two things do the work instead:
 *
 * 1. **The clock.** The server refuses any day before today, so this is
 *    always a *prediction* ("I won't get to this"), never a verdict
 *    edit. Freezing a closed day is a Correction and lives elsewhere
 *    (ticket 84). This component never re-derives that rule — it is not
 *    rendered for a past day, and the server refuses anyway.
 * 2. **The count.** `frozenDaysThisMonth` surfaces how often this has
 *    been pressed, right next to the streak it protected — and the
 *    confirm step shows the months before it, so a reset never means a
 *    clean slate (ticket 117).
 *
 * ⚠️ The reason is asked for, but not *required*. A mandatory field
 * guarantees a sentence, not an honest one — and it would train the
 * habit of typing something to get past the dialog, which is worse than
 * an honest blank.
 */
export function FreezeButton({
  kind,
  entityId,
  day,
  name,
  paused,
  pauseId,
  pauseUndoableHere,
  pauseDayFrozen,
  pauseRestDay,
  frozenDaysThisMonth,
}: FreezeButtonProps) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const freeze = useFreezeCommitment(kind, entityId);
  const unfreeze = useUnfreezeCommitment(kind, entityId);

  if (paused) {
    // ⚠️ Ticket 119. This was a static `<span>frozen</span>` — a state
    // with no way out. That is the one-way affordance ticket 90 was
    // raised to remove from the gauge row, reintroduced one component
    // over: you could freeze by mistake and the only undo was a
    // terminal.
    //
    // ⚠️ The control appears ONLY when this row's own pause is the sole
    // cause. Frozen by a whole-day freeze or by the standing rest-day
    // rule, voiding it would change nothing visible — so the row says
    // which it is instead of offering a button that lies.
    if (pauseUndoableHere && pauseId != null) {
      return (
        <button
          type="button"
          className="freeze freeze--on freeze--undo"
          aria-label={`Un-freeze "${name}" for ${day}`}
          disabled={unfreeze.isPending}
          title={unfreeze.isError ? "Couldn't un-freeze that — try again" : undefined}
          onClick={() => unfreeze.mutate(pauseId)}
        >
          {unfreeze.isPending ? '…' : 'frozen ✕'}
        </button>
      );
    }
    const why = pauseRestDay ? 'rest day' : pauseDayFrozen ? 'day frozen' : 'frozen';
    return (
      <span
        className="freeze freeze--on"
        title={
          pauseRestDay
            ? `"${name}" is not due — ${day} is a rest day. Change the rule to alter that.`
            : pauseDayFrozen
              ? `"${name}" is not due — the whole of ${day} is frozen.`
              : `"${name}" is frozen for ${day}`
        }
      >
        {why}
      </span>
    );
  }

  // ⚠️ Ticket 117. The CALENDAR month, not the trailing 30 days.
  //
  // ⚠️ A reset buys legibility at a price: eight freezes on 30 September
  // read as zero on 1 October, and a count that clears itself is exactly
  // the save-from-slip-up softening ticket 98 refused. The price is paid
  // by the trend — the confirm step below shows last month beside this
  // one, so the slate is never actually clean while you are deciding.
  const thisMonth = frozenDaysThisMonth ?? 0;
  const often = thisMonth >= VISIBLE_AT;

  if (!open) {
    return (
      <button
        type="button"
        className={`freeze${often ? ' freeze--often' : ''}`}
        aria-label={`Freeze "${name}" for ${day}`}
        onClick={() => setOpen(true)}
      >
        {/* ⚠️ Ticket 115. The word is its own element so a narrow
          * viewport can drop it and keep the glyph: with the label, this
          * control pushed the row to 419px on a 390px screen and the `+`
          * — the row's primary affordance — ended up off-screen. The
          * count stays visible at every width, because hiding the thing
          * that makes freezing honest (ticket 98) to save pixels would
          * trade the wrong one away. */}
        <span className="freeze__glyph" aria-hidden="true">
          ❄
        </span>
        <span className="freeze__label">freeze</span>
        {often && <span className="freeze__count">{thisMonth} this mo</span>}
      </button>
    );
  }

  return (
    <span className="freeze-confirm">
      <input
        type="text"
        className="freeze-confirm__reason"
        placeholder="why? (optional)"
        value={reason}
        autoFocus
        maxLength={120}
        onChange={(e) => setReason(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') setOpen(false);
          if (e.key === 'Enter') freeze.mutate({ day, reason: reason.trim() || undefined });
        }}
      />
      {/* ⚠️ Shown at the moment of the decision, not buried in a history
          screen. "You have frozen this 6 times in 30 days" is only
          useful while you can still change your mind. */}
      {/* ⚠️ Last month beside this one, at the moment of the decision
          (ticket 117). The month reset is only honest while the previous
          bucket is in view — otherwise the 1st hands you a clean slate,
          which is the thing ticket 98 exists to prevent. */}
      <FreezeTrend kind={kind} entityId={entityId} thisMonth={thisMonth} />
      <button
        type="button"
        className="freeze freeze--go"
        disabled={freeze.isPending}
        onClick={() => freeze.mutate({ day, reason: reason.trim() || undefined })}
      >
        {freeze.isPending ? '…' : 'confirm'}
      </button>
      <button type="button" className="freeze" onClick={() => setOpen(false)}>
        cancel
      </button>
      {freeze.isError && <span className="freeze-confirm__error">couldn't freeze that</span>}
    </span>
  );
}
