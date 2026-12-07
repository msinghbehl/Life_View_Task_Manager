import { formatAmount } from '../../lib/units';
import type { AreaHighlight, AreaSummary } from '../../lib/areaSummaryTypes';

const PERIOD_WORD: Record<string, string> = { day: 'today', week: 'this week', month: 'this month' };

function Highlight({ h }: { h: AreaHighlight }) {
  if (h.kind === 'goal_progress') {
    return (
      <>
        <b>{h.name}</b> <span className="num">{h.percent}%</span>
      </>
    );
  }
  if (h.kind === 'allowance_remaining') {
    const over = h.remaining < 0;
    const figure = formatAmount(Math.abs(h.remaining), h.unit);
    const when = PERIOD_WORD[h.period] ?? `per ${h.period}`;
    if (h.direction === 'floor') {
      return (
        <>
          <b>{h.name}</b>{' '}
          {h.remaining > 0 ? (
            <>
              <span className="num">{figure}</span> to go {when}
            </>
          ) : (
            <>met {when}</>
          )}
        </>
      );
    }
    return (
      <>
        <b>{h.name}</b> <span className="num">{figure}</span> {over ? 'over' : 'left'} {when}
      </>
    );
  }
  return (
    <>
      <b>{h.name}</b> · due in <span className="num">{h.days_left}</span> {h.days_left === 1 ? 'day' : 'days'}
    </>
  );
}

const plural = (n: number, one: string, many = `${one}s`) => (
  <>
    <span className="num">{n}</span> {n === 1 ? one : many}
  </>
);

/** The one-line summary under an Area's name. Every figure is `.num`
 * (LVTM-0028). An Area with nothing in it says so instead of showing
 * zeros. */
export function AreaRowSummary({ s }: { s: AreaSummary }) {
  const { goals, habits, allowances } = s.counts;
  if (goals + habits + allowances === 0) return <>Nothing tracked yet</>;
  const parts: React.ReactNode[] = [];
  if (goals > 0) parts.push(<b key="goals">{plural(goals, 'goal')}</b>);
  s.highlights.forEach((h, i) => parts.push(<Highlight key={i} h={h} />));
  if (parts.length === 0) {
    if (habits > 0) parts.push(<span key="h">{plural(habits, 'habit')}</span>);
    if (allowances > 0) parts.push(<span key="a">{plural(allowances, 'allowance')}</span>);
  }
  return (
    <>
      {parts.map((p, i) => (
        <span key={i}>
          {i > 0 && ' · '}
          {p}
        </span>
      ))}
    </>
  );
}
