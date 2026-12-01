import './checkpoints.css';
import { useQuery } from '@tanstack/react-query';
import { checkpointsApi, type Checkpoint, type CheckpointLift, type StrengthCheckpoint, type WeightCheckpoint } from '../../lib/checkpointsApi';
import { formatMonthDay } from '../../lib/dates';
import { daysBetween, gainText } from '../../lib/liftText';
import { formatAmount, formatAmountNoSuffix } from '../../lib/units';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const SOONEST = 3;

const lb = (amount: number) => formatAmount(amount, 'POUNDS');

/** The month's two Checkpoints share a due date; past and future months are
 * read as one line each, the current month as the block's lead. */
function byMonth(checkpoints: Checkpoint[]) {
  const months = new Map<string, { weight?: WeightCheckpoint; strength?: StrengthCheckpoint }>();
  for (const c of checkpoints) {
    const month = months.get(c.due_on) ?? {};
    months.set(c.due_on, c.kind === 'weight' ? { ...month, weight: c } : { ...month, strength: c });
  }
  return [...months.entries()].map(([due_on, m]) => ({ due_on, ...m }));
}

function pace(w: WeightCheckpoint): string {
  if (w.behind_by === 0) return 'on the line';
  const by = formatAmountNoSuffix(Math.abs(w.behind_by), 'POUNDS');
  return w.behind_by > 0 ? `${by} lb behind the line` : `${by} lb ahead of the line`;
}

function bound(w: WeightCheckpoint, descending: boolean): string {
  return `${descending ? '≤' : '≥'} ${lb(w.target_value)}`;
}

function Verdict({ verdict }: { verdict: Checkpoint['verdict'] }) {
  if (verdict === 'in_progress') return null;
  return (
    <span className="cp-verdict" data-verdict={verdict}>
      {verdict === 'met' ? '✓ Met' : 'Missed'}
    </span>
  );
}

function Lift({ lift, today }: { lift: CheckpointLift; today: string }) {
  const left = lift.window_due_on ? daysBetween(today, lift.window_due_on) : null;
  return (
    <li className="cp-lift">
      <span className="cp-lift__name">{lift.name}</span>
      {lift.window_missed ? (
        <span className="cp-lift__due num" data-missed="true">missed</span>
      ) : (
        left !== null && <span className="cp-lift__due num">{left === 0 ? 'due today' : `${left} d`}</span>
      )}
      {lift.next_gain.length > 0 && (
        <span className="cp-lift__next num">{lift.next_gain.slice(0, 2).map((g) => gainText(lift.kind, g)).join(' or ')}</span>
      )}
    </li>
  );
}

function CurrentMonth({ due_on, weight, strength, today }: {
  due_on: string; weight?: WeightCheckpoint; strength?: StrengthCheckpoint; today: string;
}) {
  const left = daysBetween(today, due_on);
  const judged = strength?.exercises.filter((e) => e.window_due_on !== null) ?? [];
  const onTime = judged.filter((e) => !e.window_missed).length;
  const soonest = [...judged].sort((a, b) => (a.window_due_on ?? '').localeCompare(b.window_due_on ?? '')).slice(0, SOONEST);
  return (
    <article className="cp-now" aria-labelledby={`cp-now-${due_on}`}>
      <header className="cp-now__head">
        <h3 id={`cp-now-${due_on}`}>
          {MONTHS[Number(due_on.slice(5, 7)) - 1]}
          <small>Checkpoint · {formatMonthDay(due_on)}</small>
        </h3>
        <p className="cp-now__left">
          <span className="num">{left}</span>
          <small>{left === 1 ? 'day left' : 'days left'}</small>
        </p>
      </header>
      {weight && (
        <div className="cp-row" data-testid="cp-weight">
          <span className="cp-row__label">Weight <Verdict verdict={weight.verdict} /></span>
          <span className="cp-row__figure num">
            {lb(weight.current_value)} → {formatAmountNoSuffix(weight.target_value, 'POUNDS')}
          </span>
          <span className="cp-row__sub">
            {weight.current_source === 'completed_week' && weight.current_week_start && (
              <span data-testid="cp-current-week">week of {formatMonthDay(weight.current_week_start)} avg · </span>
            )}
            {pace(weight)}
          </span>
        </div>
      )}
      {strength && (
        <div className="cp-row" data-testid="cp-strength">
          <span className="cp-row__label">Strength <Verdict verdict={strength.verdict} /></span>
          <span className="cp-row__figure num">{judged.length ? `${onTime}/${judged.length}` : '—'}</span>
          <span className="cp-row__sub">
            {judged.length ? 'lifts on time · a Gain every 2 weeks' : 'No lifts logged yet'}
          </span>
          {soonest.length > 0 && (
            <ul className="cp-lifts" aria-label="Gains due soonest">
              {soonest.map((lift) => <Lift key={lift.exercise_id} lift={lift} today={today} />)}
            </ul>
          )}
        </div>
      )}
    </article>
  );
}

