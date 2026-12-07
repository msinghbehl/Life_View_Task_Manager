import { useMutation, useQuery } from '@tanstack/react-query';
import { cardioApi, type BoutValues, type CardioSlotFields } from '../lib/cardioApi';
import { addDays, todayIso } from '../lib/dates';

/** How far back the Train page's Recent cardio looks (D5): today and the 13 days before. */
export const RECENT_DAYS = 14;

export function useRecentBouts() {
  const since = addDays(todayIso(), 1 - RECENT_DAYS);
  return useQuery({ queryKey: ['training', 'recent-bouts', since], queryFn: () => cardioApi.recent(since) });
}

/* None optimistic: each write is either refused with core's reason or
 * re-reads every query through the global mutation cache (`lib/queryClient.ts`). */

export function useAddCardioExercise() {
  return useMutation({
    mutationFn: ({ name, equipment }: { name: string; equipment: string | null }) =>
      cardioApi.addCardioExercise(name, equipment),
  });
}

export function useAddCardioSlot() {
  return useMutation({
    mutationFn: ({ cardId, body }: { cardId: number; body: CardioSlotFields & { exercise_id: number } }) =>
      cardioApi.addSlot(cardId, body),
  });
}

export function useEditCardioSlot() {
  return useMutation({
    mutationFn: ({ slotId, body }: { slotId: number; body: Partial<CardioSlotFields & { exercise_id: number }> }) =>
      cardioApi.editSlot(slotId, body),
  });
}

export function useRemoveCardioSlot() {
  return useMutation({ mutationFn: (slotId: number) => cardioApi.removeSlot(slotId) });
}

export function useReorderCardioSlots() {
  return useMutation({
    mutationFn: ({ cardId, slotIds }: { cardId: number; slotIds: number[] }) => cardioApi.reorderSlots(cardId, slotIds),
  });
}

/** Log into an open Session, or Backfill a finished one: two URLs, never inferred (LVTM-0025). */
export function useSessionBout(sessionId: number, backfill: boolean) {
  return useMutation({
    mutationFn: ({ prescribedBoutId, values }: { prescribedBoutId: number; values: BoutValues }) =>
      backfill
        ? cardioApi.backfillBout(sessionId, prescribedBoutId, values)
        : cardioApi.logBout(sessionId, prescribedBoutId, values),
  });
}

export function useLogStandaloneBout() {
  return useMutation({
    mutationFn: ({ exerciseId, performedOn, values }: { exerciseId: number; performedOn: string; values: BoutValues }) =>
      cardioApi.logStandalone(exerciseId, performedOn, values),
  });
}

export function useCorrectBout() {
  return useMutation({
    mutationFn: ({ boutId, values }: { boutId: number; values: BoutValues }) => cardioApi.correctBout(boutId, values),
  });
}

export function useVoidBout() {
  return useMutation({ mutationFn: (boutId: number) => cardioApi.voidBout(boutId) });
}
