import './month-by-month.css';
import { useState } from 'react';
import { useMonthlyBreakdown } from '../../hooks/useMonthlyBreakdown';
import { formatMonth, formatShort, formatSince, lastDayOfMonth } from '../../lib/dates';
import type { MonthBreakdown } from '../../lib/monthlyApi';
import { EmptyState } from '../ui/EmptyState';

interface MonthByMonthProps {
  since: string;
  until: string;
}

/** `+12` / `−3` / `0` — a typographic minus, so a signed column of
 * figures stays one width in Plex Mono. */
function signed(n: number): string {
  if (n > 0) return `+${n}`;
  if (n < 0) return `−${-n}`;
  return '0';
}

/** What part of the month a row covers, when it is not all of it:
 * the month still running reads "to date", the launch month reads
 * "since Sep 7". A partial month must never pass for a whole one. */
function coverage(m: MonthBreakdown, today: string): string {
  const notes: string[] = [];
  if (m.since !== `${m.month}-01`) notes.push(formatSince(m.since));
  if (m.until !== lastDayOfMonth(m.month)) {
    notes.push(m.until === today ? 'to date' : `to ${formatShort(m.until)}`);
  }
  return notes.join(' · ');
}

interface FiguresProps {
  growth: number;
  lost: number;
  forgone: number;
}

/** The three figures, each with a hidden word so a screen reader hears
 * "net +12" rather than a bare column of numbers. */
function Figures({ growth, lost, forgone }: FiguresProps) {
  return (
    <>
      <span className="mbm__num mbm__num--growth num">
        <span className="visually-hidden">net </span>
        {signed(growth)}
      </span>
      <span className={`mbm__num num${lost === 0 ? ' mbm__num--zero' : ''}`}>
        <span className="visually-hidden">lost </span>
        {signed(lost)}
      </span>
      <span className={`mbm__num num${forgone === 0 ? ' mbm__num--zero' : ''}`}>
        <span className="visually-hidden">forgone </span>
        {forgone}
      </span>
    </>
  );
}

/**
 * `Growth`'s month-by-month review (ticket 124): each month's net Growth,
 * Lost and Forgone, tapping open to the Areas that produced them.
 *
 * ⚠️ Independent of the window picker, like the heatmap calendar: it
 * answers "what did each month look like", not "how much since when".
 * ⚠️ There is no row totalling the months — that would be a lifetime
 * total by another name (LVTM-0012). Each month states its own coverage.
 * ⚠️ The newest month opens by default; `toggled` records departures
 * from that default, so no effect is needed once the data arrives.
 */
export function MonthByMonth({ since, until }: MonthByMonthProps) {
  const { data, isError } = useMonthlyBreakdown(since, until);
  const [toggled, setToggled] = useState<ReadonlySet<string>>(new Set());

  if (isError) {
    return (
      <section className="section panel" aria-labelledby="mbm-heading">
        <h2 className="eyebrow" id="mbm-heading"><span>Month by month</span></h2>
        <EmptyState
          kind="empty-and-broken"
          title="Couldn't load the months"
          body="The monthly breakdown didn't arrive. The figures above are unaffected."
        />
      </section>
    );
  }
  if (!data) return null;

  const months = [...data.months].reverse();
  const newest = months[0]?.month;
  const flip = (month: string) =>
    setToggled((prev) => {
      const next = new Set(prev);
      if (next.has(month)) next.delete(month);
      else next.add(month);
      return next;
    });

  return (
    <section className="section panel" aria-labelledby="mbm-heading">
      <h2 className="eyebrow" id="mbm-heading"><span>Month by month</span></h2>
      <div className="mbm__legend" aria-hidden="true">
        <span />
        <span>net</span>
        <span>lost</span>
        <span>forgone</span>
        <span />
      </div>
      <ul className="mbm" data-testid="month-by-month">
        {months.map((m) => {
          const open = (m.month === newest) !== toggled.has(m.month);
          const note = coverage(m, until);
          const panelId = `mbm-areas-${m.month}`;
          return (
            <li key={m.month} className="mbm__month">
              <button
                type="button"
                className="mbm__row"
                aria-expanded={open}
                aria-controls={panelId}
                onClick={() => flip(m.month)}
              >
                <span className="mbm__name">
                  {formatMonth(m.month)}
                  {note && <small className="mbm__note">{note}</small>}
                </span>
                <Figures growth={m.growth_xp} lost={m.lost_xp} forgone={m.forgone_xp} />
                <span className="mbm__chev" aria-hidden="true">▸</span>
              </button>
              {open && (
                <ul className="mbm__areas" id={panelId}>
                  {m.areas.length === 0 ? (
                    <li className="mbm__quiet">Nothing earned, lost or forgone this month.</li>
                  ) : (
                    m.areas.map((a) => (
                      <li key={a.area_id} className="mbm__area">
                        <span className="mbm__name">{a.label}</span>
                        <Figures growth={a.growth_xp} lost={a.lost_xp} forgone={a.forgone_xp} />
                        <span />
                      </li>
                    ))
                  )}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
