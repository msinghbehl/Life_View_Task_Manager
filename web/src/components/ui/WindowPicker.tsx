import './window-picker.css';

export type GrowthWindow = '30d' | '6mo' | '1yr' | 'all';

const LABEL: Record<GrowthWindow, string> = { '30d': '30d', '6mo': '6mo', '1yr': '1yr', all: 'All' };
const WINDOWS: GrowthWindow[] = ['30d', '6mo', '1yr', 'all'];

/**
 * Pill range control with a sliding thumb (LVTM-0036). The
 * options come from prototypes/19-growth-view-in-full.html (?opt=segmentHero). Growth's
 * only range control; Today never gets one (LVTM-0020).
 *
 * ⚠️ `aria-checked` alone, never `aria-pressed` alongside it --
 * `aria-pressed` is prohibited on `role="radio"` (a toggle-button state
 * vs. a radio-group's own selection state), caught by axe-core's
 * `aria-prohibited-attr`/`aria-allowed-attr` rules.
 */
export function WindowPicker({
  value,
  onChange,
}: {
  value: GrowthWindow;
  onChange: (w: GrowthWindow) => void;
}) {
  return (
    <div
      className="window-scroll"
      role="radiogroup"
      aria-label="Growth window"
      style={{ '--i': WINDOWS.indexOf(value) } as React.CSSProperties}
    >
      <span className="window-scroll__thumb" aria-hidden="true" />
      {WINDOWS.map((w) => (
        <button
          key={w}
          type="button"
          role="radio"
          aria-checked={w === value}
          onClick={() => onChange(w)}
        >
          {LABEL[w]}
        </button>
      ))}
    </div>
  );
}
