import '../forms/forms.css';
import './close-goal.css';
import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { saveErrorText } from '../forms/createFormValidity';
import { closeGoalApi, extendGoalApi, MAX_EXTENSIONS, type CloseKind } from '../../lib/goalsApi';
import { addDays, formatMonthDay, todayIso } from '../../lib/dates';

/** "Mar 4, 2027": a closed Goal's date outlives the year it was set in. */
export function formatCloseDate(iso: string): string {
  return `${formatMonthDay(iso)}, ${iso.slice(0, 4)}`;
}

/**
 * Close a dated Goal as Achieved or Missed (ticket 161), or Extend it (163).
 * Extend needs a new date and a reason, and uses one of three extensions;
 * with none left it is shown disabled. Neither choice is
 * preselected, even for a measured Goal at or past its target (LVTM-0011:
 * reaching a target is a prompt, never a state change). Missed is not red:
 * `--bad` marks a failure the system detected, not a choice in a form
 * (LVTM-0036). Irreversible, so Confirm waits for a choice.
 */
export function CloseGoalSheet({
  goalId,
  goalName,
  targetDate,
  slipCount,
  onClose,
}: {
  goalId: number;
  goalName: string;
  targetDate: string;
  slipCount: number;
  onClose: () => void;
}) {
  const [choice, setChoice] = useState<CloseKind | 'extend' | null>(null);
  const [newDate, setNewDate] = useState('');
  const [reason, setReason] = useState('');
  const tomorrow = addDays(todayIso(), 1);
  const left = MAX_EXTENSIONS - slipCount;
  const mutation = useMutation({
    mutationFn: async () => {
      if (choice === 'extend') await extendGoalApi.extend(goalId, { target_date: newDate, reason });
      else await closeGoalApi.close(goalId, choice as CloseKind);
    },
    onSuccess: onClose,
  });
  const ready = choice === 'extend' ? newDate >= tomorrow && reason.trim() !== '' : choice !== null;
  const due = formatCloseDate(targetDate);
  return (
    <Sheet open onClose={onClose} title="Close this goal">
      <p className="form-title">Close “{goalName}”</p>
      <form
        className="form-body"
        onSubmit={(e) => {
          e.preventDefault();
          if (choice && ready) mutation.mutate();
        }}
      >
        <p className="section-hint">Target date {due}</p>
        <fieldset className="close-goal__choices">
          <legend className="visually-hidden">How did it end?</legend>
          <label className="close-goal__choice">
            <input type="radio" name="close-kind" value="achieved" checked={choice === 'achieved'} onChange={() => setChoice('achieved')} />
            <span>
              <strong>Achieved</strong>
              <small>Earns this Goal’s XP.</small>
            </span>
          </label>
          <label className="close-goal__choice">
            <input type="radio" name="close-kind" value="missed" checked={choice === 'missed'} onChange={() => setChoice('missed')} />
            <span>
              <strong>Missed</strong>
              <small>Counts as forgone on {due}; no XP is taken.</small>
            </span>
          </label>
          <label className="close-goal__choice" aria-disabled={left <= 0 || undefined}>
            <input type="radio" name="close-kind" value="extend" disabled={left <= 0} checked={choice === 'extend'} onChange={() => setChoice('extend')} />
            <span>
              <strong>Extend</strong>
              <small>
                {left <= 0
                  ? 'No extensions left'
                  : `Uses extension ${slipCount + 1} of ${MAX_EXTENSIONS} (${left - 1} left after this). It stays on your record.`}
              </small>
            </span>
          </label>
        </fieldset>
        {choice === 'extend' && (
          <>
            <div className="field">
              <label htmlFor="extend-date">New target date</label>
              <input id="extend-date" type="date" min={tomorrow} value={newDate} onChange={(e) => setNewDate(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="extend-reason">Reason</label>
              <input id="extend-reason" type="text" value={reason} onChange={(e) => setReason(e.target.value)} />
            </div>
          </>
        )}
        <p className="section-hint">{choice === 'extend' ? 'The old date and your reason are kept.' : 'This can’t be undone.'}</p>
        {mutation.isError && <p className="form-notice" role="alert">{saveErrorText(mutation.error)}</p>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!ready || mutation.isPending}>
            {mutation.isPending ? 'Saving…' : choice === 'extend' ? 'Extend goal' : 'Close goal'}
          </Button>
        </div>
      </form>
    </Sheet>
  );
}

/** The quiet text button under a dated, Active Goal. */
export function CloseGoalButton({ goalId, goalName, targetDate, slipCount }: { goalId: number; goalName: string; targetDate: string; slipCount: number }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="close-goal__open" onClick={() => setOpen(true)}>
        Close this goal…
      </button>
      {open && <CloseGoalSheet goalId={goalId} goalName={goalName} targetDate={targetDate} slipCount={slipCount} onClose={() => setOpen(false)} />}
    </>
  );
}
