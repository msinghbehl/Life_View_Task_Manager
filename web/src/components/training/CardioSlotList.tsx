import { Button } from '../ui/Button';
import { prescriptionLine } from '../../lib/boutEntry';
import type { NextCard } from '../../lib/cardEditApi';
import { useReorderCardioSlots } from '../../hooks/useCardio';

interface CardioSlotListProps {
  card: NextCard;
  /** A cardio Slot's id, or `null` for "Add cardio". */
  onEdit: (slotId: number | null) => void;
}

/** A Card's cardio Slots, after its strength Slots in their own order (175 D5),
 * each `Zone 2 · 25–35 min`, plus the Add cardio action (176 D2). */
export function CardioSlotList({ card, onEdit }: CardioSlotListProps) {
  const reorder = useReorderCardioSlots();
  const ids = card.cardio_slots.map((s) => s.id);
  const move = (index: number, by: -1 | 1) => {
    const next = [...ids];
    [next[index], next[index + by]] = [next[index + by], next[index]];
    reorder.mutate({ cardId: card.id, slotIds: next });
  };

  return (
    <>
      {card.cardio_slots.length > 0 && (
        <ol className="rows card-editor__slots" aria-label={`${card.name} cardio`}>
          {card.cardio_slots.map((slot, index) => (
            <li key={slot.id} className="card-editor__slot">
              <button
                type="button"
                className="card-editor__row"
                aria-label={`Edit ${slot.exercise_name}`}
                aria-describedby={`cardio-${slot.id}-figures`}
                onClick={() => onEdit(slot.id)}
              >
                <span className="row-name">{slot.exercise_name}</span>
                <span className="card-editor__figures num" id={`cardio-${slot.id}-figures`}>
                  <span>{prescriptionLine(slot)}</span>
                </span>
              </button>
              <span className="card-editor__moves">
                {([-1, 1] as const).map((by) => (
                  <button
                    key={by}
                    type="button"
                    className="card-editor__move"
                    aria-label={`Move ${slot.exercise_name} ${by < 0 ? 'up' : 'down'}`}
                    disabled={reorder.isPending || index + by < 0 || index + by >= ids.length}
                    onClick={() => move(index, by)}
                  >
                    {by < 0 ? '↑' : '↓'}
                  </button>
                ))}
              </span>
            </li>
          ))}
        </ol>
      )}
      {reorder.isError && <p className="row-error">Couldn't move it — try again.</p>}
      <Button
        variant="secondary"
        className="card-editor__add"
        aria-label={`Add cardio to ${card.name}`}
        onClick={() => onEdit(null)}
      >
        Add cardio
      </Button>
    </>
  );
}
