import type { LoggedSet } from './trainingApi';

/** A set stamped after its Session finished was added later (ticket 149). A
 * fold over two instants (`logged_set.logged_at`, `session.finished_at`), never
 * a stored flag. A `null` stamp, from before migration 0042, is unknown, not "later". */
export function addedLater(set: LoggedSet, finishedAt: string | null | undefined): boolean {
  return set.logged_at != null && finishedAt != null && set.logged_at > finishedAt;
}
