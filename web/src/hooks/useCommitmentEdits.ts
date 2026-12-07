import { useMutation } from '@tanstack/react-query';
import { entriesEditApi } from '../lib/entriesApi';
import { pauseApi } from '../lib/freezeApi';
import { habitsApi } from '../lib/habitsApi';
import type { FreezePayload } from '../lib/freezeApi';

// Ticking, freezing and voiding move the streak, the gauge, the Mark and
// the XP at once (LVTM-0026). None of these hooks refreshes anything
// itself: `lib/queryClient.ts` invalidates every query after every write.

/** Tick / un-tick one Habit for one day. */
export function useHabitTick(habitId: number, day: string) {
  const tick = useMutation({ mutationFn: () => habitsApi.complete(habitId, day) });
  const untick = useMutation({ mutationFn: () => habitsApi.uncomplete(habitId, day) });
  return { tick, untick };
}

/** Freeze one Habit or Allowance for a day (ticket 98). */
export function useFreezeCommitment(kind: 'habit' | 'allowance', id: number) {
  return useMutation({
    mutationFn: (payload: FreezePayload) =>
      kind === 'habit' ? pauseApi.freezeHabit(id, payload) : pauseApi.freezeAllowance(id, payload),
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
  return useMutation({
    mutationFn: (pauseId: number) =>
      kind === 'habit'
        ? pauseApi.unfreezeHabit(id, pauseId)
        : pauseApi.unfreezeAllowance(id, pauseId),
  });
}

/** Void one logged Entry. */
export function useVoidEntry() {
  return useMutation({ mutationFn: (entryId: number) => entriesEditApi.void(entryId) });
}
