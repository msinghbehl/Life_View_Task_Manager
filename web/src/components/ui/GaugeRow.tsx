import './gauge-row.css';
import { formatAmount } from '../../lib/units';
import { fractionToNumber, type Fraction } from '../../lib/types';

interface GaugeRowProps {
  name: string;
  remaining: number;
  unit: string;
  period: string;
  /** The day this Allowance's period next begins (ticket 117), rendered
   * as `· resets Sun`.
   *
   * ⚠️ An Allowance week is a FIXED Sunday-start calendar week while an
   * n-per-week Habit anchors to its own start day (LVTM-0008). On a
   * Sunday the two are maximally out of phase — the Habit week closing,
   * the Allowance week opening — and with neither row saying so, a
   * deliberate difference read as a bug. Both now say it. */
  resetsOn?: string;
  breached: boolean;
  /** Not owed today — this Allowance's own pause, or a whole-day freeze.
   *
   * ⚠️ Independent of whether it was *met*. A paused period satisfied
   * anyway still folds to MET ("met wins over paused"), so a row can be
   * both full and paused: the bar says what you did, this says whether it
   * counted (ticket 87). */
  paused?: boolean;
  pace: Fraction | null;
  /** How much of the bound has been **logged** — `1 − remaining/bound`,
   * already clamped to [0, 1] by `loggedFillFraction`. The caller
   * computes it (see `types.ts`) since `bound` lives on the API response,
   * not here; this prop is display-only and never a second source of
   * truth for `remaining` itself. */
  fillFraction: number;
  /** How much has been logged this period — consumed against a Cap,
   * contributed toward a Floor. Shown beside `remaining` because the two
   * answer different questions: "how much have I done" and "how much is
   * left", and a gauge that only ever answers the second never shows you
   * the day you are actually having. */
  logged: number;
  /** The daily buffer for what never gets logged (ticket 69), in the
   * row's own unit — 0 (the default) draws nothing. Shown as its own
   * figure beside `logged`, never folded into it: "what I logged" and
   * "what I'm assuming I missed" answer different questions. */
  buffer?: number;
  /** Where the buffer band starts, as a fraction of the bound (`types.ts`'s
   * `bufferBandStart`) — `1` (the default) draws no band at all. */
  bufferBandStart?: number;
  /** Decides what a *full* bar means, which is the only place a Cap and
   * a Floor differ here: filling a Cap is a warning, filling a Floor is
   * progress. Branched in CSS, never in this component's logic. */
  direction: 'cap' | 'floor' | string;
  onLog?: () => void;
  /** Whether the logged-entries drawer is open for this row. */
  expanded?: boolean;
  onToggleEntries?: () => void;
  /** The drawer's contents, rendered only while open so a closed row
   * costs no request. */
  entries?: React.ReactNode;
  /** The freeze control (ticket 98), passed in rather than built here so
   * `GaugeRow` stays presentational and does not learn to mutate. */
  freeze?: React.ReactNode;
}

/** 12 D8 / LVTM-0028: a gauge is a dense row, never a card. Name column
 * fixed at 104px so `Discretionary` never truncates to `Discretion…`. */
/** The reset label, in the unit the period actually resets on
 * (ticket 117).
 *
 * ⚠️ The shape of the answer differs per period, and a single format is
 * wrong for two of the three:
 *
 *   day    nothing   — it resets every midnight like everything else;
 *                      naming a weekday would imply it were weekly
 *   week   `Sun`     — the weekday IS the fact (Sunday-start, LVTM-0008)
 *   month  `Nov 1`   — the date is the fact; `resets Sun` for 2026-11-01
 *                      is true and useless
 *
 * A first draft rendered a weekday for all three and shipped
 * `Fruit servings · day · resets Mon`, which says the opposite of the
 * truth.
 *
 * ⚠️ Parsed as LOCAL midnight, never `new Date(iso)`, which is UTC and
 * would name the wrong day west of Greenwich — the defect ticket 56
 * fixed in `todayIso` and this codebase has now re-learned twice. */
function resetsLabel(period: string, iso?: string): string {
  if (!iso || period === 'day') return '';
  const d = new Date(`${iso}T00:00:00`);
  if (period === 'month') {
    return ` · resets ${d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}`;
  }
  return ` · resets ${d.toLocaleDateString(undefined, { weekday: 'short' })}`;
}

