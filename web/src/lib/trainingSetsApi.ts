/**
 * The set-level training calls (tickets 140/141): logging a set with its
 * effort, correcting one (`PUT`), removing one (`DELETE`), and reading a
 * single Session or the list of them. Split out of `trainingApi.ts` to keep
 * that file from growing.
 *
 * ⚠️ `PUT /sets/{id}` takes ALL THREE of `reps`, `load` and `rir` and nothing
 * else (`api_routes/training_sets.py`): a missing key is a 422, and
 * `rir: null` is how you say "no effort". Always send the full triple.
 */
import { api } from './apiClient';
import type { Rir } from './setEntry';
import type { SessionDetail, SessionRow } from './trainingApi';

export interface SetValues {
  reps: number;
  /** A scaled integer (LVTM-0007). */
  load: number;
  rir: Rir | null;
}

export const setsApi = {
  logSet: (sessionId: number, prescribedSetId: number, values: SetValues) =>
    api.post<{ id: number }>(`/sessions/${sessionId}/sets`, {
      prescribed_set_id: prescribedSetId,
      ...values,
    }),
  /** A Backfill (LVTM-0025, ticket 149): adds a set to a FINISHED Session. A
   * different URL from `logSet` on purpose: the two acts are never inferred. */
  backfillSet: (sessionId: number, prescribedSetId: number, values: SetValues) =>
    api.post<{ id: number }>(`/sessions/${sessionId}/sets/backfill`, {
      prescribed_set_id: prescribedSetId,
      ...values,
    }),
  /** A Correction (LVTM-0025): voids the wrong row, answers the replacement's id. */
  correctSet: (loggedSetId: number, values: SetValues) =>
    api.put<{ id: number }>(`/sets/${loggedSetId}`, values),
  removeSet: (loggedSetId: number) => api.delete<void>(`/sets/${loggedSetId}`),
  session: (sessionId: number) => api.get<SessionDetail>(`/sessions/${sessionId}`),
  sessions: (programId: number) => api.get<SessionRow[]>(`/sessions?program_id=${programId}`),
};
