import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { trainingApi, type SessionDetail, type TodaySessionResponse } from '../lib/trainingApi';

/** Every Program the server knows about (ticket 107c's plain list
 * route). Cheap and cached -- `/train`'s own program lookup and both
 * entry points (the Gym Habit row on Today, the Fitness Area row) share
 * this one query rather than each fetching it separately. */
export function useTrainingPrograms() {
  return useQuery({
    queryKey: ['training', 'programs'],
    queryFn: () => trainingApi.programs(),
    staleTime: 60_000,
  });
}

function todaySessionKey(programId: number) {
  return ['training', 'today-session', programId] as const;
}

/** `GET /sessions/today` -- a pure preview until a Session is actually
 * opened (see `trainingApi.ts`'s docstring). Disabled with no
 * `programId`, so a page still resolving which Program to use never
 * fires a request with `program_id=NaN`. */
export function useTodaySession(programId: number | undefined) {
  return useQuery({
    queryKey: todaySessionKey(programId ?? -1),
    queryFn: () => trainingApi.todaySession(programId as number),
    enabled: programId != null,
  });
}

export function useOpenSession(programId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => trainingApi.openSession(programId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: todaySessionKey(programId) }),
  });
}

/** Append one logged set, optimistically -- the chip fills and the
 * footer's count moves the instant you confirm, and both roll back to
 * the server's own last-known state if the write fails (requirement:
 * "a tap that silently does nothing at the gym is worse than an
 * error"). `onSettled` always refetches so set_no/ids end up exactly
 * what the server assigned, never the optimistic placeholder. */
export function useLogSet(programId: number, sessionId: number | undefined) {
  const queryClient = useQueryClient();
  const queryKey = todaySessionKey(programId);
  return useMutation({
    mutationFn: ({
      prescribedSetId,
      reps,
      load,
    }: {
      prescribedSetId: number;
      reps: number;
      load: number;
    }) => {
      if (sessionId == null) throw new Error('no open session');
      return trainingApi.logSet(sessionId, prescribedSetId, reps, load);
    },
    onMutate: async ({ prescribedSetId, reps, load }) => {
      await queryClient.cancelQueries({ queryKey });
      const previous = queryClient.getQueryData<TodaySessionResponse>(queryKey);
      if (previous?.status === 'open' && sessionId != null) {
        const optimistic: SessionDetail = {
          ...previous.session,
          logged_sets: previous.session.logged_sets + 1,
          exercises: previous.session.exercises.map((ex) =>
            ex.prescribed_set.id === prescribedSetId
              ? {
                  ...ex,
                  logged_sets: [
                    ...ex.logged_sets,
                    {
                      id: -Date.now(),
                      session_id: sessionId,
                      prescribed_set_id: prescribedSetId,
                      set_no: ex.logged_sets.length + 1,
                      reps,
                      load,
                      source: 'web',
                      voided_at: null,
                    },
                  ],
                }
              : ex,
          ),
        };
        queryClient.setQueryData<TodaySessionResponse>(queryKey, () => ({
          status: 'open',
          session: optimistic,
        }));
      }
      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) queryClient.setQueryData(queryKey, context.previous);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey }),
  });
}

/** The per-exercise RIR buttons. ⚠️ `rir` is always `0 | 1 | 3` here --
 * see `trainingApi.ts`'s module docstring for why a boolean must never
 * reach this call. */
export function useSetRir(programId: number, sessionId: number | undefined) {
  const queryClient = useQueryClient();
  const queryKey = todaySessionKey(programId);
  return useMutation({
    mutationFn: ({ prescribedSetId, rir }: { prescribedSetId: number; rir: 0 | 1 | 3 }) => {
      if (sessionId == null) throw new Error('no open session');
      return trainingApi.setRir(sessionId, prescribedSetId, rir);
    },
    onMutate: async ({ prescribedSetId, rir }) => {
      await queryClient.cancelQueries({ queryKey });
      const previous = queryClient.getQueryData<TodaySessionResponse>(queryKey);
      if (previous?.status === 'open') {
        queryClient.setQueryData<TodaySessionResponse>(queryKey, () => ({
          status: 'open',
          session: {
            ...previous.session,
            exercises: previous.session.exercises.map((ex) =>
              ex.prescribed_set.id === prescribedSetId ? { ...ex, rir } : ex,
            ),
          },
        }));
      }
      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) queryClient.setQueryData(queryKey, context.previous);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey }),
  });
}

export function useFinishSession(programId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: number) => trainingApi.finishSession(sessionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: todaySessionKey(programId) }),
  });
}

/** The Exercise behind one `prescribed_set`/Slot -- fetched eagerly
 * (unlike `useForgoneDetail`'s lazy pattern) because `ExerciseBlock`
 * needs the *name* for its own header on every render, not only once the
 * `ⓘ form` Sheet opens. React Query's cache means that Sheet reuses this
 * exact response rather than firing a second request. */
export function useExerciseDetail(exerciseId: number | undefined) {
  return useQuery({
    queryKey: ['training', 'exercise', exerciseId ?? -1],
    queryFn: () => trainingApi.exercise(exerciseId as number),
    enabled: exerciseId != null,
    staleTime: 5 * 60_000,
  });
}
