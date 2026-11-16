import './countdown.css';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { LogEntrySheet } from '../forms/LogEntrySheet';
import { AllowanceGaugeRow } from './AllowanceGaugeRow';
import { GainsDue, WeekLine, WeightLine, YesterdayVerdict } from './CountdownLines';
import { TodayHabitRow } from './TodayHabitRow';
import { useRemainingGauge, useStreakPanel } from '../../hooks/useWidgets';
import { formatMonthDay, todayIso } from '../../lib/dates';
import type { Countdown, CountdownLevel } from '../../lib/countdownApi';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const LEVEL_WORD: Record<CountdownLevel, string> = { on_pace: 'on pace', at_risk: 'at risk', missed: 'missed' };

function daysLabel(n: number): string {
  if (n === 0) return 'due today';
  return n === 1 ? 'day left' : 'days left';
}

/**
 * The Countdown on Today (ticket 147c D6; LVTM-0037): the switched-on Goal's
 * block, first in the stack, above the Alert zone. It is not admitted by
 * LVTM-0021's rule and does not claim to be: it is the Goal block on this
 * surface, so it absorbs the Habits and Allowances it shows (LVTM-0019 per
 * surface) and they tick and log here exactly as they do below.
 *
 * ⚠️ Live only (`window=today`, D8): no range, no history. Past months live
 * on the Area page.
 */
export function CountdownBlock({ countdown: c }: { countdown: Countdown }) {
  const { data: habits } = useStreakPanel({ all_areas: true }, 'habit', 'today');
  const { data: gauges } = useRemainingGauge({ all_areas: true });
  const { data: allowanceStreaks } = useStreakPanel({ all_areas: true }, 'allowance', 'today');
  const [openEntries, setOpenEntries] = useState<number | null>(null);
  const [logTarget, setLogTarget] = useState<{ id: number; name: string; unit: string } | null>(null);
  const month = c.checkpoint ? MONTHS[Number(c.checkpoint.due_on.slice(5, 7)) - 1] : null;
  const due = c.checkpoint?.due_on ?? c.goal.target_date;
  const day = todayIso();

  return (
    <section className="panel countdown" data-testid="countdown" data-level={c.level} aria-labelledby="countdown-goal">
      <div className="countdown__top">
        <h2 className="countdown__goal" id="countdown-goal">
          <Link to={`/areas/${c.goal.area_id}`}>{c.goal.name}</Link>
          <small>
            {month ? `${month} checkpoint · ` : 'Due '}
            <span className="num">{formatMonthDay(due)}</span>
          </small>
        </h2>
        <p className="countdown__level" data-testid="countdown-level">{LEVEL_WORD[c.level]}</p>
      </div>
      <p className="countdown__days">
        <span className="countdown__n num" data-testid="countdown-days">{c.days_left}</span>
        <span className="countdown__days-label">{daysLabel(c.days_left)}</span>
      </p>

      {c.weight && <WeightLine weight={c.weight} />}

      {c.habits.map((week) => {
        const item = habits?.items.find((h) => h.entity_id === week.habit_id);
        return (
          <div className="countdown__part" key={week.habit_id}>
            {item && (
              <ul className="rows">
                <TodayHabitRow habit={item} day={day} past={false} resetStatedOnce />
              </ul>
            )}
            <WeekLine week={week} />
          </div>
        );
      })}

      {c.gains_due && <GainsDue gains={c.gains_due} today={c.today} />}

      {c.eating.map((eating) => {
        const g = gauges?.items.find((x) => x.allowance_id === eating.allowance_id);
        return (
          <div className="countdown__part" key={eating.allowance_id} data-testid={`countdown-eating-${eating.allowance_id}`}>
            {g && (
              <ul className="rows">
                <AllowanceGaugeRow
                  gauge={g}
                  streak={allowanceStreaks?.items.find((a) => a.entity_id === g.allowance_id)}
                  day={day}
                  past={false}
                  expanded={openEntries === g.allowance_id}
                  onToggleEntries={() => setOpenEntries((cur) => (cur === g.allowance_id ? null : g.allowance_id))}
                  onLog={() => setLogTarget({ id: g.allowance_id, name: g.name, unit: g.unit })}
                />
              </ul>
            )}
            <YesterdayVerdict eating={eating} />
          </div>
        );
      })}

      {logTarget && (
        <LogEntrySheet
          allowanceId={logTarget.id}
          allowanceName={logTarget.name}
          allowanceUnit={logTarget.unit}
          onClose={() => setLogTarget(null)}
        />
      )}
    </section>
  );
}
