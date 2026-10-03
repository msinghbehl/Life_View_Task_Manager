import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  trainingApi,
  type CoverageWindow,
  type EquipmentRow,
  type SessionDetail,
  type TodaySessionResponse,
} from '../lib/trainingApi';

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

/** `GET /programs/{id}`'s Cards-with-Slots shape -- the one place this
 * app can resolve a live Slot's own id for a given `(card_id,
 * exercise_id)` pair (`trainingApi.ts`'s `ProgramDetail` docstring).
 * Ticket 112b's own need: the `needs_increment` prompt has to `PATCH
 * /slots/{slot_id}`, and a Session's frozen `prescribed_set` never
 * carries one. */
export function useProgramDetail(programId: number | undefined) {
  return useQuery({
    queryKey: ['training', 'program-detail', programId ?? -1],
    queryFn: () => trainingApi.programDetail(programId as number),
    enabled: programId != null,
    staleTime: 30_000,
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

/** `GET /sessions/{id}/progression` (ticket 108) -- read here for its
 * `needs_increment` status (ticket 112b). Reads the CURRENT session's own
 * live-logged sets (never gated on "finished", unlike `core.progression
 * .progress_for_slot`'s cross-session fold -- `core/progression.py`'s own
 * `session_progression` function reads `logged_set WHERE prescribed_set_id
 * = ps.id` with no `finished_at` filter at all), so this updates as sets
 * are logged within the open Session, not just after Finish. */
export function useSessionProgression(sessionId: number | undefined) {
  return useQuery({
    queryKey: ['training', 'progression', sessionId ?? -1],
    queryFn: () => trainingApi.sessionProgression(sessionId as number),
    enabled: sessionId != null,
  });
}

/** Writes a Slot's `increment` override (ticket 108's follow-up; wired to
 * the `needs_increment` prompt by ticket 112b). Not optimistic -- unlike
 * `useLogSet`/`useSetRir`, nothing on screen shows a provisional "done"
 * state before the server confirms; the prompt just shows its own
 * pending/error state and disappears once the invalidated refetch of
 * `/sessions/{id}/progression` confirms the Slot no longer needs one. */
export function useSetSlotIncrement() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ slotId, increment }: { slotId: number; increment: number }) =>
      trainingApi.editSlotIncrement(slotId, increment),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['training', 'progression'] });
      queryClient.invalidateQueries({ queryKey: ['training', 'program-detail'] });
    },
  });
}

/** `GET /coverage` (ticket 110) -- `window` is a mode switch
 * (LVTM-0018), never a different widget: `CoveragePanel` is the one
 * component for both `7d` and `30d`, so this is the one hook for both,
 * keyed on `window` so switching it is a plain cache-keyed refetch, not
 * a remount. Disabled with no `programId`, matching `useTodaySession`'s
 * own "never fire with `program_id=NaN`" guard. */
export function useCoverage(programId: number | undefined, window: CoverageWindow) {
  return useQuery({
    queryKey: ['training', 'coverage', programId ?? -1, window],
    queryFn: () => trainingApi.coverage(programId as number, window),
    enabled: programId != null,
    staleTime: 30_000,
  });
}

/** `GET /coverage/swap` (ticket 110) -- fetched lazily, only once a
 * below-band row's own "suggest a swap" affordance is expanded
 * (`CoveragePanel`'s `expandedMuscle` state), so a panel with several
 * shortfalls never fires one request per row on mount. ⚠️ Read-only: see
 * `trainingApi.ts`'s own docstring -- nothing here, or anywhere this
 * hook's result reaches, may write a Program/Card/Slot row (ADR 0035). */
export function useSwapSuggestion(muscle: string | undefined) {
  return useQuery({
    queryKey: ['training', 'coverage-swap', muscle ?? ''],
    queryFn: () => trainingApi.suggestSwap(muscle as string),
    enabled: muscle != null,
    staleTime: 60_000,
  });
}

/** `GET /equipment` (ticket 112b) -- the apartment-gym inventory
 * `core.equipment` already owns (112a). Consulted live, never versioned
 * (LVTM-0024's test, `core/equipment.py`'s own docstring), so a plain
 * cached query with no per-Session scoping is the right shape. */
export function useEquipment() {
  return useQuery({
    queryKey: ['training', 'equipment'],
    queryFn: () => trainingApi.equipment(),
    staleTime: 30_000,
  });
}

/** The `⊘ not available here` tap. Optimistic, same shape as `useLogSet`/
 * `useSetRir`: the button's own pressed state must move the instant you
 * tap it (this is a control someone is operating standing at a machine,
 * same requirement as the chips), and roll back visibly if the write is
 * refused -- including the ordinary case where `core.equipment.set_
 * available` refuses a no-op (CLAUDE.md: a write that changes nothing
 * must never read as `{"ok": true}`, so a race that fires the same
 * request twice must surface as an error here, not a silent second
 * success). */
export function useSetEquipmentAvailable() {
  const queryClient = useQueryClient();
  const queryKey = ['training', 'equipment'] as const;
  return useMutation({
    mutationFn: ({ equipment, available }: { equipment: string; available: boolean }) =>
      trainingApi.setEquipmentAvailable(equipment, available),
    onMutate: async ({ equipment, available }) => {
      await queryClient.cancelQueries({ queryKey });
      const previous = queryClient.getQueryData<EquipmentRow[]>(queryKey);
      queryClient.setQueryData<EquipmentRow[]>(queryKey, (rows) =>
        (rows ?? []).map((row) => (row.equipment === equipment ? { ...row, available } : row)),
      );
      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) queryClient.setQueryData(queryKey, context.previous);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey }),
  });
}
