import { useState } from 'react';
import './warmup.css';
import { useSetExerciseUnavailable, useUnavailableExercises } from '../../hooks/useExerciseAvailability';
import { formatAmountNoSuffix, parseAmount } from '../../lib/units';
import { rangeText } from '../../lib/timedHold';
import {
  useExerciseDetail,
  useLogSet,
  useSetSlotIncrement,
} from '../../hooks/useTraining';
import type { ExerciseProgression, LoggedSet, SessionExerciseDetail } from '../../lib/trainingApi';
import { SetLogSheet } from './SetLogSheet';
import { EditSetSheet } from './EditSetSheet';
import { SetChips } from './SetChips';
import { targetLine } from './targetLine';
import { ExerciseInfoSheet } from './ExerciseInfoSheet';
import { SwapExerciseTool } from './SwapExerciseTool';
import { Button } from '../ui/Button';

interface ExerciseBlockProps {
  exercise: SessionExerciseDetail;
  programId: number;
  sessionId: number;
  /** The Session's Card, whose Slot a swap changes for good (ticket 150). */
  cardId: number;
  /** This exercise's slice of `GET /sessions/{id}/progression` (ticket
   * 108), `undefined` while still loading -- `undefined` is deliberately
   * indistinguishable from "no progression data" here, since the only
   * status this component reads (`needs_increment`) is never rendered
   * from a guess. */
  progression?: ExerciseProgression;
  /** The live Slot id backing this `(card_id, exercise_id)` pair, or
   * `undefined` if none resolves (the Slot was deleted/swapped since this
   * Session opened) -- the `needs_increment` prompt has nothing to
   * `PATCH` without it and hides its own write control rather than
   * failing silently against a stale id. */
  slotId?: number;
  /** Fires only from a confirmed log's `onSuccess` (ticket 130 D1), so a
   * failed log never starts the rest timer. */
  onSetLogged?: () => void;
}

/** `250` -> `"25 lb × 8"` (ticket 131). Scaled ints, one decimal (LVTM-0007). */
function formatWarmup(w: { load: number; reps: number }): string {
  const text = formatAmountNoSuffix(w.load, 'POUNDS');
  return `${text.endsWith('.0') ? text.slice(0, -2) : text} lb × ${w.reps}`;
}

/**
 * One frozen `prescribed_set` block (ticket 107's `/train` mockup): the
 * target line, tappable set chips, and the `ⓘ form` / `⊘ not available here` pair.
 *
 * ⚠️ Chips never truncate (LVTM-0021): the count rendered is
 * `max(target_sets, live logged sets)`, so a lifter who logs a sixth set
 * against a 5-set target still sees every one of them, not `+1 more`.
 *
 * ⚠️ Ticket 112's ramp-in: `set.load === 0` means UNKNOWN until the server
 * says otherwise. Ticket 144: `set.bodyweight` (a fold over the logs, never
 * worked out here) says the 0 is bodyweight, a real load. Once this exercise
 * has a logged set THIS session, its own load is treated as known for the
 * rest of the session -- see `loadUnknown`/`effectiveLoad` below.
 */
