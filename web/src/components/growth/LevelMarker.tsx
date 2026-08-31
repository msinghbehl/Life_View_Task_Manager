import { useProgressionBadge } from '../../hooks/useWidgets';

/**
 * Fourth in Growth's fixed order. ⚠️ HARD SEMANTIC RULE (story 14,
 * LVTM-0012): the Level is a **milestone marker**, never a progress bar
 * or any other fill/track visualisation. It folds *positive* XP deltas
 * only, all time, and can never fall — but rendering it as a fill would
 * misrepresent it as something with a ceiling to reach, and placing an
 * unwindowed number above every windowed one on this page invites
 * reading it as the lifetime total LVTM-0012 forbids. There is
 * deliberately no `<progress>`, no track, no percentage here — a plain
 * marker glyph and the level number only.
 */
export function LevelMarker() {
  const { data } = useProgressionBadge({ all_areas: true });
  if (!data) return null;

  return (
    <section className="section" aria-labelledby="level-heading">
      <h2 className="eyebrow" id="level-heading">
        <span>Level</span>
      </h2>
      <div className="level-marker" data-testid="level-marker">
        <span className="level-marker__glyph" aria-hidden="true">
          ◆
        </span>
        <span className="level-marker__num num">{data.level}</span>
        <span className="level-marker__hint">A milestone, not a meter — it never falls.</span>
      </div>
    </section>
  );
}
