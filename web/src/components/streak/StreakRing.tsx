import { ShieldGlyph } from './glyphs';
import { newShieldPhrase, ringFraction, unitWord, type StreakView } from './streakModel';

const RADIUS = 18;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

/** Today's Habit streak (LVTM-0036): the count in a ring whose arc runs
 * from the last Shield milestone to the next, with held Shields as small
 * badges on it. Amber only when the Habit is kept today; otherwise muted.
 *
 * ⚠️ An n-per-week Habit's streak is 0 until the week is satisfied
 * (ticket 37 D2), so a lone "0" after a gym visit reads as "that did not
 * register". The ring shows the week's progress (`2/3`) instead (ticket
 * 102). The Shield glyph is the only thing marking a Shield: shape, not
 * hue.
 *
 * ⚠️ `data-new` pops the ring for the one period after a Shield was
 * earned. The Shield exists only once its period closes, so ticking the
 * 10th day can never announce it; the next day can (`shield_earned_at`). */
export function StreakRing({
  name,
  view,
  onOpen,
}: {
  name: string;
  view: StreakView;
  onOpen: () => void;
}) {
  const fraction = ringFraction(view);
  const label = view.week
    ? `"${name}": ${view.week.done} of ${view.week.required} this week, streak ${view.streak}, ${view.shields} Shields held${newShieldPhrase(view)}. Details`
    : `"${name}": ${view.streak}-${unitWord(view.unit).replace(/s$/, '')} streak, ${view.shields} Shields held${newShieldPhrase(view)}. Details`;
  return (
    <button
      type="button"
      className="streak-ring"
      data-active={view.active ? 'yes' : undefined}
      data-new={view.earnedAt !== null ? 'yes' : undefined}
      aria-label={label}
      onClick={onOpen}
    >
      <svg className="streak-ring__svg" viewBox="0 0 44 44" aria-hidden="true">
        <circle className="streak-ring__track" cx="22" cy="22" r={RADIUS} />
        <circle
          className="streak-ring__arc"
          cx="22"
          cy="22"
          r={RADIUS}
          strokeDasharray={CIRCUMFERENCE}
          strokeDashoffset={CIRCUMFERENCE * (1 - fraction)}
        />
      </svg>
      <span className="streak-ring__n num" data-small={view.week ? 'yes' : undefined}>
        {view.week ? `${view.week.done}/${view.week.required}` : view.streak}
      </span>
      {view.shields > 0 && (
        <span className="streak-ring__badges" data-testid="shield-badges">
          {Array.from({ length: view.shields }, (_, i) => (
            <ShieldGlyph key={i} />
          ))}
        </span>
      )}
    </button>
  );
}
