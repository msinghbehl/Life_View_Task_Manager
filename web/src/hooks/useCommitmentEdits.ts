import { useMutation, useQueryClient } from '@tanstack/react-query';
import { entriesEditApi, habitsApi, pauseApi } from '../lib/gapApi';
import type { FreezePayload } from '../lib/gapApi';

/**
 * ⚠️ One invalidation list for every act that changes what a day looks
 * like. Ticking a Habit or voiding an Entry moves the streak, the gauge,
 * the Mark and the XP, because all four are folds over the same logs
 * (LVTM-0026) — so a partial refresh leaves the page disagreeing with
 * itself, which is ticket 73 all over again.
 */
function refreshEverythingADayTouches(queryClient: ReturnType<typeof useQueryClient>) {
  for (const key of [
    ['streak-panel'],
    ['remaining-gauge'],
    ['filtered-list'],
    ['heatmap'],
    ['progression-badge'],
    ['gap'],
    ['widget', 'nutrition'],
    ['day-entries'],
    ['pause-history'],
  ]) {
    queryClient.invalidateQueries({ queryKey: key });
  }
}

/** Tick / un-tick one Habit for one day. */
export function useHabitTick(habitId: number, day: string) {
  const queryClient = useQueryClient();
  const onSettled = () => refreshEverythingADayTouches(queryClient);

  const tick = useMutation({ mutationFn: () => habitsApi.complete(habitId, day), onSuccess: onSettled });
  const untick = useMutation({
    mutationFn: () => habitsApi.uncomplete(habitId, day),
    onSuccess: onSettled,
  });
  return { tick, untick };
}

/**
 * Freeze one Habit or Allowance for a day (ticket 98).
 *
 * ⚠️ Invalidates the same full list every other day-touching act does.
 * A freeze moves the streak, the Mark, the gauge AND the frozen-day
 * count, so a partial refresh would leave the page showing a streak it
 * had just stopped being owed.
 */
export function useFreezeCommitment(kind: 'habit' | 'allowance', id: number) {
  const queryClient = useQueryClient();
  const onSuccess = () => refreshEverythingADayTouches(queryClient);
  return useMutation({
    mutationFn: (payload: FreezePayload) =>
      kind === 'habit' ? pauseApi.freezeHabit(id, payload) : pauseApi.freezeAllowance(id, payload),
    onSuccess,
  });
}

/**
 * Un-freeze one Habit or Allowance (ticket 119).
 *
 * ⚠️ The counterpart `FreezeButton` never had. It rendered a static
 * `<span>frozen</span>` — a state with no way out — which is the same
 * one-way affordance ticket 90 was raised to remove from the gauge row
 * (`+` could add and nothing could take back), reintroduced by ticket 98
 * one component over.
 */
export function useUnfreezeCommitment(kind: 'habit' | 'allowance', id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (pauseId: number) =>
      kind === 'habit'
        ? pauseApi.unfreezeHabit(id, pauseId)
        : pauseApi.unfreezeAllowance(id, pauseId),
    onSuccess: () => refreshEverythingADayTouches(queryClient),
  });
}

/** Void one logged Entry. */
export function useVoidEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entryId: number) => entriesEditApi.void(entryId),
    onSuccess: () => refreshEverythingADayTouches(queryClient),
  });
}
