import { useId } from 'react';
import { DISTANCE_UNIT, type BoutFields as Fields } from '../../lib/boutEntry';
import { ZonePicker } from './ZonePicker';

interface BoutFieldsProps {
  fields: Fields;
  onChange: (fields: Fields) => void;
}

/**
 * The four measures of a Bout, typed off the watch (LVTM-0043): duration as
 * minutes and seconds, the Zone the watch reported, and optionally the
 * distance and average heart rate. No effort control: a Bout has no RIR.
 * Every input is the mono face with tabular numerals (LVTM-0036).
 */
export function BoutFieldsEditor({ fields, onChange }: BoutFieldsProps) {
  const id = useId();
  const set = (key: 'minutes' | 'seconds' | 'distance' | 'avgHr') => (e: React.ChangeEvent<HTMLInputElement>) =>
    onChange({ ...fields, [key]: e.target.value });
  const input = (key: 'minutes' | 'seconds' | 'distance' | 'avgHr', label: string, decimal = false) => (
    <div className="field">
      <label htmlFor={`${id}-${key}`}>{label}</label>
      <input
        id={`${id}-${key}`}
        type="text"
        inputMode={decimal ? 'decimal' : 'numeric'}
        autoComplete="off"
        className="num"
        value={fields[key]}
        onChange={set(key)}
      />
    </div>
  );

  return (
    <div className="bout-fields">
      <div className="bout-fields__pair">
        {input('minutes', 'Minutes')}
        {input('seconds', 'Seconds')}
      </div>
      <ZonePicker value={fields.zone} onPick={(zone) => onChange({ ...fields, zone })} />
      <div className="bout-fields__pair">
        {input('distance', `Distance (${DISTANCE_UNIT})`, true)}
        {input('avgHr', 'Avg HR (bpm)')}
      </div>
    </div>
  );
}
