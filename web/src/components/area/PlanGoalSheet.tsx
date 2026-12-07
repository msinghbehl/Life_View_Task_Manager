import '../forms/forms.css';
import './checkpoints.css';
import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { saveErrorText } from '../forms/createFormValidity';
import { buildPlan, monthEnds, parsePounds, splitTargets } from '../../lib/checkpointPlan';
import { checkpointsApi } from '../../lib/checkpointsApi';
import { formatMonthDay, todayIso } from '../../lib/dates';
import { formatAmount, formatAmountForInput } from '../../lib/units';

/**
 * Plan an Open-ended Goal into months (ticket 147b D7): a target date, today's
 * weight, the end weight, and one weight and one strength Checkpoint per month
 * end. The weight targets are proposed as an even split and every month but
 * the last is editable; the last is the end weight itself.
 *
 * ⚠️ The date and the measure are permanent once saved: the same deliberate
 * checkbox `CreateEntityForm` puts in front of a Habit's or Allowance's
 * permanent fields, and Save stays disabled until the whole plan is valid.
 */
export function PlanGoalSheet({ goalId, goalName, onClose }: { goalId: number; goalName: string; onClose: () => void }) {
  const today = todayIso();
  const [targetDate, setTargetDate] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [acknowledged, setAcknowledged] = useState(false);

  const due = monthEnds(today, targetDate);
  const from = parsePounds(start);
  const to = parsePounds(end);
  const proposal = from !== null && to !== null ? splitTargets(from, to, due.length) : [];
  const monthText = (i: number) => edits[due[i]] ?? (proposal[i] === undefined ? '' : formatAmountForInput(proposal[i], 'POUNDS'));
  const plan = buildPlan({ today, targetDate, start, end, months: due.slice(0, -1).map((_, i) => monthText(i)), acknowledged });

  // A new start, end or date is a new proposal; hand edits belong to the old one.
  const repropose = (set: (v: string) => void) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setEdits({});
    set(e.target.value);
  };

  const mutation = useMutation({
    mutationFn: () => {
      if (!plan.ok) throw new Error(plan.problem);
      return checkpointsApi.plan(goalId, plan.payload);
    },
    onSuccess: onClose,
  });

  return (
    <Sheet open onClose={onClose} title="Plan it">
      <p className="form-title">Plan “{goalName}”</p>
      <form className="form-body plan-sheet" onSubmit={(e) => { e.preventDefault(); mutation.mutate(); }}>
        <div className="perm-warning">
          <span aria-hidden="true">⚠</span>
          <span>
            <strong>The date and the weight measure are permanent.</strong> After this the Goal counts
            down to its date; only Extend moves it.
          </span>
        </div>
        <div className="field">
          <label htmlFor="plan-date">Target date <span className="row-badge">Permanent</span></label>
          <input id="plan-date" type="date" min={today} value={targetDate} onChange={repropose(setTargetDate)} />
        </div>
        <div className="plan-sheet__pair">
          <div className="field field--amount">
            <label htmlFor="plan-start">Today's weight (lb)</label>
            <input id="plan-start" type="text" inputMode="decimal" placeholder="215.0" value={start} onChange={repropose(setStart)} />
          </div>
          <div className="field field--amount">
            <label htmlFor="plan-end">End weight (lb)</label>
            <input id="plan-end" type="text" inputMode="decimal" placeholder="185.0" value={end} onChange={repropose(setEnd)} />
          </div>
        </div>

        {due.length > 0 && (
          <fieldset className="plan-months">
            <legend>Monthly Checkpoints</legend>
            <p className="field__hint">
              Split evenly; change any month. Each month also gets a strength Checkpoint: met when no lift
              goes 2 weeks without a Gain.
            </p>
            <ol>
              {due.map((d, i) => {
                const last = i === due.length - 1;
                return (
                  <li key={d} className="plan-month">
                    {last ? (
                      <span className="plan-month__date num">{formatMonthDay(d)}</span>
                    ) : (
                      <label htmlFor={`plan-month-${d}`} className="plan-month__date num">{formatMonthDay(d)}</label>
                    )}
                    {last ? (
                      <span className="plan-month__end num">
                        {to === null ? '—' : formatAmount(to, 'POUNDS')} <small>end weight</small>
                      </span>
                    ) : (
                      <input
                        id={`plan-month-${d}`}
                        className="num"
                        type="text"
                        inputMode="decimal"
                        value={monthText(i)}
                        onChange={(e) => setEdits((prev) => ({ ...prev, [d]: e.target.value }))}
                      />
                    )}
                    <span className="plan-month__strength">+ strength</span>
                  </li>
                );
              })}
            </ol>
          </fieldset>
        )}

        <div className="field-choice-list">
          <label>
            <input type="checkbox" checked={acknowledged} onChange={(e) => setAcknowledged(e.target.checked)} />
            I understand the date and measure are permanent
          </label>
        </div>

        {mutation.isError && <p className="form-notice" role="alert">{saveErrorText(mutation.error)}</p>}
        {!plan.ok && <p className="section-hint">{plan.problem}</p>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!plan.ok || mutation.isPending}>
            {mutation.isPending ? 'Saving…' : 'Save plan'}
          </Button>
        </div>
      </form>
    </Sheet>
  );
}