function PastMonth({ due_on, weight, strength, descending }: {
  due_on: string; weight?: WeightCheckpoint; strength?: StrengthCheckpoint; descending: boolean;
}) {
  const misses = strength?.exercises.flatMap((e) => e.missed_on.map((on) => ({ on, name: e.name }))) ?? [];
  const first = [...misses].sort((a, b) => a.on.localeCompare(b.on))[0];
  return (
    <li className="cp-month" data-past="true">
      <span className="cp-month__date num">{formatMonthDay(due_on)}</span>
      <span className="cp-month__body">
        {weight && (
          <span>
            Weight <Verdict verdict={weight.verdict} />{' '}
            <span className="num">
              {weight.closing_value === null ? 'no weigh-in' : lb(weight.closing_value)} · {bound(weight, descending)}
            </span>
            {weight.closing_week_start && (
              <span className="cp-month__week" data-testid="cp-closing-week">
                {' '}· week of {formatMonthDay(weight.closing_week_start)}
              </span>
            )}
          </span>
        )}
        {strength && (
          <span>
            Strength <Verdict verdict={strength.verdict} />{' '}
            {first ? <>{first.name} <span className="num">{formatMonthDay(first.on)}</span></> : 'every lift on time'}
          </span>
        )}
      </span>
    </li>
  );
}

function FutureMonth({ due_on, weight, strength, descending }: {
  due_on: string; weight?: WeightCheckpoint; strength?: StrengthCheckpoint; descending: boolean;
}) {
  return (
    <li className="cp-month">
      <span className="cp-month__date num">{formatMonthDay(due_on)}</span>
      <span className="cp-month__body cp-month__body--row">
        {weight && <span className="num">{bound(weight, descending)}</span>}
        {strength && <span className="cp-month__more">+ strength</span>}
      </span>
    </li>
  );
}

/** A Dated Goal's Checkpoints, inside its block (LVTM-0019, LVTM-0038): the
 * current month first and larger, then past months' verdicts, then the months
 * to come. Every figure is the server's fold; nothing is judged here. */
export function GoalCheckpoints({ goalId, startValue, targetValue }: { goalId: number; startValue: number; targetValue: number }) {
  const { data } = useQuery({ queryKey: ['goals', goalId, 'checkpoints'], queryFn: () => checkpointsApi.list(goalId) });
  if (!data || data.checkpoints.length === 0) return null;
  const descending = targetValue < startValue;
  const months = byMonth(data.checkpoints);
  const current = months.find((m) => m.due_on === data.current_due_on);
  const past = months.filter((m) => m.due_on < data.today);
  const future = months.filter((m) => m.due_on >= data.today && m !== current);
  return (
    <section className="cp" aria-label="Checkpoints">
      {current && <CurrentMonth {...current} today={data.today} />}
      {past.length > 0 && (
        <ol className="cp-months" aria-label="Past months">
          {past.map((m) => <PastMonth key={m.due_on} {...m} descending={descending} />)}
        </ol>
      )}
      {future.length > 0 && (
        <ol className="cp-months" aria-label="Months to come">
          {future.map((m) => <FutureMonth key={m.due_on} {...m} descending={descending} />)}
        </ol>
      )}
    </section>
  );
}
