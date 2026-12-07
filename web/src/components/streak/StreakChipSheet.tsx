import { useState } from 'react';
import { StreakChip } from './StreakChip';
import { StreakDetailSheet } from './StreakDetailSheet';
import { streakView, type StreakView } from './streakModel';
import type { StreakPanelItem } from '../../lib/types';

/** A streak chip that owns its detail sheet, for rows with no `⋯` menu
 * (Area pages, a Goal's "What serves it"). Renders nothing while the
 * current-state read is in flight, never a fabricated 0. */
export function StreakChipSheet({
  name,
  item,
  unit,
}: {
  name: string;
  item: StreakPanelItem | undefined;
  unit: StreakView['unit'];
}) {
  const [open, setOpen] = useState(false);
  if (!item || item.current_streak === undefined) return null;
  const view = streakView(item, unit, false);
  return (
    <>
      <StreakChip name={name} view={view} onOpen={() => setOpen(true)} />
      {open && <StreakDetailSheet name={name} view={view} onClose={() => setOpen(false)} />}
    </>
  );
}
