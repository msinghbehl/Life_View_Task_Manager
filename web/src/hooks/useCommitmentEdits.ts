import { useMutation, useQueryClient } from '@tanstack/react-query';
import { entriesEditApi, habitsApi } from '../lib/gapApi';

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

/** Void one logged Entry. */
export function useVoidEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entryId: number) => entriesEditApi.void(entryId),
    onSuccess: () => refreshEverythingADayTouches(queryClient),
  });
}
