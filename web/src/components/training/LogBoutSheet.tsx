import { emptyFields, prescriptionLine } from '../../lib/boutEntry';
import type { PrescribedBout } from '../../lib/cardioApi';
import { useSessionBout } from '../../hooks/useCardio';
import { BoutLogSheet } from './BoutLogSheet';

interface LogBoutSheetProps {
  sessionId: number;
  prescribed: PrescribedBout;
  /** A finished Session: this is a Backfill (LVTM-0025), on its own route. */
  backfill: boolean;
  onClose: () => void;
}

/** Log a Bout against a Session's cardio prescription. The Zone opens at the
 * prescribed one; the one you pick is what is sent. */
export function LogBoutSheet({ sessionId, prescribed, backfill, onClose }: LogBoutSheetProps) {
  const write = useSessionBout(sessionId, backfill);
  const name = prescribed.exercise_name;
  return (
    <BoutLogSheet
      kind="log"
      backfill={backfill}
      label={`${backfill ? 'Add' : 'Log'} bout — ${name}`}
      heading={backfill ? 'Add bout' : 'Log bout'}
      subheading={`${name} · ${prescriptionLine(prescribed)}`}
      seed={emptyFields(prescribed.zone)}
      pending={write.isPending ? 'save' : null}
      error={write.isError ? `Couldn't ${backfill ? 'add' : 'log'} that bout — try again.` : null}
      onCancel={() => {
        write.reset();
        onClose();
      }}
      onConfirm={(values) => write.mutate({ prescribedBoutId: prescribed.id, values }, { onSuccess: onClose })}
    />
  );
}
