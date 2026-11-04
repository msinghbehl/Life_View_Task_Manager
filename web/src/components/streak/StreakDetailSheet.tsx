import { Sheet } from '../ui/Sheet';
import { FlameGlyph, ShieldGlyph } from './glyphs';
import { ringFraction, unitWord, type StreakView } from './streakModel';

/** Streak, Best, Shields x/cap, the stretch to the next Shield, and how
 * Shields work. Every number is the server's (LVTM-0006).
 *
 * ⚠️ Shields are counted over CLOSED periods (`core.habit_log.shields_held`
 * folds no open period), so a streak that has just reached a milestone
 * shows its Shield when that period closes, not on the tick. The copy
 * says so rather than letting "10 days, 0 Shields" read as a bug. */
export function StreakDetailSheet({
  name,
  view,
  onClose,
}: {
  name: string;
  view: StreakView;
  onClose: () => void;
}) {
  const full = view.shields >= view.cap;
  const toGo = view.next === null ? null : view.next - view.streak;
  const word = unitWord(view.unit);
  return (
    <Sheet open onClose={onClose} title={`${name}: streak and Shields`}>
      <div className="streak-sheet">
        <h2 className="streak-sheet__title">{name}</h2>
        <p className="streak-sheet__lead">
          {view.week
            ? `${view.week.done} of ${view.week.required} done this week.`
            : view.active
              ? 'Kept this period.'
              : 'Not kept yet this period. The streak only breaks once the period closes.'}
        </p>
        {view.earnedAt !== null && (
          <p className="streak-sheet__new">
            <ShieldGlyph />
            <span>
              New Shield, earned at <span className="num">{view.earnedAt}</span> when the last{' '}
              {view.unit ?? 'period'} closed.
            </span>
          </p>
        )}
        <dl className="streak-sheet__stats">
          <div>
            <dt>Streak</dt>
            <dd className="num">{view.streak}</dd>
          </div>
          <div>
            <dt>Best</dt>
            <dd className="num">{view.best}</dd>
          </div>
          <div>
            <dt>Shields</dt>
            <dd className="num">
              {view.shields}
              <small>/{view.cap}</small>
            </dd>
          </div>
        </dl>
        {view.next !== null && (
          <div className="streak-sheet__ms">
            <FlameGlyph />
            <span className="streak-sheet__bar" aria-hidden="true">
              <i style={{ transform: `scaleX(${ringFraction({ ...view, week: null })})` }} />
            </span>
            <ShieldGlyph />
            <span className="num">{view.next}</span>
          </div>
        )}
        <p className="streak-sheet__explain">
          <ShieldGlyph />
          <span>
            {view.next === null
              ? ''
              : full
                ? `You hold the maximum ${view.cap} Shields. Reaching ${view.next} will not add another, so a streak always stays losable. `
                : `${toGo} more ${word} earns a Shield at ${view.next}. `}
            A Shield absorbs one missed period by itself: it holds the streak and never counts as
            done. Shields are counted when a period closes.
          </span>
        </p>
        <button type="button" className="streak-sheet__close" onClick={onClose}>
          Close
        </button>
      </div>
    </Sheet>
  );
}
