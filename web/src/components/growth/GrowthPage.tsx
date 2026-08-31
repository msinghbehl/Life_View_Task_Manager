import '../ui/layout.css';
import './growth.css';
import { useState } from 'react';
import { WindowPicker, type GrowthWindow } from '../ui/WindowPicker';
import { Heatmap } from '../ui/Heatmap';
import { MergedGrowthPanel } from './MergedGrowthPanel';
import { LostForgonePanel } from './LostForgonePanel';
import { LevelMarker } from './LevelMarker';
import { CoachingArchive } from './CoachingArchive';
import { useHeatmap } from '../../hooks/useWidgets';
import { formatSince, todayIso, windowSince } from '../../lib/dates';

/** The new system starts empty (LVTM-0016) -- no Task_IQ row is ever
 * imported, so the earliest a Growth figure can honestly claim is this
 * app's own first write. There is no server-reported "install date"
 * endpoint yet, so `all` falls back to this constant rather than an
 * unbounded query; flagged in this phase's report as a judgment call. */
const LAUNCH_DATE = '2026-01-01';

/**
 * `Growth` — where you review (LVTM-0020). Order fixed: `merged growth
 * panel → Lost/Forgone → heatmap → Level → coaching archive` (ticket 28).
 * ⚠️ The window picker is Growth's *only* range control — Today never
 * gets one. ⚠️ A `since` date is mandatory and rendered on every window,
 * all-time included (LVTM-0012) — no figure on this page is ever a
 * lifetime total.
 */
export function GrowthPage() {
  const [window, setWindow] = useState<GrowthWindow>('30d');
  const today = todayIso();
  const since = windowSince(today, window, LAUNCH_DATE);
  const { data: heatmapData } = useHeatmap({ all_areas: true }, since, today);

  return (
    <main className="page" data-testid="growth-page">
      <div className="page__scroll">
        <header className="page__head">
          <h1>Growth</h1>
          <p className="sub" data-testid="growth-since">
            {formatSince(since)}
          </p>
        </header>
        <div className="section">
          <WindowPicker value={window} onChange={setWindow} />
        </div>
        <MergedGrowthPanel since={since} until={today} />
        <LostForgonePanel since={since} until={today} />
        <section className="section" aria-labelledby="heatmap-heading">
          <h2 className="eyebrow" id="heatmap-heading">
            <span>Consistency</span>
          </h2>
          <Heatmap days={heatmapData?.items ?? []} />
        </section>
        <LevelMarker />
        <CoachingArchive />
      </div>
    </main>
  );
}
