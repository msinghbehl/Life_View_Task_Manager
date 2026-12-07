import { fieldsFromBout } from '../../lib/boutEntry';
import type { Bout } from '../../lib/cardioApi';
import { refusalReason } from '../../lib/slotSwapApi';
import { useCorrectBout, useVoidBout } from '../../hooks/useCardio';
import { BoutLogSheet } from './BoutLogSheet';

interface EditBoutSheetProps {
  bout: Bout;
  exerciseName: string;
  /** What the subheading says after the name: the prescription, or the date. */
  context: string;
  /** True on a finished Session: the sheet says so. */
  correction: boolean;
  onClose: () => void;
}

/** Correct or void one Bout. Both are Corrections (LVTM-0025); the server's
 * refusal, such as a correction that changes nothing, is shown as it says it. */
export function EditBoutSheet({ bout, exerciseName, context, correction, onClose }: EditBoutSheetProps) {
  const correct = useCorrectBout();
  const remove = useVoidBout();
  const failed = correct.error ?? remove.error;
  return (
    <BoutLogSheet
      kind="edit"
      correction={correction}
      label={`Edit bout — ${exerciseName}`}
      heading="Edit bout"
      subheading={`${exerciseName} · ${context}`}
      seed={fieldsFromBout(bout)}
      pending={correct.isPending ? 'save' : remove.isPending ? 'remove' : null}
      error={failed ? (refusalReason(failed) ?? "Couldn't save that change — try again.") : null}
      onCancel={onClose}
      onSave={(values) => {
        remove.reset();
        correct.mutate({ boutId: bout.id, values }, { onSuccess: onClose });
      }}
      onRemove={() => {
        correct.reset();
        remove.mutate(bout.id, { onSuccess: onClose });
      }}
    />
  );
}
