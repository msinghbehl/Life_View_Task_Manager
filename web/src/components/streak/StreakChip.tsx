import { FlameGlyph, ShieldGlyph } from './glyphs';
import { newShieldPhrase, unitWord, type StreakView } from './streakModel';

/** The denser rows' streak (Area pages, a Goal's "What serves it", an
 * Allowance gauge): flame, count, and held Shields as pips inside one
 * pill. Neutral by default; amber only when kept (your own activity). */
export function StreakChip({
  name,
  view,
  onOpen,
}: {
  name: string;
  view: StreakView;
  onOpen: () => void;
}) {
  return (
    <button
      type="button"
      className="streak-chip"
      data-active={view.active ? 'yes' : undefined}
      data-new={view.earnedAt !== null ? 'yes' : undefined}
      aria-label={`"${name}": ${view.streak}-${unitWord(view.unit).replace(/s$/, '')} streak, ${view.shields} Shields held${newShieldPhrase(view)}. Details`}
      onClick={onOpen}
    >
      <FlameGlyph />
      <span className="num">{view.streak}</span>
      {view.shields > 0 && (
        <span className="streak-chip__pips" data-testid="shield-pips">
          {Array.from({ length: view.shields }, (_, i) => (
            <ShieldGlyph key={i} />
          ))}
        </span>
      )}
    </button>
  );
}
