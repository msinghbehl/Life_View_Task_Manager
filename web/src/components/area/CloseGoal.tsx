import '../forms/forms.css';
import './close-goal.css';
import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { saveErrorText } from '../forms/createFormValidity';
import { closeGoalApi, type CloseKind } from '../../lib/goalsApi';
import { formatMonthDay } from '../../lib/dates';

/** "Mar 4, 2027": a closed Goal's date outlives the year it was set in. */
export function formatCloseDate(iso: string): string {
  return `${formatMonthDay(iso)}, ${iso.slice(0, 4)}`;
}

/**
 * Close a dated Goal as Achieved or Missed (ticket 161). Neither choice is
 * preselected, even for a measured Goal at or past its target (LVTM-0011:
 * reaching a target is a prompt, never a state change). Missed is not red:
 * `--bad` marks a failure the system detected, not a choice in a form
 * (LVTM-0036). Irreversible, so Confirm waits for a choice.
 */
export function CloseGoalSheet({
  goalId,
  goalName,
  targetDate,
  onClose,
}: {
  goalId: number;
  goalName: string;
  targetDate: string;
  onClose: () => void;
}) {
  const [choice, setChoice] = useState<CloseKind | null>(null);
  const mutation = useMutation({
    mutationFn: (kind: CloseKind) => closeGoalApi.close(goalId, kind),
    onSuccess: onClose,
  });
  const due = formatCloseDate(targetDate);
  return (
    <Sheet open onClose={onClose} title="Close this goal">
      <p className="form-title">Close “{goalName}”</p>
      <form
        className="form-body"
        onSubmit={(e) => {
          e.preventDefault();
          if (choice) mutation.mutate(choice);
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
        </fieldset>
        <p className="section-hint">This can’t be undone.</p>
        {mutation.isError && <p className="form-notice" role="alert">{saveErrorText(mutation.error)}</p>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!choice || mutation.isPending}>
            {mutation.isPending ? 'Closing…' : 'Close goal'}
          </Button>
        </div>
      </form>
    </Sheet>
  );
}

/** The quiet text button under a dated, Active Goal. */
export function CloseGoalButton({ goalId, goalName, targetDate }: { goalId: number; goalName: string; targetDate: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="close-goal__open" onClick={() => setOpen(true)}>
        Close this goal…
      </button>
      {open && <CloseGoalSheet goalId={goalId} goalName={goalName} targetDate={targetDate} onClose={() => setOpen(false)} />}
    </>
  );
}