export function ExerciseBlock({
  exercise,
  programId,
  sessionId,
  cardId,
  progression,
  slotId,
  onSetLogged,
}: ExerciseBlockProps) {
  const { prescribed_set: set, logged_sets: logged, warmups } = exercise;
  const { data: exerciseDetail } = useExerciseDetail(set.exercise_id);
  const name = exerciseDetail?.name ?? `Exercise ${set.exercise_id}`;
  const equipmentClass = exerciseDetail?.equipment ?? null;

  const logSet = useLogSet(programId, sessionId);
  const setIncrement = useSetSlotIncrement();
  const toggleAvailability = useSetExerciseUnavailable();
  const { data: unavailableRows } = useUnavailableExercises();

  const [loggingSetNo, setLoggingSetNo] = useState<number | null>(null);
  const [editing, setEditing] = useState<{ set: LoggedSet; position: number } | null>(null);
  const [infoOpen, setInfoOpen] = useState(false);
  const [incrementText, setIncrementText] = useState('');

  const chipCount = Math.max(set.target_sets, logged.length);
  const complete = logged.length >= set.target_sets;

  // Unknown until this exercise has a logged set THIS session -- once it
  // does, the most recently logged load is the real figure to show and to
  // seed the next set's pad with, even though the frozen `prescribed_set
  // .load` itself stays whatever it was when the Session opened.
  const lastLogged = logged.length > 0 ? logged[logged.length - 1] : null;
  const loadUnknown = set.load === 0 && lastLogged == null && !set.bodyweight;
  const effectiveLoad = lastLogged ? lastLogged.load : set.load;

  // Per-exercise (ticket 123), not per equipment class: flagging is a note
  // for later -- this Session's frozen Slot below keeps rendering either way
  // (LVTM-0032).
  const exerciseUnavailable = unavailableRows?.some((r) => r.exercise_id === set.exercise_id) ?? false;

  // `calibrating` never asks for an increment; only `needs_increment` prompts.
  const needsIncrement = progression?.status === 'needs_increment';
  let parsedIncrement: number | null = null;
  let incrementParseError = false;
  if (incrementText.trim()) {
    try {
      const value = parseAmount(incrementText, 'POUNDS');
      if (value > 0) parsedIncrement = value;
      else incrementParseError = true;
    } catch {
      incrementParseError = true;
    }
  }

  return (
    <li className="training-exercise" data-complete={complete ? 'yes' : undefined}>
      <div className="training-exercise__head">
        <span className="training-exercise__name">{name}</span>
        <div className="training-exercise__tools">
          <SwapExerciseTool
            sessionId={sessionId}
            programId={programId}
            cardId={cardId}
            prescribedSetId={set.id}
            exerciseId={set.exercise_id}
            exerciseName={name}
            logged={logged}
            bodyweight={set.bodyweight}
            timed={set.timed}
            finished={false}
          />
          <button
            type="button"
            className="training-exercise__tool"
            aria-label={`Form cues for ${name}`}
            onClick={() => setInfoOpen(true)}
          >
            ⓘ
          </button>
          <button
            type="button"
            className="training-exercise__tool"
            aria-pressed={exerciseUnavailable}
            disabled={toggleAvailability.isPending}
            aria-label={
              exerciseUnavailable
                ? `${name} is marked unavailable at my gym -- tap to bring it back`
                : `Mark ${name} not available at my gym`
            }
            onClick={() =>
              toggleAvailability.mutate({
                exerciseId: set.exercise_id,
                unavailable: !exerciseUnavailable,
                name,
                equipment: equipmentClass,
              })
            }
          >
            ⊘
          </button>
        </div>
      </div>
      <p className="training-exercise__target num" data-load={loadUnknown ? 'unknown' : undefined}>
        {targetLine({ set, load: effectiveLoad, loadUnknown, bodyweight: set.bodyweight, progression })}
      </p>

      {logged.length === 0 && warmups.length > 0 && (
        <p className="training-warmup">
          <span className="training-warmup__label">Warm up</span>
          <span className="num">{warmups.map(formatWarmup).join(' · ')}</span>
        </p>
      )}

      {toggleAvailability.isSuccess && toggleAvailability.variables?.exerciseId === set.exercise_id && (
        <p className="training-equipment-note" role="status">
          {toggleAvailability.variables.unavailable
            ? `${name} marked unavailable here — tap ⊘ again to bring it back.`
            : `${name} marked available again.`}
        </p>
      )}
      {toggleAvailability.isError && toggleAvailability.variables?.exerciseId === set.exercise_id && (
        <p className="row-error">Couldn't update {name} — try again.</p>
      )}

      <SetChips
        exerciseName={name}
        count={chipCount}
        logged={logged}
        timed={set.timed}
        onEdit={(loggedSet, position) => setEditing({ set: loggedSet, position })}
        onLog={(position) => {
          logSet.reset();
          setLoggingSetNo(position);
        }}
      />

      {needsIncrement && slotId != null && (
        <div className="training-increment-prompt">
          <p className="training-increment-prompt__copy">
            {name} earned a jump, but its smallest increment isn't set. What's the smallest jump on
            this machine?
          </p>
          <div className="training-increment-prompt__row">
            <input
              type="text"
              inputMode="decimal"
              className="training-increment-prompt__input num"
              placeholder="lb"
              aria-label={`Smallest increment for ${name}, in pounds`}
              value={incrementText}
              onChange={(e) => setIncrementText(e.target.value)}
            />
            <Button
              variant="secondary"
              className="btn--inline"
              disabled={setIncrement.isPending || parsedIncrement == null}
              onClick={() => {
                if (parsedIncrement == null) return;
                setIncrement.mutate(
                  { slotId, increment: parsedIncrement },
                  { onSuccess: () => setIncrementText('') },
                );
              }}
            >
              {setIncrement.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
          {incrementParseError && (
            <p className="row-error">Enter a positive number, like 5 or 2.5.</p>
          )}
          {setIncrement.isError && <p className="row-error">Couldn't save that — try again.</p>}
        </div>
      )}

      {loggingSetNo != null && (
        <SetLogSheet
          kind="log"
          label={`Log a set — ${name}`}
          heading={name}
          subheading={`Set ${loggingSetNo} of ${set.target_sets} · target ${rangeText(set.rep_lo, set.rep_hi, set.timed, '–')}`}
          seed={{
            // The previous set's reps (seconds, for a hold), else the top of the range; effort is never carried over.
            reps: lastLogged ? lastLogged.reps : set.rep_hi,
            load: effectiveLoad,
            loadUnknown,
            bodyweight: set.bodyweight,
            timed: set.timed,
            rir: null,
          }}
          pending={logSet.isPending ? 'save' : null}
          error={logSet.isError ? "Couldn't save that set — try again." : null}
          onCancel={() => {
            logSet.reset();
            setLoggingSetNo(null);
          }}
          onConfirm={(values) =>
            logSet.mutate(
              { prescribedSetId: set.id, ...values },
              {
                onSuccess: () => {
                  setLoggingSetNo(null);
                  onSetLogged?.();
                },
              },
            )
          }
        />
      )}
      {editing && (
        <EditSetSheet
          set={editing.set}
          position={editing.position}
          exerciseName={name}
          repLo={set.rep_lo}
          repHi={set.rep_hi}
          bodyweight={set.bodyweight}
          timed={set.timed}
          correction={false}
          onClose={() => setEditing(null)}
        />
      )}
      {infoOpen && <ExerciseInfoSheet exerciseId={set.exercise_id} onClose={() => setInfoOpen(false)} />}
    </li>
  );
}
