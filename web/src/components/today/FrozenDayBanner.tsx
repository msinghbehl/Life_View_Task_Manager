import { useDayFreeze } from '../../hooks/useDayFreeze';
import { todayIso } from '../../lib/dates';

/**
 * Declares today off, and says so when it is (ticket 83).
 *
 * ⚠️ A frozen day looks almost identical to a normal one — the gauges
 * still read, the habits still list, the numbers still move when you log.
 * The single difference is that nothing is *owed*, and that is invisible
 * until the day closes and no Forgone appears. So the state has to be
 * stated on the page, not inferred from an absence.
 *
 * ⚠️ Not `--bad`, and not in the alert zone. A rest day is a deliberate,
 * healthy act, not a failure or an outstanding obligation —
 * [LVTM-0021](../../../../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md)
 * admits only "a persistent, decaying condition that nothing will
 * re-announce", and this is a state the user chose and can see.
 *
 * ⚠️ The control is hidden, never disabled, on a day that cannot change.
 * `Today` is always today, so `can_change` is only false in the edge case
 * where the page is open across midnight — a vanishing control there is
 * right, because the day genuinely closed and freezing it retroactively
 * is a different act (LVTM-0025), not a greyed-out version of this one.
 *
 * ⚠️ Two parts of one state, rendered in two places (LVTM-0036): the
 * `control` pill lives in the hero under the status line, and the
 * `banner` stays full width above everything. Each part renders nothing
 * in the other's state, so the page never shows the control and the
 * banner together.
 */
export function FrozenDayBanner({ part }: { part: 'control' | 'banner' }) {
  const day = todayIso();
  const { state, freeze, unfreeze } = useDayFreeze(day);

  if (!state) return null;

  if (!state.frozen) {
    if (part === 'banner' || !state.can_change) return null;
    return (
      <div className="freeze-row">
        {/* ⚠️ The label alone left "does that freeze everything?"
          * unanswered — the user asked exactly that. The bot's own
          * confirmation spells the scope out (ticket 85); the web control
          * said less about the identical act, so it says it here. */}
        <button
          type="button"
          className="freeze-row__set"
          disabled={freeze.isPending}
          title="Every daily Habit and Allowance stops being due today. Weekly and monthly ones still count. Tasks are not affected."
          onClick={() => freeze.mutate()}
        >
          {freeze.isPending ? 'Freezing…' : 'Freeze today'}
        </button>
      </div>
    );
  }

  if (part === 'control') return null;

  return (
    <div className="freeze-banner" role="status">
      <span className="freeze-banner__text">
        <strong>Today is frozen.</strong> Every daily Habit and Allowance stops being due —
        nothing is missed and no streak breaks. Anything you log still counts and still earns.{' '}
        <em>
          Weekly and monthly ones still count (freeze one on its own from its ⋯), and Tasks are
          not affected.
        </em>
        {state.reason ? ` (${state.reason})` : ''}
      </span>
      {state.can_change && (
        <button
          type="button"
          className="freeze-banner__undo"
          disabled={unfreeze.isPending}
          onClick={() => unfreeze.mutate()}
        >
          {unfreeze.isPending ? 'Unfreezing…' : 'Unfreeze'}
        </button>
      )}
    </div>
  );
}
