import './month-by-month.css';
import { useState } from 'react';
import { useMonthlyBreakdown } from '../../hooks/useMonthlyBreakdown';
import { EmptyState } from '../ui/EmptyState';
import { MonthChart } from './MonthChart';
import { MonthDetail, MonthTable } from './MonthDetail';
import { MonthViewSwitch } from './MonthViewSwitch';
import type { MonthView } from './monthBars';

interface MonthByMonthProps {
  since: string;
  until: string;
}

const CAPTION: Record<MonthView, string | null> = {
  growth: 'Net growth per month. A bar below the line is a month that lost more than it earned.',
  'earned-lost': null,
  lost: 'XP lost to broken streaks, per month.',
};

/**
 * `Growth`'s month-by-month review (tickets 124, 23): one bar per month on
 * one shared scale, three views, the selected month's Areas underneath.
 *
 * ⚠️ Independent of the window picker, like the heatmap calendar: it
 * answers "what did each month look like", not "how much since when".
 * ⚠️ Nothing is summed across months, in a bar, a caption or a tooltip:
 * that would be a lifetime total by another name (LVTM-0012).
 * ⚠️ `picked` records only a departure from the default, the newest month,
 * so no effect is needed once the data arrives.
 */
export function MonthByMonth({ since, until }: MonthByMonthProps) {
  const { data, isError } = useMonthlyBreakdown(since, until);
  const [view, setView] = useState<MonthView>('growth');
  const [picked, setPicked] = useState<string | null>(null);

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
  if (!data || data.months.length === 0) return null;

  const months = data.months;
  const found = months.findIndex((m) => m.month === picked);
  const selected = found >= 0 ? found : months.length - 1;
  const years = [...new Set(months.map((m) => m.month.slice(0, 4)))];
  const selectedYear = months[selected].month.slice(0, 4);
  const jump = (year: string) => {
    const last = months.map((m) => m.month.slice(0, 4)).lastIndexOf(year);
    setPicked(months[last].month);
  };
  const caption = CAPTION[view];

  return (
    <section className="section panel" aria-labelledby="mbm-heading">
      <h2 className="eyebrow" id="mbm-heading"><span>Month by month</span></h2>
      <MonthViewSwitch value={view} onChange={setView} />
      <div className="mbm-years" role="group" aria-label="Jump to year">
        {years.map((y) => (
          <button key={y} type="button" className="num" aria-pressed={y === selectedYear} onClick={() => jump(y)}>
            {y}
          </button>
        ))}
      </div>
      {caption ? (
        <p className="mbm-key">{caption}</p>
      ) : (
        <ul className="mbm-key mbm-key--legend" aria-label="Legend">
          <li><i className="mbm-bar--earned" />Earned</li>
          <li><i className="mbm-bar--lost" />Lost</li>
        </ul>
      )}
      <div data-testid="month-by-month">
        <MonthChart
          months={months}
          view={view}
          selected={selected}
          onSelect={(i) => setPicked(months[i].month)}
        />
      </div>
      <MonthDetail month={months[selected]} today={until} />
      <MonthTable months={months} />
    </section>
  );
}
