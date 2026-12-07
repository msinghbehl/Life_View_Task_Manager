import type { CSSProperties } from 'react';
import '../ui/window-picker.css';
import { MONTH_VIEWS, type MonthView } from './monthBars';

/** The same sliding-thumb pill as `WindowPicker`, three options wide.
 * `aria-checked` alone: `aria-pressed` is prohibited on `role="radio"`. */
export function MonthViewSwitch({
  value,
  onChange,
}: {
  value: MonthView;
  onChange: (v: MonthView) => void;
}) {
  const index = MONTH_VIEWS.findIndex((v) => v.id === value);
  return (
    <div
      className="window-scroll mbm-switch"
      role="radiogroup"
      aria-label="Chart view"
      style={{ '--n': MONTH_VIEWS.length, '--i': index } as CSSProperties}
    >
      <span className="window-scroll__thumb" aria-hidden="true" />
      {MONTH_VIEWS.map((v) => (
        <button
          key={v.id}
          type="button"
          role="radio"
          aria-checked={v.id === value}
          onClick={() => onChange(v.id)}
        >
          {v.label}
        </button>
      ))}
    </div>
  );
}
