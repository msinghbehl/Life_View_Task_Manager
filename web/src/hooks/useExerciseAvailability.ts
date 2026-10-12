import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { trainingApi, type UnavailableExercise } from '../lib/trainingApi';

const UNAVAILABLE_KEY = ['training', 'unavailable-exercises'] as const;

/** The exercises flagged "not available at my gym" (ticket 123). Feeds both
 * `/train`'s ⊘ pressed state and the Fitness Area page's quiet list. */
export function useUnavailableExercises() {
  return useQuery({
    queryKey: UNAVAILABLE_KEY,
    queryFn: () => trainingApi.unavailableExercises(),
    staleTime: 30_000,
  });
}

/** The per-exercise `⊘` tap. Optimistic like `useSetEquipmentAvailable`:
 * the pressed state moves on tap and rolls back visibly on a refusal
 * (including the server's 400 for a no-op double-fire). `name`/`equipment`
 * ride along only so the optimistic row has something to show. */
export function useSetExerciseUnavailable() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ exerciseId, unavailable }: {
      exerciseId: number; unavailable: boolean; name: string; equipment: string | null;
    }) => trainingApi.setExerciseUnavailable(exerciseId, unavailable),
    onMutate: async ({ exerciseId, unavailable, name, equipment }) => {
      await queryClient.cancelQueries({ queryKey: UNAVAILABLE_KEY });
      const previous = queryClient.getQueryData<UnavailableExercise[]>(UNAVAILABLE_KEY);
      queryClient.setQueryData<UnavailableExercise[]>(UNAVAILABLE_KEY, (rows) => {
        const rest = (rows ?? []).filter((r) => r.exercise_id !== exerciseId);
        return unavailable
          ? [...rest, { exercise_id: exerciseId, name, equipment, noted_on: '', note: null }]
          : rest;
      });
      return { previous };
    },
    onError: (_err, _vars, context) => {
      if (context?.previous) queryClient.setQueryData(UNAVAILABLE_KEY, context.previous);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: UNAVAILABLE_KEY }),
  });
}
