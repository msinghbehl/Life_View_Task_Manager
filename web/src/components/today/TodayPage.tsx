import '../ui/layout.css';
import './today.css';
import { AlertZone } from './AlertZone';
import { CommitmentsByPeriod } from './CommitmentsByPeriod';
import { NutritionTodaySection } from './NutritionTodaySection';
import { OpenLoopsSection } from './OpenLoopsSection';
import { InboxRowSection } from './InboxRowSection';
import { StaleDataBanner } from '../shell/StaleDataBanner';

/**
 * `Today` — where you act (LVTM-0020). Fixed at `window=today`, so there
 * is deliberately no range control anywhere on this page — a range
 * picker here would make it Growth. Section order is fixed and never
 * reorders: `gauges → habits → due today → open loops → inbox row`
 * (ticket 28). The Alert zone sits above that fixed body and renders
 * nothing at all on a day with nothing to admit (`AlertZone` returns
 * `null`, not an empty section).
 */
export function TodayPage() {
  return (
    <main className="page" data-testid="today-page">
      <div className="page__scroll">
        <header className="page__head">
          <h1>Today</h1>
        </header>
        {/* ⚠️ Above the alert zone, not inside it. LVTM-0021 admits only
          * "a persistent, decaying condition that nothing will
          * re-announce", and this is neither persistent nor decaying —
          * it disappears the moment the network answers. It is a
          * property of the whole page's data, so it sits above
          * everything that data feeds. */}
        <StaleDataBanner />
        <AlertZone />
        <CommitmentsByPeriod />
        <NutritionTodaySection />
        <OpenLoopsSection />
        <InboxRowSection />
      </div>
    </main>
  );
}
