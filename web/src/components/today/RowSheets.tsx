import './row-menu.css';

import { Sheet } from '../ui/Sheet';
import { LinkGlyph, MoreGlyph, ShieldGlyph } from '../streak/glyphs';
import { StreakDetailSheet } from '../streak/StreakDetailSheet';
import type { StreakView } from '../streak/streakModel';
import { LinkSheet } from '../links/LinkSheet';
import { FreezeAction, type FreezePeriod } from './FreezeAction';
import type { RowSheet } from './useRowSheet';
import { FREEZE_VISIBLE_AT, freezeIsLoud, type FreezeState } from './freezeRules';

/** The `⋯` button. 34px target, named per row. */
export function RowMoreButton({ name, onOpen }: { name: string; onOpen: () => void }) {
  return (
    <button type="button" className="row-more" aria-label={`More for ${name}`} onClick={onOpen}>
      <MoreGlyph />
    </button>
  );
}

/** `❄N` on the row itself, neutral ink, once the month's count is loud.
 * Below that the count lives only on the Freeze action. */
export function FrozenCount({ days }: { days: number | undefined }) {
  if (!freezeIsLoud(days)) return null;
  return (
    <span
      className="row-frozen-count num"
      title={`Frozen ${days} days this month (shown from ${FREEZE_VISIBLE_AT})`}
      aria-label={`${days} frozen days this month`}
    >
      ❄{days}
    </span>
  );
}

/** "Resting today" in place of the streak when the period is not owed.
 * A word and a glyph, never a hue. `row-paused` is kept as the class the
 * rest-day tests have always looked for. */
export function RestingChip({ why }: { why: string }) {
  return (
    <span className="row-paused row-resting" title={why}>
      <span aria-hidden="true">❄</span> Resting today
    </span>
  );
}

interface RowSheetsProps {
  sheet: RowSheet;
  onSheet: (s: RowSheet) => void;
  kind: 'habit' | 'allowance';
  entityId: number;
  name: string;
  day: string;
  freeze: FreezeState;
  view: StreakView | null;
  /** Past days are read-only: the menu is not offered at all. */
  past: boolean;
  /** The commitment's period: a one-day freeze of a weekly item lets the whole week off. */
  period: FreezePeriod;
}

export function RowSheets({ sheet, onSheet, kind, entityId, name, day, freeze, view, past, period }: RowSheetsProps) {
  const close = () => onSheet(null);
  return (
    <>
      {sheet === 'menu' && !past && (
        <Sheet open onClose={close} title={`More for ${name}`}>
          <div className="row-menu">
            <h2 className="row-menu__title">{name}</h2>
            {view && (
              <p className="row-menu__lead num">
                Streak {view.streak} · Best {view.best}
              </p>
            )}
            <FreezeAction kind={kind} entityId={entityId} day={day} name={name} period={period} onDone={close} {...freeze} />
            {view && (
              <button type="button" className="act" onClick={() => onSheet('streak')}>
                <ShieldGlyph />
                <span>
                  Streak &amp; Shields
                  <small>Best, next Shield, how Shields work</small>
                </span>
              </button>
            )}
            <button type="button" className="act" onClick={() => onSheet('link')}>
              <LinkGlyph />
              <span>
                Link to a goal
                <small>Show this inside the goal it serves</small>
              </span>
            </button>
          </div>
        </Sheet>
      )}
      {sheet === 'streak' && view && <StreakDetailSheet name={name} view={view} onClose={close} />}
      {sheet === 'link' && <LinkSheet mode="entity" kind={kind} entityId={entityId} name={name} onClose={close} />}
    </>
  );
}
