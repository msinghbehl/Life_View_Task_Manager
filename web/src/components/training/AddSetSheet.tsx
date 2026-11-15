import type { LoggedSet } from '../../lib/trainingApi';
import type { SetValues } from '../../lib/trainingSetsApi';
import { rangeText } from '../../lib/timedHold';
import { useBackfillSet } from '../../hooks/useSetEdits';
import { SetLogSheet } from './SetLogSheet';

interface AddSetSheetProps {
  sessionId: number;
  prescribedSetId: number;
  /** Which empty chip it is on screen, 1-based. */
  position: number;
  exerciseName: string;
  targetSets: number;
  repLo: number;
  repHi: number;
  load: number;
  /** Load 0 is bodyweight on this exercise (ticket 144). */
  bodyweight: boolean;
  /** A hold (ticket 155): seconds, no effort. */
  timed: boolean;
  /** The exercise's live sets, whose last one seeds the pad as in an open Session. */
  logged: LoggedSet[];
  onClose: () => void;
}

/** Add a set to a finished Session: LVTM-0025's Backfill (ticket 149), never
 * an ordinary log. It leaves the rest timer alone: the workout is over. */
export function AddSetSheet({
  sessionId,
  prescribedSetId,
  position,
  exerciseName,
  targetSets,
  repLo,
  repHi,
  load,
  bodyweight,
  timed,
  logged,
  onClose,
}: AddSetSheetProps) {
  const backfill = useBackfillSet(sessionId);
  const last = logged.length > 0 ? logged[logged.length - 1] : null;

  return (
    <SetLogSheet
      kind="log"
      backfill
      label={`Add set ${position} — ${exerciseName}`}
      heading={`Add set ${position}`}
      subheading={`${exerciseName} · set ${position} of ${targetSets} · target ${rangeText(repLo, repHi, timed, '–')}`}
      seed={{
        reps: last ? last.reps : repHi,
        load: last ? last.load : load,
        loadUnknown: load === 0 && last == null && !bodyweight,
        bodyweight,
        timed,
        rir: null,
      }}
      pending={backfill.isPending ? 'save' : null}
      error={backfill.isError ? "Couldn't add that set — try again." : null}
      onCancel={() => {
        backfill.reset();
        onClose();
      }}
      onConfirm={(values: SetValues) =>
        backfill.mutate({ prescribedSetId, values }, { onSuccess: onClose })
      }
    />
  );
}
