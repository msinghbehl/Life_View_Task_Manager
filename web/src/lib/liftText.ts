/** Shared by a Goal's Checkpoints and Today's Countdown (147b, 147c). */
import { formatAmountNoSuffix } from './units';

/** Whole days from one ISO date to another, never through a local clock. */
export function daysBetween(from: string, to: string): number {
  const utc = (iso: string) => Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10)));
  return Math.round((utc(to) - utc(from)) / 86_400_000);
}

/** One next-Gain pair as the lift reads it: seconds, reps, or load × reps. */
export function gainText(kind: 'weighted' | 'bodyweight' | 'timed', [load, reps]: [number, number]): string {
  if (kind === 'timed') return `${reps} s`;
  if (load === 0) return `${reps} reps`;
  return `${formatAmountNoSuffix(load, 'POUNDS').replace(/\.0$/, '')} × ${reps}`;
}
