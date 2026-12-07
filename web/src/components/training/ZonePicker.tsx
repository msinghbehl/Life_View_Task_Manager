import { useId } from 'react';
import { ZONES, type Zone } from '../../lib/cardioApi';

/** The watch's Zone, 1 to 5 (LVTM-0043): one is always picked. */
export function ZonePicker({ value, onPick }: { value: Zone; onPick: (zone: Zone) => void }) {
  const id = useId();
  return (
    <div className="field">
      <span className="card-editor-sheet__label" id={id}>
        Zone
      </span>
      <div className="training-numpad__effort" role="radiogroup" aria-labelledby={id}>
        {ZONES.map((zone) => (
          <button
            type="button"
            role="radio"
            key={zone}
            aria-checked={value === zone}
            aria-label={`Zone ${zone}`}
            className="training-numpad__effort-option num"
            onClick={() => onPick(zone)}
          >
            {zone}
          </button>
        ))}
      </div>
    </div>
  );
}
