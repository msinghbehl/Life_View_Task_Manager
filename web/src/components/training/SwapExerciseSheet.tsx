import './swap-sheet.css';
import { useDeferredValue, useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { useProgramDetail } from '../../hooks/useTraining';
import { useUnavailableExercises } from '../../hooks/useExerciseAvailability';
import { useExerciseSearch, useSwapExercise } from '../../hooks/useSlotSwap';
import { refusalReason, type ExerciseSummary } from '../../lib/slotSwapApi';

interface SwapExerciseSheetProps {
  sessionId: number;
  programId: number;
  cardId: number;
  prescribedSetId: number;
  exerciseId: number;
  exerciseName: string;
  /** A finished Session: the swap is a Correction, and the sheet says so. */
  finished: boolean;
  onClose: () => void;
}

const CORRECTION_NOTE = 'This session is finished. Swapping changes what the record says you did.';

/**
 * Swap an exercise for good (ticket 150): pick from the catalogue, then
 * confirm a sentence that names every permanent effect. The Card changes for
 * good, this Session's slot changes with it, and the new exercise starts over
 * at "pick your weight".
 *
 * Hidden from the picker: what this Card already does (the server refuses a
 * second Slot of one exercise) and what is flagged unavailable at the gym.
 */
export function SwapExerciseSheet(props: SwapExerciseSheetProps) {
  const { sessionId, programId, cardId, prescribedSetId, exerciseId, exerciseName, finished, onClose } = props;
  const [query, setQuery] = useState('');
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
            <p className="swap-sheet__effect" data-testid="swap-effect">
              From now on {cardName} does {picked.name} instead of {exerciseName}. This session's slot
              becomes {picked.name} too. Its weight starts over at what you lift.
              {otherCards.length > 0 &&
                ` ${picked.name} on ${otherCards.map((c) => c.name).join(' and ')} keeps its own weights.`}
            </p>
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
                onClick={() => swap.mutate({ prescribedSetId, exerciseId: picked.id }, { onSuccess: onClose })}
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