export function GaugeRow({
  name,
  remaining,
  unit,
  period,
  resetsOn,
  breached,
  paused = false,
  pace,
  fillFraction,
  logged,
  buffer = 0,
  bufferBandStart = 1,
  direction,
  onLog,
  expanded = false,
  onToggleEntries,
  freeze,
  entries,
}: GaugeRowProps) {
  const paceNum = fractionToNumber(pace);
  // ⚠️ `core.allowance_log.remaining` is `bound - consumed`, deliberately
  // unclamped, so an overshoot arrives here as a negative. Rendering it
  // raw printed "-3", which reads as a subtraction rather than as three
  // over. Show the magnitude with a "+" and let the state carry the
  // meaning: over a Cap is `--bad`, over a Floor is `--good`.
  const over = remaining < 0;
  const shown = over ? `+${formatAmount(-remaining, unit)}` : formatAmount(remaining, unit);
  // ⚠️ Both directions can be *achieved*, and they achieve it at
  // opposite ends of the same bar (user decision, ticket 55, overriding
  // 52 D2's "a Cap cannot be completed").
  //
  // A Floor is achieved only once it reaches its minimum. A Cap is
  // achieved for as long as it stays at or under its ceiling — being
  // under budget is not "not yet failed", it is the thing succeeding,
  // and it is true at every moment of the day rather than only at the
  // close. The bar still fills toward the ceiling as you consume, so the
  // green shows you succeeding while the fill shows you spending.
  const achieved = direction === 'cap' ? remaining >= 0 : fillFraction >= 1;
  return (
    <li
      className="gauge-row"
      data-direction={direction}
      data-paused={paused ? 'yes' : undefined}
      data-state={over && direction === 'cap' ? 'breach' : achieved ? 'met' : 'ok'}
    >
      <span className="gauge-row__flag" aria-hidden="true">
        {breached ? '⚠' : ''}
      </span>
      <span className="gauge-row__name" title={name}>
        {name}
      </span>
      {/* ⚠️ A word, not a colour or an icon alone. The six heatmap states
          are encoded by shape because colour alone does not survive a
          re-skin or a colour-blind reader (LVTM-0022/LVTM-0028), and the
          same reasoning applies to a row: "paused" has to be legible as
          text. */}
      {paused && (
        <span className="gauge-row__paused" title="Not due today — paused">
          paused
        </span>
      )}
      <span className="gauge-row__bar">
        {/* ⚠️ Ticket 69 -- drawn BEFORE the fill in DOM order, so the
            fill paints over it once logging reaches that far. This is
            the buffer *as a buffer*: the bound itself never moves (it
            still reads 2500 via VersionManager below), this is a
            reserved margin drawn on top of the same bar, before it. */}
        {buffer > 0 && (
          <span
            className="gauge-row__buffer-band"
            style={{ left: `${Math.min(1, Math.max(0, bufferBandStart)) * 100}%` }}
            title={`${formatAmount(buffer, unit)} ${unit} assumed unlogged`}
          />
        )}
        <i style={{ width: `${Math.min(1, Math.max(0, fillFraction)) * 100}%` }} />
        {paceNum != null && (
          <b style={{ left: `${Math.min(1, Math.max(0, paceNum)) * 100}%` }} />
        )}
      </span>
      <span className="gauge-row__nums">
        <span className="gauge-row__num num">{shown}</span>
        <span className="gauge-row__done num">{formatAmount(logged, unit)} in</span>
        {buffer > 0 && (
          <span className="gauge-row__buffer-label num">
            +{formatAmount(buffer, unit)} buffer
          </span>
        )}
      </span>
      <span className="gauge-row__per">
        {period}
        {resetsLabel(period, resetsOn) && (
          <span className="gauge-row__resets">{resetsLabel(period, resetsOn)}</span>
        )}
        {/* ⚠️ A Cap and a Floor rendered identically — same amber bar
            filling left to right, same number beside it — so nothing on
            the row said whether you were spending toward a limit or
            building toward a target. The user reasonably concluded their
            calorie Cap had been configured as a Floor. The bound is the
            same shape in both; only its *meaning* differs, so the row has
            to say which. */}
        <span className="gauge-row__dir">{direction === 'cap' ? 'max' : 'min'}</span>
      </span>
      {onToggleEntries && (
        /* ⚠️ Separate from `+`, not a long-press or a swipe on it. Adding
           and removing are opposite acts and must not share one gesture —
           and a hidden gesture is undiscoverable, which is how the row
           came to look add-only in the first place. */
        <button
          type="button"
          className="gauge-row__entries"
          aria-label={`${expanded ? 'Hide' : 'Show'} what was logged against ${name}`}
          aria-expanded={expanded}
          onClick={onToggleEntries}
        >
          {expanded ? '▾' : '▸'}
        </button>
      )}
      {freeze}
      {onLog && (
        <button
          type="button"
          className="gauge-row__add"
          aria-label={`Log an entry against ${name}`}
          onClick={onLog}
        >
          +
        </button>
      )}
      {expanded && entries && <div className="gauge-row__drawer">{entries}</div>}
    </li>
  );
}
