import '../ui/layout.css';
import './today.css';
import { AlertZone } from './AlertZone';
import { CommitmentsByPeriod } from './CommitmentsByPeriod';
import { NutritionTodaySection } from './NutritionTodaySection';
import { OpenLoopsSection } from './OpenLoopsSection';
import { InboxRowSection } from './InboxRowSection';
import { StaleDataBanner } from '../shell/StaleDataBanner';
import { FrozenDayBanner } from './FrozenDayBanner';
import { TodayProgress } from './TodayProgress';
import { todayEyebrow } from '../../lib/dates';

/**
 * `Today` — where you act (LVTM-0020). Fixed at `window=today`, so there
 * is deliberately no range control anywhere on this page — a range
 * picker here would make it Growth. Section order is fixed and never
 * reorders: `gauges → habits → due today → open loops → inbox row`
 * (ticket 28). The Alert zone sits above that fixed body and renders
 * nothing at all on a day with nothing to admit (`AlertZone` returns
 * `null`, not an empty section).
 *
 * ⚠️ The two columns below are two unbounded stacks, not a grid of tiles
 * (LVTM-0021, LVTM-0036). On a phone they are one column and the DOM
 * order above is the reading order; on the Mac the commitments take the
 * left and the rest the right.
 */
export function TodayPage() {
  return (
    <main className="page" data-testid="today-page">
      <div className="page__scroll">
        <header className="page__head today-hero">
          <p className="today-hero__eyebrow">{todayEyebrow()}</p>
          <h1>Today</h1>
          <TodayProgress>
            <FrozenDayBanner part="control" />
          </TodayProgress>
        </header>
        <div className="panel-stack">
          {/* ⚠️ Above the alert zone, not inside it. LVTM-0021 admits only
            * "a persistent, decaying condition that nothing will
            * re-announce", and this is neither persistent nor decaying —
            * it disappears the moment the network answers. It is a
            * property of the whole page's data, so it sits above
            * everything that data feeds. */}
          <StaleDataBanner />
          {/* ⚠️ Above the commitments it changes the meaning of, and above
            * the alert zone rather than inside it: a rest day is a chosen
            * state, not a decaying obligation (LVTM-0021). */}
          <FrozenDayBanner part="banner" />
          <AlertZone />
          <div className="today-cols">
            <div className="panel-stack">
              <CommitmentsByPeriod />
            </div>
            <div className="panel-stack">
              <NutritionTodaySection />
              <OpenLoopsSection />
              <InboxRowSection />
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}
