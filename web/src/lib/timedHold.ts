/**
 * A timed hold counts seconds, not reps (ticket 155). The server says which
 * exercises those are (`timed`) and stores the seconds in `reps`, so every
 * place that words a set or a range goes through here and cannot disagree.
 */

/** `43` -> `43 s`; a minute or more reads as a clock, `65` -> `1:05`. */
export function formatHold(seconds: number): string {
  if (seconds < 60) return `${seconds} s`;
  const rest = seconds % 60;
  return `${Math.floor(seconds / 60)}:${rest < 10 ? '0' : ''}${rest}`;
}

/** A prescription's range: `8-10` for reps, `30-60 s` for a hold. The caller
 * picks the dash, so a hold reads like the rep ranges beside it. */
export function rangeText(lo: number, hi: number, timed: boolean, dash = '-'): string {
  return `${lo}${dash}${hi}${timed ? ' s' : ''}`;
}

/** One logged set's count, as a chip shows it: `10` reps, `43 s` held. */
export function countText(count: number, timed: boolean): string {
  return timed ? formatHold(count) : String(count);
}

/** The same count in a sentence: `10 reps`, `43 s`. */
export function countWords(count: number, timed: boolean): string {
  return timed ? formatHold(count) : `${count} reps`;
}
