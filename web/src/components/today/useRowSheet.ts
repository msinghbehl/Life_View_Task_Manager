import { useState } from 'react';

export type RowSheet = 'menu' | 'streak' | 'link' | null;

/** One open sheet per row: its ⋯ menu, the streak detail, the link
 * sheet. Kept as state in the row so the ring or chip and the menu's
 * "Streak & Shields" open the very same sheet. */
export function useRowSheet() {
  return useState<RowSheet>(null);
}
