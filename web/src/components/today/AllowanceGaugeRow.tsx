import { GaugeRow } from '../ui/GaugeRow';
import { StreakChip } from '../streak/StreakChip';
import { streakView } from '../streak/streakModel';
import { EntriesForAllowance } from './EntriesForAllowance';
import { FrozenCount, RestingChip, RowMoreButton, RowSheets } from './RowSheets';
import type { FreezePeriod } from './FreezeAction';
import { useRowSheet } from './useRowSheet';
import { freezeStateOf } from './freezeRules';
import { bufferBandStart, loggedAmount, loggedFillFraction } from '../../lib/types';
import type { RemainingGaugeItem, StreakPanelItem } from '../../lib/types';

interface AllowanceGaugeRowProps {
  gauge: RemainingGaugeItem;
  /** The Allowance's streak, when it has one. Absent for a young Allowance. */
  streak: StreakPanelItem | undefined;
  day: string;
  past: boolean;
  expanded: boolean;
  onToggleEntries: () => void;
  onLog: () => void;
}

/** One Allowance gauge on Today with its streak chip and `⋯` menu. */
export function AllowanceGaugeRow({ gauge: g, streak, day, past, expanded, onToggleEntries, onLog }: AllowanceGaugeRowProps) {
  const [sheet, setSheet] = useRowSheet();
  // Neutral, never amber: an Allowance is not "ticked", and amber marks
  // your own activity (LVTM-0036).
  const view = streak && streak.current_streak !== undefined ? streakView(streak, g.period as 'day' | 'week' | 'month', false) : null;
  return (
    <GaugeRow
      /* ⚠️ Expanding shows what was LOGGED, with the control that takes a
         row back. The row had `+` and nothing else (ticket 90). */
      expanded={expanded}
      onToggleEntries={onToggleEntries}
      entries={expanded ? <EntriesForAllowance allowanceId={g.allowance_id} day={day} /> : null}
      name={g.name}
      remaining={g.remaining}
      unit={g.unit}
      period={g.period}
      breached={g.breached}
      paused={g.paused}
      pace={g.pace}
      fillFraction={loggedFillFraction(g)}
      logged={loggedAmount(g)}
      buffer={g.buffer}
      bufferBandStart={bufferBandStart(g)}
      direction={g.direction}
      onLog={onLog}
      resting={g.paused ? <RestingChip why="Not due today" /> : null}
      streak={view && <StreakChip name={g.name} view={view} onOpen={() => setSheet('streak')} />}
      menu={
        past ? null : (
          <>
            <FrozenCount days={g.frozen_days_this_month} />
            <RowMoreButton name={g.name} onOpen={() => setSheet('menu')} />
          </>
        )
      }
      sheets={
        <RowSheets
          sheet={sheet} onSheet={setSheet} kind="allowance" entityId={g.allowance_id} name={g.name}
          day={day} freeze={freezeStateOf(g)} view={view} past={past}
          period={g.period as FreezePeriod}
        />
      }
    />
  );
}
