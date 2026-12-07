import '../ui/layout.css';
import './growth.css';
import { useState } from 'react';
import { WindowPicker, type GrowthWindow } from '../ui/WindowPicker';
import { MonthCalendar } from '../ui/MonthCalendar';
import { MergedGrowthPanel } from './MergedGrowthPanel';
import { LostForgonePanel } from './LostForgonePanel';
import { MonthByMonth } from './MonthByMonth';
import { LevelMarker } from './LevelMarker';
import { CoachingArchive } from './CoachingArchive';
import { useNavigate } from 'react-router-dom';
import { useHeatmap } from '../../hooks/useWidgets';
import { formatSince, lastDayOfMonth, maxIso, shiftMonth, todayIso, windowSince } from '../../lib/dates';

/** The new system starts empty (LVTM-0016) -- no Task_IQ row is ever
 * imported, so the earliest a Growth figure can honestly claim is this
 * app's own first write. There is no server-reported "install date"
 * endpoint yet, so `all` falls back to this constant rather than an
 * unbounded query; flagged in this phase's report as a judgment call. */
/** The day real use began. Everything before it is empty by
 * construction — the system started with no imported history at all
 * ([LVTM-0016](../../../docs/adr/0016-the-new-system-starts-empty.md)),
 * so a window reaching back further does not show more, it shows the
 * same figures spread over weeks that never happened and invites
 * "why is my 30-day total so low".
 *
 * ⚠️ This was `2026-01-01`, a placeholder nobody revisited. */
const LAUNCH_DATE = '2026-09-07';

/**
 * `Growth` — where you review (LVTM-0020). Order fixed: `merged growth
 * panel → Lost/Forgone → month by month → heatmap → Level → coaching archive` (ticket 28).
 * ⚠️ The window picker is Growth's *only* range control — Today never
 * gets one. ⚠️ A `since` date is mandatory and rendered on every window,
 * all-time included (LVTM-0012) — no figure on this page is ever a
 * lifetime total.
 */
export function GrowthPage() {
  const navigate = useNavigate();
  const [window, setWindow] = useState<GrowthWindow>('30d');
  const today = todayIso();
  // ⚠️ Clamped at the launch date. A 30-day window on day one otherwise
  // reads "since Aug 9" over a baseline that did not exist, which is
  // what LVTM-0012 means by every XP figure carrying an honest `since`.
  const since = maxIso(windowSince(today, window, LAUNCH_DATE), LAUNCH_DATE);

  // ⚠️ The calendar navigates by MONTH, independently of the page's
  // window picker. They answer different questions: the picker scopes the
  // XP figures ("how much growth since when"), the calendar asks "what
  // did that month look like". Tying the calendar to a 30d/6mo/1yr window
  // would mean it could never show a single clean month, which is the
  // thing being asked for.
  const [month, setMonth] = useState(today.slice(0, 7));
  const firstMonth = LAUNCH_DATE.slice(0, 7);
  const thisMonth = today.slice(0, 7);
  // Clamped to the tracked range at both ends: nothing exists before the
  // launch date (LVTM-0016 -- the system starts empty), and a heatmap of
  // the future is refused by the server anyway.
  const monthStart = maxIso(`${month}-01`, LAUNCH_DATE);
  const monthEnd = month === thisMonth ? today : lastDayOfMonth(month);
  const { data: heatmapData } = useHeatmap({ all_areas: true }, monthStart, monthEnd);

  return (
    <main className="page" data-testid="growth-page">
      <div className="page__scroll">
        <header className="page__head growth-hero">
          <p className="growth-hero__eyebrow num" data-testid="growth-since">
            {formatSince(since)}
          </p>
          <h1>Growth</h1>
        </header>
        <div className="section growth-range">
          <WindowPicker value={window} onChange={setWindow} />
        </div>
        {/* ⚠️ Two unbounded stacks, not a grid of tiles (LVTM-0021,
          * LVTM-0036). On a phone they are one column in the fixed order
          * (ticket 28); on the Mac the figures take the left and the
          * review surfaces the right. */}
        <div className="growth-cols">
          <div className="panel-stack">
            <MergedGrowthPanel since={since} until={today} />
            <LostForgonePanel since={since} until={today} />
            {/* ⚠️ Ticket 124 — from launch, not from the picker's `since`:
              * it reviews whole months, like the calendar. */}
            <MonthByMonth since={LAUNCH_DATE} until={today} />
          </div>
          <div className="panel-stack">
            <section className="section panel" aria-labelledby="heatmap-heading">
              <h2 className="eyebrow" id="heatmap-heading">
                <span>Consistency</span>
              </h2>
              {/* ⚠️ Ticket 104 — `onSelectDay` is the way into a past day.
                * Tapping a Mark to see what produced it is LVTM-0022's
                * heatmap read the obvious way, and it keeps the range
                * control on the review surface where LVTM-0020 puts it
                * rather than on `Today`. */}
              <MonthCalendar
                month={month}
                days={heatmapData?.items ?? []}
                today={today}
                onPrev={month > firstMonth ? () => setMonth(shiftMonth(month, -1)) : null}
                onNext={month < thisMonth ? () => setMonth(shiftMonth(month, 1)) : null}
                onSelectDay={(day) => navigate(`/growth/day/${day.date}`)}
              />
            </section>
            <LevelMarker />
            <CoachingArchive />
          </div>
        </div>
      </div>
    </main>
  );
}
