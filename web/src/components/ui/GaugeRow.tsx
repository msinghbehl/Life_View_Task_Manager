import './gauge-row.css';
import { formatAmount } from '../../lib/units';
import { fractionToNumber, type Fraction } from '../../lib/types';

interface GaugeRowProps {
  name: string;
  remaining: number;
  unit: string;
  period: string;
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

/** A gauge is a row, never a tile (12 D8), drawn on two lines (LVTM-0036):
 * who and how much, then the bar at full width with the row's controls.
 *
 * ⚠️ One line made the bar `flex: 1` beside six fixed-width siblings, and
 * at 390px it lost: it rendered 0px wide, so the screen's most important
 * glyph vanished. The name wraps rather than truncating (LVTM-0021). */
export function GaugeRow({
  name,
  remaining,
  unit,
  period,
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
      <div className="gauge-row__head">
        <span className="gauge-row__who">
          <span className="gauge-row__flag" aria-hidden="true">
            {breached ? '⚠' : ''}
          </span>
          <span className="gauge-row__name" title={name}>
            {name}
          </span>
          {/* ⚠️ A word, not a colour or an icon alone. The six heatmap
              states are encoded by shape because colour alone does not
              survive a re-skin or a colour-blind reader (LVTM-0022/
              LVTM-0028), and the same reasoning applies to a row:
              "paused" has to be legible as text. */}
          {paused && (
            <span className="gauge-row__paused" title="Not due today — paused">
              paused
            </span>
          )}
        </span>
        <span className="gauge-row__figs">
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
            {/* ⚠️ A Cap and a Floor rendered identically — same amber bar
                filling left to right, same number beside it — so nothing
                on the row said whether you were spending toward a limit
                or building toward a target. The bound is the same shape
                in both; only its *meaning* differs, so the row has to
                say which. */}
            <span className="gauge-row__dir">{direction === 'cap' ? 'max' : 'min'}</span>
          </span>
        </span>
      </div>
      <div className="gauge-row__line">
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
      </div>
      {expanded && entries && <div className="gauge-row__drawer">{entries}</div>}
    </li>
  );
}
