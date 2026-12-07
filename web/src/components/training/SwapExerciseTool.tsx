import { useState } from 'react';
import { SwapExerciseSheet } from './SwapExerciseSheet';

type SwapExerciseToolProps = Omit<Parameters<typeof SwapExerciseSheet>[0], 'onClose'>;

/** The `Swap` tool in an exercise block's header and the sheet it opens
 * (ticket 150), on every block: logged sets move with the swap (ticket 152). */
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
