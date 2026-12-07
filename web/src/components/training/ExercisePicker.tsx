import './swap-sheet.css';
import { useDeferredValue, useId } from 'react';
import { useExerciseSearch } from '../../hooks/useSlotSwap';
import type { ExerciseKind, ExerciseSummary } from '../../lib/slotSwapApi';

interface ExercisePickerProps {
  /** The search text. Held by the sheet, so stepping Back keeps it. */
  query: string;
  onQueryChange: (query: string) => void;
  /** Exercises not to offer: what the Card already does, what the gym lacks. */
  hidden: ReadonlySet<number>;
  onPick: (exercise: ExerciseSummary) => void;
  /** Which catalogue: strength (the default) or cardio (ticket 176). */
  kind?: ExerciseKind;
}

/**
 * The searchable exercise catalogue (ticket 154's ranked `GET /exercises?q=`),
 * shared by the Swap sheet (150, 152) and the Card editor (153).
 */
export function ExercisePicker({ query, onQueryChange, hidden, onPick, kind = 'strength' }: ExercisePickerProps) {
  const inputId = useId();
  const search = useExerciseSearch(useDeferredValue(query.trim()), kind);
  const results = (search.data?.items ?? []).filter((e) => !hidden.has(e.id));
  const unshown = (search.data?.total ?? 0) - (search.data?.items.length ?? 0);

  return (
    <>
      <div className="field">
        <label htmlFor={inputId}>Search exercises</label>
        <input
          id={inputId}
          type="text"
          enterKeyHint="search"
          autoComplete="off"
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
        />
      </div>
      {search.isError ? (
        <p className="row-error">Couldn't load exercises — try again.</p>
      ) : (
        <ul className="swap-sheet__results" aria-label="Exercises">
          {results.map((e) => (
            <li key={e.id}>
              <button type="button" className="swap-sheet__result" onClick={() => onPick(e)}>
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
    </>
  );
}
