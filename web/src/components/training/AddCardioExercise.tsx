import { useState } from 'react';
import { Button } from '../ui/Button';
import { refusalReason } from '../../lib/slotSwapApi';
import { useAddCardioExercise } from '../../hooks/useCardio';
import { useEquipment } from '../../hooks/useTraining';

interface AddCardioExerciseProps {
  onAdded: (exercise: { id: number; name: string }) => void;
}

/** "Add your own" (D2): a cardio Exercise the dataset lacks, such as an
 * outdoor run or a swim. Only cardio may be added (LVTM-0043). */
export function AddCardioExercise({ onAdded }: AddCardioExerciseProps) {
  const [name, setName] = useState('');
  const [equipment, setEquipment] = useState('');
  const { data: rows } = useEquipment();
  const add = useAddCardioExercise();
  const trimmed = name.trim();

  return (
    <fieldset className="cardio-add-own">
      <legend className="card-editor-sheet__label">Add your own</legend>
      <div className="field">
        <label htmlFor="cardio-own-name">Name</label>
        <input id="cardio-own-name" type="text" autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="cardio-own-equipment">Equipment</label>
        <select id="cardio-own-equipment" value={equipment} onChange={(e) => setEquipment(e.target.value)}>
          <option value="">None</option>
          {(rows ?? []).map((row) => (
            <option key={row.equipment} value={row.equipment}>
              {row.equipment}
            </option>
          ))}
        </select>
      </div>
      {add.error && <p className="row-error">{refusalReason(add.error) ?? "Couldn't add it — try again."}</p>}
      <Button
        variant="secondary"
        disabled={!trimmed || add.isPending}
        onClick={() =>
          add.mutate(
            { name: trimmed, equipment: equipment || null },
            { onSuccess: ({ id }) => onAdded({ id, name: trimmed }) },
          )
        }
      >
        {add.isPending ? 'Adding…' : trimmed ? `Add ${trimmed}` : 'Add'}
      </Button>
    </fieldset>
  );
}
