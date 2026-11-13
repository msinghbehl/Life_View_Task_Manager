import { useMutation, useQuery } from '@tanstack/react-query';
import { setsApi, type SetValues } from '../lib/trainingSetsApi';

/** One Session's full detail (`GET /sessions/{id}`), live sets only. */
export function useSessionDetail(sessionId: number | undefined) {
  return useQuery({
    queryKey: ['training', 'session', sessionId ?? -1],
    queryFn: () => setsApi.session(sessionId as number),
    enabled: sessionId != null,
  });
}

/** The most recent FINISHED Session of a Program, or `null` (the list is
 * newest first, and an open Session is not something to review). */
export function useLastFinishedSession(programId: number | undefined) {
  return useQuery({
    queryKey: ['training', 'sessions', programId ?? -1],
    queryFn: async () => {
      const rows = await setsApi.sessions(programId as number);
      return rows.find((row) => row.finished_at != null) ?? null;
    },
    enabled: programId != null,
  });
}

/** Not optimistic: a Correction re-works the next weights, so the sheet
 * waits for the server and shows its own pending/error state. The global
 * mutation cache then refetches every read (`lib/queryClient.ts`). */
export function useCorrectSet() {
  return useMutation({
    mutationFn: ({ loggedSetId, values }: { loggedSetId: number; values: SetValues }) =>
      setsApi.correctSet(loggedSetId, values),
  });
}

export function useRemoveSet() {
  return useMutation({ mutationFn: (loggedSetId: number) => setsApi.removeSet(loggedSetId) });
}

/** Add a set to a finished Session (a Backfill). Not optimistic, like a
 * Correction: it re-works the day's Completeness and the next weights. */
export function useBackfillSet(sessionId: number) {
  return useMutation({
    mutationFn: ({ prescribedSetId, values }: { prescribedSetId: number; values: SetValues }) =>
      setsApi.backfillSet(sessionId, prescribedSetId, values),
  });
}
