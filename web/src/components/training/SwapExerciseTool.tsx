import { useState } from 'react';
import { SwapExerciseSheet } from './SwapExerciseSheet';

type SwapExerciseToolProps = Omit<Parameters<typeof SwapExerciseSheet>[0], 'onClose'>;

/** The `Swap` tool in an exercise block's header and the sheet it opens
 * (ticket 150). The caller renders it only while the block has no live sets:
 * swapping would re-label lifted sets as another exercise. */
export function SwapExerciseTool(props: SwapExerciseToolProps) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="training-exercise__tool training-exercise__tool--text"
        aria-label={`Swap ${props.exerciseName} for another exercise`}
        onClick={() => setOpen(true)}
      >
        Swap
      </button>
      {open && <SwapExerciseSheet {...props} onClose={() => setOpen(false)} />}
    </>
  );
}
