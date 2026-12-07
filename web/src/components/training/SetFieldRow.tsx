import { useId } from 'react';
import { STEP_LABEL, type Field } from '../../lib/setEntry';

interface SetFieldRowProps {
  field: Field;
  name: 'Reps' | 'Seconds' | 'Weight';
  /** What the field shows: "10", "47.5 lb", or "—" for an unknown weight. */
  text: string;
  active: boolean;
  onSelect: () => void;
  onStep: (direction: 1 | -1) => void;
}

/** `[−] value [+]`. The value is the toggle that says where the keypad types. */
export function SetFieldRow({ field, name, text, active, onSelect, onStep }: SetFieldRowProps) {
  const valueId = useId();
  const step = STEP_LABEL[field];
  return (
    <div className="training-numpad__field" role="group" aria-label={name} data-field={field}>
      <span className="training-numpad__field-label" aria-hidden="true">
        {name}
      </span>
      <button
        type="button"
        className="training-numpad__step"
        aria-label={`Decrease by ${step}`}
        onClick={() => onStep(-1)}
      >
        −
      </button>
      <button
        type="button"
        className="training-numpad__value"
        aria-label={name}
        aria-describedby={valueId}
        aria-pressed={active}
        onClick={onSelect}
      >
        <span id={valueId} className="num">
          {text}
        </span>
      </button>
      <button
        type="button"
        className="training-numpad__step"
        aria-label={`Increase by ${step}`}
        onClick={() => onStep(1)}
      >
        +
      </button>
    </div>
  );
}
