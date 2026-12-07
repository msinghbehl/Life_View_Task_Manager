import './card-editor.css';
import './cardio.css';
import { useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import type { CardioSlot } from '../../lib/cardioApi';
import type { NextCard } from '../../lib/cardEditApi';
import { refusalReason } from '../../lib/slotSwapApi';
import {
  cardioDefaults,
  cardioEditBody,
  cardioFieldsFrom,
  parseCardioFields,
  type CardioFormFields,
} from '../../lib/cardioSlotForm';
import { useAddCardioSlot, useEditCardioSlot, useRemoveCardioSlot } from '../../hooks/useCardio';
import { AddCardioExercise } from './AddCardioExercise';
import { ExercisePicker } from './ExercisePicker';
import { ZonePicker } from './ZonePicker';

interface CardioSlotEditSheetProps {
  card: NextCard;
  /** The row tapped, or `null` for "Add cardio". */
  slot: CardioSlot | null;
  onClose: () => void;
}

type Step = 'form' | 'pick' | 'remove';

/** Add or edit a cardio Slot (ticket 176 D2): a minutes range, a Zone, a step
 * (blank is 5, 0 is an interval) and notes. Remove is a soft delete that past
 * Sessions never see. */
export function CardioSlotEditSheet({ card, slot, onClose }: CardioSlotEditSheetProps) {
  const [step, setStep] = useState<Step>(slot ? 'form' : 'pick');
  const [query, setQuery] = useState('');
  const [picked, setPicked] = useState(slot ? { id: slot.exercise_id, name: slot.exercise_name } : null);
  const [fields, setFields] = useState<CardioFormFields>(slot ? cardioFieldsFrom(slot) : cardioDefaults);
  const add = useAddCardioSlot();
  const edit = useEditCardioSlot();
  const remove = useRemoveCardioSlot();

  const parsed = parseCardioFields(fields);
  const body = slot && picked && typeof parsed !== 'string' ? cardioEditBody(slot, picked.id, parsed) : null;
  const write = slot ? edit : add;
  const pending = add.isPending || edit.isPending || remove.isPending;
  const reason = refusalReason(write.error ?? remove.error);
  const title = slot ? `Edit ${slot.exercise_name}` : `Add cardio to ${card.name}`;
  const hidden = new Set(card.cardio_slots.map((s) => s.exercise_id));
  const set = (key: 'minLo' | 'minHi' | 'increment' | 'notes') => (e: React.ChangeEvent<HTMLInputElement>) =>
    setFields({ ...fields, [key]: e.target.value });
  const pick = (e: { id: number; name: string }) => {
    setPicked({ id: e.id, name: e.name });
    setStep('form');
  };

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
            <ExercisePicker kind="cardio" query={query} onQueryChange={setQuery} hidden={hidden} onPick={pick} />
            <AddCardioExercise onAdded={pick} />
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
              <Button variant="primary" disabled={pending} onClick={() => remove.mutate(slot.id, { onSuccess: onClose })}>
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
            </div>
            <div className="bout-fields__pair">
              <TextField id="cardio-lo" label="Minutes low" value={fields.minLo} onChange={set('minLo')} />
              <TextField id="cardio-hi" label="Minutes high" value={fields.minHi} onChange={set('minHi')} />
            </div>
            <ZonePicker value={fields.zone} onPick={(zone) => setFields({ ...fields, zone })} />
            <TextField id="cardio-step" label="Step (min)" value={fields.increment} onChange={set('increment')} />
            <p className="hint">Blank: 5 minutes. 0: an interval that never grows.</p>
            <TextField id="cardio-notes" label="Notes" value={fields.notes} onChange={set('notes')} text />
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

function TextField(props: {
  id: string;
  label: string;
  value: string;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  text?: boolean;
}) {
  return (
    <div className="field">
      <label htmlFor={props.id}>{props.label}</label>
      <input
        id={props.id}
        type="text"
        inputMode={props.text ? 'text' : 'numeric'}
        autoComplete="off"
        className={props.text ? undefined : 'num'}
        value={props.value}
        onChange={props.onChange}
      />
    </div>
  );
}
