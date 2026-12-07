import './streak-strip.css';
import type { PeriodOutcome } from '../../lib/types';

/** A Habit/Allowance's last-up-to-30 folded period outcomes as
 * micro-columns.
 *
 * ⚠️ Not the heatmap's `Mark`. A row of seven-pixel rings read as "0000"
 * whenever periods were missed. Here a met period is a full-height column
 * and a missed one a short stub, so a run reads as a chart; paused is a
 * flat track-coloured stub. Shielded keeps the met height with a ring cap
 * so a saved period is not mistaken for an earned one. The last column is
 * outlined: it is the open period. The six heatmap shapes (LVTM-0022)
 * stay in `mark.css`. */
export function StreakStrip({ outcomes }: { outcomes: PeriodOutcome[] }) {
  return (
    <span className="streak-strip" role="img" aria-label={summary(outcomes)}>
      {outcomes.map((o, i) => (
        <i
          key={i}
          data-o={o}
          className={i === outcomes.length - 1 ? 'streak-strip__today' : undefined}
        />
      ))}
    </span>
  );
}

function summary(outcomes: PeriodOutcome[]): string {
  const met = outcomes.filter((o) => o === 'met' || o === 'shielded').length;
  return `${met} of the last ${outcomes.length} periods met`;
}
