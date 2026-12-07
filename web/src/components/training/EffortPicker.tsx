import { EFFORTS, type Rir } from '../../lib/setEntry';

interface EffortPickerProps {
  value: Rir | null;
  onPick: (rir: Rir) => void;
}

/** "How many reps were left", answered independently for every set. Optional:
 * nothing is picked on open, and tapping the picked one clears it. */
export function EffortPicker({ value, onPick }: EffortPickerProps) {
  return (
    <div className="training-numpad__effort" role="radiogroup" aria-label="How many reps were left">
      {EFFORTS.map((effort) => (
        <button
          type="button"
          role="radio"
          key={effort.rir}
          aria-checked={value === effort.rir}
          className="training-numpad__effort-option"
          onClick={() => onPick(effort.rir)}
        >
          {effort.label}
        </button>
      ))}
    </div>
  );
}
