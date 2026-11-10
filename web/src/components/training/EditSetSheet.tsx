import type { LoggedSet } from '../../lib/trainingApi';
import type { SetValues } from '../../lib/trainingSetsApi';
import { useCorrectSet, useRemoveSet } from '../../hooks/useSetEdits';
import { SetLogSheet } from './SetLogSheet';

interface EditSetSheetProps {
  set: LoggedSet;
  /** Which chip it is on screen, 1-based. */
  position: number;
  exerciseName: string;
  repLo: number;
  repHi: number;
  /** True on a finished Session: the sheet says so (D5). */
  correction: boolean;
  onClose: () => void;
}

/** Edit or remove one logged set. Both are Corrections (LVTM-0025) and both
 * leave the rest timer alone: only logging a set is a reason to rest (130). */
export function EditSetSheet({
  set,
  position,
  exerciseName,
  repLo,
  repHi,
  correction,
  onClose,
}: EditSetSheetProps) {
  const correct = useCorrectSet();
  const remove = useRemoveSet();

  const pending = correct.isPending ? 'save' : remove.isPending ? 'remove' : null;
  const error = correct.isError
    ? "Couldn't save that change — try again."
    : remove.isError
      ? "Couldn't remove that set — try again."
      : null;

  return (
    <SetLogSheet
      kind="edit"
      correction={correction}
      label={`Edit set ${position} — ${exerciseName}`}
      heading={`Edit set ${position}`}
      subheading={`${exerciseName} · target ${repLo}–${repHi}`}
      seed={{ reps: set.reps, load: set.load, loadUnknown: false, rir: set.rir }}
      pending={pending}
      error={error}
      onCancel={onClose}
      onSave={(values: SetValues) => {
        remove.reset();
        correct.mutate({ loggedSetId: set.id, values }, { onSuccess: onClose });
      }}
      onRemove={() => {
        correct.reset();
        remove.mutate(set.id, { onSuccess: onClose });
      }}
    />
  );
}
