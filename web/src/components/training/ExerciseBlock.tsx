import { useState } from 'react';
import './warmup.css';
import { useSetExerciseUnavailable, useUnavailableExercises } from '../../hooks/useExerciseAvailability';
import { formatAmount, formatAmountNoSuffix, parseAmount } from '../../lib/units';
import {
  useExerciseDetail,
  useLogSet,
  useSetRir,
  useSetSlotIncrement,
} from '../../hooks/useTraining';
import type { ExerciseProgression, SessionExerciseDetail } from '../../lib/trainingApi';
import { SetLogSheet } from './SetLogSheet';
import { ExerciseInfoSheet } from './ExerciseInfoSheet';
import { Button } from '../ui/Button';

interface ExerciseBlockProps {
  exercise: SessionExerciseDetail;
  programId: number;
  sessionId: number;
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

/** 0 = failed, 1 = 1-2 left, 3 = 3+ left (LVTM-0032/`core.training.session_log`).
 * ⚠️ Every value here is a literal `number`, never `true`/`false` -- see
 * `trainingApi.ts`'s module docstring for why that distinction is
 * load-bearing on this exact field. */
const RIR_OPTIONS: { value: 0 | 1 | 3; label: string }[] = [
  { value: 0, label: 'Failed' },
  { value: 1, label: '1-2 left' },
  { value: 3, label: '3+ left' },
];

/**
 * One frozen `prescribed_set` block (ticket 107's `/train` mockup): the
 * target line, tappable set chips, the per-exercise RIR row, and the
 * `ⓘ form` / `⊘ not available here` pair.
 *
 * ⚠️ Chips never truncate (LVTM-0021): the count rendered is
 * `max(target_sets, live logged sets)`, so a lifter who logs a sixth set
 * against a 5-set target still sees every one of them, not `+1 more`.
 *
 * ⚠️ Ticket 112's ramp-in: `set.load === 0` means UNKNOWN, never a real
 * zero (`load < 0` is refused at the DB layer, so `0` is the one value
 * the domain reserves for "never priced yet"). Once this exercise has a
 * logged set THIS session, its own load is treated as known for the rest
 * of the session -- see `loadUnknown`/`effectiveLoad` below.
 */
export function ExerciseBlock({
  exercise,
  programId,
  sessionId,
  progression,
  slotId,
  onSetLogged,
}: ExerciseBlockProps) {
  const { prescribed_set: set, logged_sets: logged, rir, warmups } = exercise;
  const { data: exerciseDetail } = useExerciseDetail(set.exercise_id);
  const name = exerciseDetail?.name ?? `Exercise ${set.exercise_id}`;
  const equipmentClass = exerciseDetail?.equipment ?? null;

  const logSet = useLogSet(programId, sessionId);
  const setRir = useSetRir(programId, sessionId);
  const setIncrement = useSetSlotIncrement();
  const toggleAvailability = useSetExerciseUnavailable();
  const { data: unavailableRows } = useUnavailableExercises();

  const [loggingSetNo, setLoggingSetNo] = useState<number | null>(null);
  const [infoOpen, setInfoOpen] = useState(false);
  const [incrementText, setIncrementText] = useState('');

  const chipCount = Math.max(set.target_sets, logged.length);
  const complete = logged.length >= set.target_sets;

  // Unknown until this exercise has a logged set THIS session -- once it
  // does, the most recently logged load is the real figure to show and to
  // seed the next set's pad with, even though the frozen `prescribed_set
  // .load` itself stays whatever it was when the Session opened.
  const lastLogged = logged.length > 0 ? logged[logged.length - 1] : null;
  const loadUnknown = set.load === 0 && lastLogged == null;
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
        {loadUnknown
          ? `${set.target_sets} × ${set.rep_lo}-${set.rep_hi} — pick your weight`
          : `${set.target_sets} × ${set.rep_lo}-${set.rep_hi} @ ${formatAmount(effectiveLoad, 'POUNDS')}`}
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

      <ul className="training-chips" aria-label={`Sets for ${name}`}>
        {Array.from({ length: chipCount }, (_, i) => {
          const done = logged[i];
          return (
            <li key={i}>
              {done ? (
                <span className="training-chip training-chip--done num" title={`${done.reps} reps`}>
                  {done.reps}
                </span>
              ) : (
                <button
                  type="button"
                  className="training-chip"
                  onClick={() => {
                    logSet.reset();
                    setLoggingSetNo(i + 1);
                  }}
                >
                  {i + 1}
                </button>
              )}
            </li>
          );
        })}
      </ul>

      <div className="training-rir" role="group" aria-label={`How did ${name} feel`}>
        {RIR_OPTIONS.map((opt) => (
          <button
            type="button"
            key={opt.value}
            className="training-rir__btn"
            aria-pressed={rir === opt.value}
            disabled={setRir.isPending}
            onClick={() => setRir.mutate({ prescribedSetId: set.id, rir: opt.value })}
          >
            {opt.label}
          </button>
        ))}
      </div>
      {setRir.isError && <p className="row-error">Couldn't save that — try again.</p>}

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
          exerciseName={name}
          setNumber={loggingSetNo}
          targetSets={set.target_sets}
          repLo={set.rep_lo}
          repHi={set.rep_hi}
          prescribedLoad={effectiveLoad}
          loadUnknown={loadUnknown}
          pending={logSet.isPending}
          error={logSet.isError}
          onCancel={() => {
            logSet.reset();
            setLoggingSetNo(null);
          }}
          onConfirm={(reps, load) =>
            logSet.mutate(
              { prescribedSetId: set.id, reps, load },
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
      {infoOpen && <ExerciseInfoSheet exerciseId={set.exercise_id} onClose={() => setInfoOpen(false)} />}
    </li>
  );
}
