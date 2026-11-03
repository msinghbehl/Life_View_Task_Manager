import { useParams, Link } from 'react-router-dom';
import '../ui/layout.css';
import '../today/today.css';
import { CommitmentsByPeriod } from '../today/CommitmentsByPeriod';
import { NutritionTodaySection } from '../today/NutritionTodaySection';

/**
 * One past day, in full (ticket 104).
 *
 * > *"I want to see how i did and what i did on sept 20th."*
 *
 * ⚠️ **This lives on the review side, not on `Today`.** LVTM-0020 is
 * explicit that `Today` *acts* and is fixed at `window=today` with no
 * range control, while `Growth` *reviews*; a date picker bolted onto
 * `Today` would quietly make it Growth. So the way in is a heatmap cell
 * — which is LVTM-0022's Mark drilling into what produced it, and the
 * heatmap is already the one surface with exactly one cell per day.
 *
 * ⚠️ **It is a fold, never a stored snapshot** (LVTM-0006). It therefore
 * shows the day *as it stands now* — after any Backfill or Correction
 * since — rather than as it looked at the time. That is the right answer
 * to "how did I do", and it is the only one that can never contradict
 * the heatmap, which is the same economy drawn a second way (LVTM-0026).
 * A stored snapshot would drift the moment a Backfill landed.
 *
 * ⚠️ **Read-mostly.** The day's verdict is closed, so a write here is a
 * Backfill or a Correction (LVTM-0025), not the same act as ticking
 * today — the page says so rather than letting the controls imply
 * otherwise.
 */
export function DayPage() {
  const { date } = useParams<{ date: string }>();

  // ⚠️ Validated here as well as on the server. A malformed URL must not
  // reach the widgets and render six broken sections; one honest line
  // beats six empty states.
  if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date)) {
    return (
      <main className="page">
        <div className="page__scroll">
          <header className="page__head">
            <h1>Day</h1>
          </header>
          <p className="empty">
            {date ? `"${date}" is not a date.` : 'No date given.'}{' '}
            <Link to="/growth">Back to Growth</Link>
          </p>
        </div>
      </main>
    );
  }

  const label = new Date(`${date}T00:00:00`).toLocaleDateString(undefined, {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  });

  return (
    <main className="page" data-testid="day-page">
      <div className="page__scroll">
        <header className="page__head">
          <h1>{label}</h1>
          <Link className="day-back" to="/growth">
            ← Growth
          </Link>
        </header>
        {/* ⚠️ Stated plainly rather than implied by greyed-out controls.
          * The difference between "this is how it was" and "this is how
          * it is now" is exactly the thing a reader would otherwise
          * assume wrongly. */}
        <p className="day-note">
          As it stands now — including anything backfilled or corrected since.
          Logging here is a <strong>Backfill</strong>, not today&rsquo;s tick.
        </p>
        <div className="panel-stack">
          <CommitmentsByPeriod asOf={date} />
          <NutritionTodaySection day={date} />
        </div>
      </div>
    </main>
  );
}
