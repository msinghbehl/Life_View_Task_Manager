import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import { slotSwapApi, type ExerciseKind } from '../lib/slotSwapApi';

/** The picker's search over the exercise catalogue (`GET /exercises?q=`).
 * The previous page stays on screen while the next query loads, so the list
 * does not blink empty on every keystroke. */
export function useExerciseSearch(q: string, kind: ExerciseKind = 'strength') {
  return useQuery({
    queryKey: ['training', 'exercise-search', kind, q],
    queryFn: () => slotSwapApi.searchExercises(q, kind),
    placeholderData: keepPreviousData,
    staleTime: 5 * 60_000,
  });
}

/** Not optimistic: a swap re-seeds the Slot and, on a finished Session, is a
 * Correction, so the sheet waits for the server and shows its refusal. The
 * global mutation cache then refetches every read (`lib/queryClient.ts`). */
export function useSwapExercise(sessionId: number) {
  return useMutation({
    mutationFn: ({
      prescribedSetId,
      exerciseId,
      forGood,
    }: {
      prescribedSetId: number;
      exerciseId: number;
      forGood: boolean;
    }) => slotSwapApi.swapExercise(sessionId, prescribedSetId, exerciseId, forGood),
  });
}
