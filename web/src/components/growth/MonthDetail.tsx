import type { MonthBreakdown } from '../../lib/monthlyApi';
import { earnedOf, lostOf } from './monthBars';
import { coverage, longMonth, signed } from './monthFigures';

/** The selected month: its three figures, then the Areas that produced
 * them. The cells sum to the month; there is no row summing months. */
export function MonthDetail({ month, today }: { month: MonthBreakdown; today: string }) {
  const note = coverage(month, today);
  const net = month.growth_xp;
  return (
    <div className="mbm-detail" data-testid="month-detail" aria-live="polite">
      <h3 className="mbm-detail__head">
        {longMonth(month.month)}
        {note && <small>{note}</small>}
      </h3>
      <dl className="mbm-figs">
        <div className={`mbm-figs__net${net < 0 ? ' mbm-figs__net--neg' : ''}`}>
          <dt>Net</dt>
          <dd className="num">{signed(net)}</dd>
        </div>
        <div className="mbm-figs__lost">
          <dt>Lost</dt>
          <dd className="num">{signed(month.lost_xp)}</dd>
        </div>
        <div>
          <dt>Forgone</dt>
          <dd className="num">{month.forgone_xp}</dd>
        </div>
      </dl>
      {month.areas.length === 0 ? (
        <p className="mbm__quiet">Nothing earned, lost or forgone this month.</p>
      ) : (
        <ul className="mbm-areas">
          <li className="mbm-areas__head" aria-hidden="true">
            <span>Area</span>
            <span className="num">net</span>
            <span className="num">lost</span>
            <span className="num">forgone</span>
          </li>
          {month.areas.map((a) => (
            <li key={a.area_id} className="mbm-areas__row">
              <span>{a.label}</span>
              <span className="num mbm-areas__net">
                <span className="visually-hidden">net </span>{signed(a.growth_xp)}
              </span>
              <span className={`num${a.lost_xp === 0 ? ' mbm-areas__zero' : ''}`}>
                <span className="visually-hidden">lost </span>{signed(a.lost_xp)}
              </span>
              <span className={`num${a.forgone_xp === 0 ? ' mbm-areas__zero' : ''}`}>
                <span className="visually-hidden">forgone </span>{a.forgone_xp}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Every month as plain rows, for readers who cannot see the bars. */
export function MonthTable({ months }: { months: readonly MonthBreakdown[] }) {
  return (
    <table className="visually-hidden" data-testid="month-table">
      <caption>XP by month</caption>
      <thead>
        <tr><th>Month</th><th>Net</th><th>Earned</th><th>Lost</th><th>Forgone</th></tr>
      </thead>
      <tbody>
        {months.map((m) => (
          <tr key={m.month}>
            <td>{longMonth(m.month)}</td>
            <td>{signed(m.growth_xp)}</td>
            <td>{earnedOf(m)}</td>
            <td>{lostOf(m)}</td>
            <td>{m.forgone_xp}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
