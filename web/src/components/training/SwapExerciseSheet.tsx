import './swap-sheet.css';
import { useDeferredValue, useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { SegmentedControl } from '../ui/SegmentedControl';
import { useProgramDetail } from '../../hooks/useTraining';
import { useUnavailableExercises } from '../../hooks/useExerciseAvailability';
import { useExerciseSearch, useSwapExercise } from '../../hooks/useSlotSwap';
import { refusalReason, type ExerciseSummary } from '../../lib/slotSwapApi';
import { formatAmount } from '../../lib/units';
import { countText } from '../../lib/timedHold';
import type { LoggedSet } from '../../lib/trainingApi';

interface SwapExerciseSheetProps {
  sessionId: number;
  programId: number;
  cardId: number;
  prescribedSetId: number;
  exerciseId: number;
  exerciseName: string;
  /** This block's live sets, which move to the new exercise unchanged (ticket 152). */
  logged: LoggedSet[];
  /** Load 0 is bodyweight on this exercise (ticket 144). */
  bodyweight: boolean;
  /** A hold (ticket 155): its sets read in seconds. */
  timed: boolean;
  /** A finished Session: the swap is a Correction, and the sheet says so. */
  finished: boolean;
  onClose: () => void;
}

const CORRECTION_NOTE = 'This session is finished. Swapping changes what the record says you did.';

type Scope = 'for-good' | 'session';
const SCOPES: { value: Scope; label: string }[] = [
  { value: 'for-good', label: 'From now on' },
  { value: 'session', label: 'Just this session' },
];

/** `bodyweight × 4`, `BW + 25.0 lb × 6`, `135.0 lb × 8`. */
function setText(set: LoggedSet, bodyweight: boolean, timed: boolean): string {
  const load = formatAmount(set.load, 'POUNDS');
  const weight = set.load === 0 ? 'bodyweight' : bodyweight ? `BW + ${load}` : load;
  return `${weight} × ${countText(set.reps, timed)}`;
}

/** "Your 2 logged sets (bodyweight × 4, bodyweight × 3) move to Chin-Up." */
function SetsLine({
  logged,
  bodyweight,
  timed,
  to,
}: {
  logged: LoggedSet[];
  bodyweight: boolean;
  timed: boolean;
  to: string;
}) {
  const n = logged.length;
  return (
    <p className="swap-sheet__effect" data-testid="swap-sets">
      Your <span className="num">{n}</span> logged {n === 1 ? 'set' : 'sets'} (
      <span className="num">{logged.map((s) => setText(s, bodyweight, timed)).join(', ')}</span>) {n === 1 ? 'moves' : 'move'}{' '}
      to {to}.
    </p>
  );
}

/**
 * Swap an exercise (tickets 150, 152): pick from the catalogue, pick a scope,
 * then confirm a sentence that names every effect. From now on, the Card
 * changes for good, this Session's slot changes with it, and the new exercise
 * starts over at "pick your weight". Just this session, only this Session's
 * slot changes. Either way the logged sets move with it, unchanged.
 *
 * Hidden from the picker: what this Card already does (the server refuses a
 * second Slot of one exercise) and what is flagged unavailable at the gym.
 */
export function SwapExerciseSheet(props: SwapExerciseSheetProps) {
  const { sessionId, programId, cardId, prescribedSetId, exerciseId, exerciseName, logged, bodyweight, timed, finished, onClose } =
    props;
  const [query, setQuery] = useState('');
  const [scope, setScope] = useState<Scope>('for-good');
  const [picked, setPicked] = useState<ExerciseSummary | null>(null);
  const search = useExerciseSearch(useDeferredValue(query.trim()));
  const { data: program } = useProgramDetail(programId);
  const { data: unavailable } = useUnavailableExercises();
  const swap = useSwapExercise(sessionId);

  const card = program?.cards.find((c) => c.id === cardId);
  const cardName = card?.name ?? 'this card';
  const hidden = new Set([
    exerciseId,
    ...(card?.slots.map((s) => s.exercise_id) ?? []),
    ...(unavailable?.map((u) => u.exercise_id) ?? []),
  ]);
  const results = (search.data?.items ?? []).filter((e) => !hidden.has(e.id));
  const unshown = (search.data?.total ?? 0) - (search.data?.items.length ?? 0);
  const otherCards = picked
    ? (program?.cards ?? []).filter((c) => c.id !== cardId && c.slots.some((s) => s.exercise_id === picked.id))
    : [];
  const reason = refusalReason(swap.error);

  return (
    <Sheet open onClose={onClose} title={`Swap ${exerciseName}`}>
      <div className="form-body swap-sheet">
        <p className="training-numpad__title">Swap {exerciseName}</p>
        {finished && (
          <p className="training-numpad__banner" role="note">
            <span className="training-numpad__banner-tag">Correction</span> {CORRECTION_NOTE}
          </p>
        )}
        {picked == null ? (
          <>
            <div className="field">
              <label htmlFor="swap-search">Search exercises</label>
              <input
                id="swap-search"
                type="text"
                enterKeyHint="search"
                autoComplete="off"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            {search.isError ? (
              <p className="row-error">Couldn't load exercises — try again.</p>
            ) : (
              <ul className="swap-sheet__results" aria-label="Exercises">
                {results.map((e) => (
                  <li key={e.id}>
                    <button type="button" className="swap-sheet__result" onClick={() => setPicked(e)}>
                      <span className="swap-sheet__result-name">{e.name}</span>
                      {e.equipment && <span className="swap-sheet__result-meta">{e.equipment}</span>}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {search.isSuccess && results.length === 0 && <p className="section-hint">No exercise matches.</p>}
            {unshown > 0 && (
              <p className="section-hint">
                <span className="num">{unshown}</span> more match — keep typing to narrow them.
              </p>
            )}
            <div className="form-actions">
              <Button variant="quiet" onClick={onClose}>
                Cancel
              </Button>
            </div>
          </>
        ) : (
          <>
            <div className="swap-sheet__scope">
              <SegmentedControl label="How long" options={SCOPES} value={scope} onChange={setScope} />
            </div>
            {scope === 'for-good' ? (
              <p className="swap-sheet__effect" data-testid="swap-effect">
                From now on {cardName} does {picked.name} instead of {exerciseName}. This session's slot
                becomes {picked.name} too. Its weight starts over at what you lift.
                {otherCards.length > 0 &&
                  ` ${picked.name} on ${otherCards.map((c) => c.name).join(' and ')} keeps its own weights.`}
              </p>
            ) : (
              <p className="swap-sheet__effect" data-testid="swap-effect">
                This session's {exerciseName} becomes {picked.name}. {cardName} still does {exerciseName} next
                time.
              </p>
            )}
            {logged.length > 0 && <SetsLine logged={logged} bodyweight={bodyweight} timed={timed} to={picked.name} />}
            {swap.isError && <p className="row-error">{reason ?? "Couldn't swap — try again."}</p>}
            <div className="form-actions">
              <Button
                variant="quiet"
                disabled={swap.isPending}
                onClick={() => {
                  swap.reset();
                  setPicked(null);
                }}
              >
                Back
              </Button>
              <Button
                variant="primary"
                disabled={swap.isPending}
                onClick={() =>
                  swap.mutate(
                    { prescribedSetId, exerciseId: picked.id, forGood: scope === 'for-good' },
                    { onSuccess: onClose },
                  )
                }
              >
                {swap.isPending ? 'Swapping…' : `Swap to ${picked.name}`}
              </Button>
            </div>
          </>
        )}
      </div>
    </Sheet>
  );
}
