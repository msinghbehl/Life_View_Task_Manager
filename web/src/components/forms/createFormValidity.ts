import { ApiError } from '../../lib/apiClient';
import type { EntityKindForCreate } from '../../lib/entitiesApi';

interface ScheduleFields {
  kind: EntityKindForCreate;
  scheduleKind: 'weekday_set' | 'n_per_week';
  weekdays: number[];
  nPerWeek: number;
  amount: string;
}

/** The first kind-specific field the server would refuse, in words, or `null`.
 * Ticket 145: Save used to enable with no weekdays picked, then the server
 * 400'd it. Name and Area are gated separately, since they are never blank by
 * accident once filled. */
export function missingField(f: ScheduleFields): string | null {
  if (f.kind === 'habit') {
    if (f.scheduleKind === 'weekday_set' && f.weekdays.length === 0) return 'Pick at least one day.';
    if (f.scheduleKind === 'n_per_week' && !(Number.isInteger(f.nPerWeek) && f.nPerWeek >= 1 && f.nPerWeek <= 7)) {
      return 'Times per week must be 1 to 7.';
    }
  }
  if (f.kind === 'allowance' && f.amount.trim() === '') return 'Enter the bound amount.';
  return null;
}

/** A refused save names the server's reason (FastAPI's `{"detail": "..."}`). */
export function saveErrorText(error: unknown): string {
  if (error instanceof ApiError) {
    try {
      const detail: unknown = JSON.parse(error.message).detail;
      if (typeof detail === 'string' && detail) return `Couldn't save: ${detail}`;
    } catch {
      // Not JSON: fall through to the generic line.
    }
    return "Couldn't save this. Check the fields above and try again.";
  }
  return 'Something went wrong saving this.';
}
