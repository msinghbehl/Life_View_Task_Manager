import '../ui/layout.css';
import './today.css';
import { AlertZone } from './AlertZone';
import { GaugesSection } from './GaugesSection';
import { HabitsSection } from './HabitsSection';
import { DueTodaySection } from './DueTodaySection';
import { OpenLoopsSection } from './OpenLoopsSection';
import { InboxRowSection } from './InboxRowSection';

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
        <AlertZone />
        <GaugesSection />
        <HabitsSection />
        <DueTodaySection />
        <OpenLoopsSection />
        <InboxRowSection />
      </div>
    </main>
  );
}
