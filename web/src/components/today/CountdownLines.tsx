import { daysBetween, gainText } from '../../lib/liftText';
import { addDays, formatMonthDay } from '../../lib/dates';
import { formatAmount, formatAmountNoSuffix } from '../../lib/units';
import type { Countdown, CountdownEating, CountdownLift, CountdownWeek } from '../../lib/countdownApi';

// The Countdown block's lines (ticket 147c D6). Every figure and verdict is
// the server's fold; these only say it. `--bad` is a real miss alone: a
// missed lift, a gym week that can no longer be met, yesterday's breach.

export function WeightLine({ weight }: { weight: NonNullable<Countdown['weight']> }) {
  const pace = weight.behind_by === 0 ? 'on pace' : (
    <>
      <span className="num">{formatAmount(Math.abs(weight.behind_by), weight.unit)}</span>
      {weight.behind_by > 0 ? ' behind pace' : ' ahead of pace'}
    </>
  );
  return (
    <div className="countdown__line" data-testid="countdown-weight">
      <span className="countdown__label">Weight</span>
      <span className="countdown__figure num">
        {formatAmount(weight.current_value, weight.unit)} → {formatAmountNoSuffix(weight.target_value, weight.unit)}
      </span>
      <span className="countdown__sub">
        {weight.current_source !== 'start' && (
          <span data-testid="countdown-weight-source">
            {weight.current_source === 'completed_week' ? 'week avg' : 'this week so far'}{' · '}
          </span>
        )}
        {pace} · line at <span className="num">{formatAmount(weight.expected_today, weight.unit)}</span>{' '}
        {weight.current_source === 'completed_week' && weight.current_week_start
          ? `on ${formatMonthDay(addDays(weight.current_week_start, 6))}`
          : 'today'}
      </span>
    </div>
  );
}

function slackText(w: CountdownWeek): string {
  if (w.paused) return 'paused';
  if (w.slack === null) return 'nothing due today';
  if (w.slack < 0) return 'can no longer be met';
  if (w.slack === 0) return 'no slack left';
  return `${w.slack} to spare`;
}

export function WeekLine({ week }: { week: CountdownWeek }) {
  const left = week.days_left;
  return (
    <p className="countdown__week" data-testid={`countdown-week-${week.habit_id}`}
      data-missed={!week.paused && week.slack !== null && week.slack < 0 ? 'yes' : undefined}>
      <span className="num">{week.done} of {week.required}</span>
      {week.cadence === 'week' ? ' this week' : ' today'}
      {left !== null && week.cadence === 'week' && (
        <> · <span className="num">{left}</span> {left === 1 ? 'day' : 'days'} left</>
      )}
      {' · '}{slackText(week)}
    </p>
  );
}

function LiftRow({ lift, today }: { lift: CountdownLift; today: string }) {
  const left = lift.due_on ? daysBetween(today, lift.due_on) : null;
  return (
    <li className="countdown__lift">
      <span className="countdown__lift-name">{lift.name}</span>
      <span className="countdown__lift-due num" data-missed={lift.missed ? 'yes' : undefined}>
        {lift.missed ? 'missed' : left === 0 ? 'due today' : `due ${formatMonthDay(lift.due_on!)}`}
      </span>
      {lift.next_gain.length > 0 && (
        <span className="countdown__lift-next num">
          {lift.next_gain.slice(0, 2).map((g) => gainText(lift.kind, g)).join(' or ')}
        </span>
      )}
    </li>
  );
}

export function GainsDue({ gains, today }: { gains: NonNullable<Countdown['gains_due']>; today: string }) {
  return (
    <div className="countdown__gains">
      <p className="countdown__label">
        Gains due by <span className="num">{formatMonthDay(gains.through)}</span>
      </p>
      {gains.lifts.length === 0 ? (
        <p className="countdown__sub">Every lift is on time this week.</p>
      ) : (
        <ul className="countdown__lifts" data-testid="countdown-lifts">
          {gains.lifts.map((lift) => <LiftRow key={lift.exercise_id} lift={lift} today={today} />)}
        </ul>
      )}
    </div>
  );
}

const YESTERDAY: Record<NonNullable<CountdownEating['yesterday']>, string> = {
  met: 'Yesterday met',
  breach: 'Yesterday over',
  short: 'Yesterday short',
  paused: 'Yesterday a rest day',
};

export function YesterdayVerdict({ eating }: { eating: CountdownEating }) {
  if (eating.yesterday === null) return null;
  return (
    <p className="countdown__yesterday" data-testid="countdown-yesterday" data-verdict={eating.yesterday}>
      {YESTERDAY[eating.yesterday]}
    </p>
  );
}
