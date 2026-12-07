import './card-editor.css';
import { useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { ExercisePicker } from './ExercisePicker';
import { useUnavailableExercises } from '../../hooks/useExerciseAvailability';
import { useAddSlot, useEditSlot, useRemoveSlot } from '../../hooks/useCardEdit';
import { refusalReason } from '../../lib/slotSwapApi';
import { addDefaults, editBody, fieldsFrom, parseFields, type SlotFields } from '../../lib/slotForm';
import type { NextCard, NextSlot } from '../../lib/cardEditApi';

interface SlotEditSheetProps {
  card: NextCard;
  /** The row tapped, or `null` for "Add exercise". */
  slot: NextSlot | null;
  onClose: () => void;
}

interface Picked {
  id: number;
  name: string;
  timed: boolean;
}

type Step = 'form' | 'pick' | 'remove';

/**
 * Edit one of a Card's Slots, or add one (ticket 153 D2). The figures open at
 * where the next Session opens and are sent back as shown (D3,
 * `lib/slotForm.ts`). Remove is a soft delete that past Sessions never see
 * (D6); a Card's last exercise has no Remove.
 */
export function SlotEditSheet({ card, slot, onClose }: SlotEditSheetProps) {
  const [step, setStep] = useState<Step>(slot ? 'form' : 'pick');
  const [query, setQuery] = useState('');
  const [picked, setPicked] = useState<Picked | null>(
    slot ? { id: slot.exercise_id, name: slot.exercise_name, timed: slot.timed } : null,
  );
  const [fields, setFields] = useState<SlotFields>(slot ? fieldsFrom(slot) : addDefaults(false));
  const { data: unavailable } = useUnavailableExercises();
  const edit = useEditSlot();
  const add = useAddSlot();
  const remove = useRemoveSlot();

  const hidden = new Set([...card.slots.map((s) => s.exercise_id), ...(unavailable?.map((u) => u.exercise_id) ?? [])]);
  const parsed = parseFields(fields);
  const body = slot && picked && typeof parsed !== 'string' ? editBody(slot, picked.id, parsed) : null;
  const write = slot ? edit : add;
  const pending = edit.isPending || add.isPending || remove.isPending;
  const reason = refusalReason(write.error ?? remove.error);
  const changed = slot != null && picked != null && picked.id !== slot.exercise_id;
  const title = slot ? `Edit ${slot.exercise_name}` : `Add to ${card.name}`;
  const unit = picked?.timed ? 'Seconds' : 'Rep';
  const set = (key: keyof SlotFields) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setFields({ ...fields, [key]: e.target.value });

  function pick(e: { id: number; name: string; timed: boolean }) {
    setPicked({ id: e.id, name: e.name, timed: e.timed });
    // A new exercise starts over (D3): no weight carries across. A new Slot
    // takes the defaults for what it counts, reps or seconds.
    setFields(slot ? { ...fields, opensAt: '' } : addDefaults(e.timed));
    setStep('form');
  }

  function save() {
    if (typeof parsed === 'string' || picked == null) return;
    if (slot) {
      if (body) edit.mutate({ slotId: slot.id, body }, { onSuccess: onClose });
    } else {
      add.mutate({ cardId: card.id, body: { exercise_id: picked.id, ...parsed } }, { onSuccess: onClose });
    }
  }

  return (
    <Sheet open onClose={onClose} title={title}>
      <div className="form-body swap-sheet card-editor-sheet">
        <p className="training-numpad__title">{title}</p>
        {step === 'pick' && (
          <>
            <ExercisePicker query={query} onQueryChange={setQuery} hidden={hidden} onPick={pick} />
            <div className="form-actions">
              <Button variant="quiet" onClick={() => (slot ? setStep('form') : onClose())}>
                {slot ? 'Back' : 'Cancel'}
              </Button>
            </div>
          </>
        )}
        {step === 'remove' && slot && (
          <>
            <p className="swap-sheet__effect" data-testid="remove-effect">
              {card.name} stops doing {slot.exercise_name}. Past sessions keep it.
            </p>
            {reason && <p className="row-error">{reason}</p>}
            <div className="form-actions">
              <Button variant="quiet" disabled={pending} onClick={() => setStep('form')}>
                Back
              </Button>
              <Button
                variant="primary"
                disabled={pending}
                onClick={() => remove.mutate(slot.id, { onSuccess: onClose })}
              >
                {remove.isPending ? 'Removing…' : `Remove ${slot.exercise_name}`}
              </Button>
            </div>
          </>
        )}
        {step === 'form' && picked && (
          <>
            <div className="field">
              <span className="card-editor-sheet__label">Exercise</span>
              <button
                type="button"
                className="card-editor-sheet__exercise"
                aria-label={`Change exercise (${picked.name})`}
                onClick={() => setStep('pick')}
              >
                <span>{picked.name}</span>
                <span className="card-editor-sheet__change">Change</span>
              </button>
              {changed && (
                <p className="hint" data-testid="slot-starts-over">
                  {picked.name} starts over at what you lift.
                </p>
              )}
            </div>
            <div className="card-editor-sheet__figures">
              <NumberField id="slot-sets" label="Sets" value={fields.sets} onChange={set('sets')} />
              <NumberField id="slot-lo" label={`${unit} low`} value={fields.repLo} onChange={set('repLo')} />
              <NumberField id="slot-hi" label={`${unit} high`} value={fields.repHi} onChange={set('repHi')} />
            </div>
            <div className="field">
              <label htmlFor="slot-opens-at">Opens at (lb)</label>
              <input
                id="slot-opens-at"
                type="text"
                inputMode="decimal"
                autoComplete="off"
                className="num"
                value={fields.opensAt}
                onChange={set('opensAt')}
              />
              <p className="hint">Blank: bodyweight, or pick your weight at the gym.</p>
            </div>
            {typeof parsed === 'string' && <p className="row-error">{parsed}</p>}
            {reason && <p className="row-error">{reason}</p>}
            <div className="form-actions">
              <Button variant="quiet" disabled={pending} onClick={onClose}>
                Cancel
              </Button>
              <Button
                variant="primary"
                disabled={pending || typeof parsed === 'string' || (slot != null && body == null)}
                onClick={save}
              >
                {write.isPending ? 'Saving…' : slot ? 'Save' : `Add ${picked.name}`}
              </Button>
            </div>
            {slot &&
              (card.slots.length + card.cardio_slots.length > 1 ? (
                <Button variant="secondary" className="card-editor-sheet__remove" onClick={() => setStep('remove')}>
                  Remove {slot.exercise_name}
                </Button>
              ) : (
                <p className="section-hint card-editor-sheet__remove">
                  {card.name} needs at least one exercise, so this one stays.
                </p>
              ))}
          </>
        )}
      </div>
    </Sheet>
  );
}

function NumberField(props: {
  id: string;
  label: string;
  value: string;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
}) {
  return (
    <div className="field">
      <label htmlFor={props.id}>{props.label}</label>
      <input
        id={props.id}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        className="num"
        value={props.value}
        onChange={props.onChange}
      />
    </div>
  );
}
