import { Mark } from './Mark';
import type { PeriodOutcome } from '../../lib/types';

const OUTCOME_TO_MARK: Record<PeriodOutcome, Parameters<typeof Mark>[0]['state']> = {
  met: 'met',
  failed: 'miss',
  shielded: 'shield',
  paused: 'pause',
  none: 'none',
};

/** Renders a Habit/Allowance's last-up-to-30 folded period outcomes as a
 * row of Marks (CONTEXT.md "Mark", 12 D8's row-not-card rhythm). */
export function StreakStrip({ outcomes }: { outcomes: PeriodOutcome[] }) {
  return (
    <span className="strip">
      {outcomes.map((o, i) => (
        <Mark key={i} state={OUTCOME_TO_MARK[o]} size="strip" />
      ))}
    </span>
  );
}
