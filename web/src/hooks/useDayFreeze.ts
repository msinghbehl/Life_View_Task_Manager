import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { daysApi } from '../lib/gapApi';

/**
 * Whether a given day is declared off (ticket 83).
 *
 * ⚠️ Invalidating `filtered-list`/`streak-panel`/`remaining-gauge` is not
 * optional here: freezing a day changes what is *owed*, so every counter
 * on the page moves. Leaving them stale would repeat ticket 73, where a
 * write landed and the page kept showing the old answer.
 */
export function useDayFreeze(day: string) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ['day-freeze', day],
    queryFn: () => daysApi.freezeState(day),
  });

  const refreshEverythingTheFreezeMoves = () => {
    queryClient.invalidateQueries({ queryKey: ['day-freeze', day] });
    queryClient.invalidateQueries({ queryKey: ['filtered-list'] });
    queryClient.invalidateQueries({ queryKey: ['streak-panel'] });
    queryClient.invalidateQueries({ queryKey: ['remaining-gauge'] });
    queryClient.invalidateQueries({ queryKey: ['heatmap'] });
    queryClient.invalidateQueries({ queryKey: ['gap'] });
  };

  const freeze = useMutation({
    mutationFn: () => daysApi.freeze(day),
    onSuccess: refreshEverythingTheFreezeMoves,
  });
  const unfreeze = useMutation({
    mutationFn: () => daysApi.unfreeze(day),
    onSuccess: refreshEverythingTheFreezeMoves,
  });

  return { state: query.data, freeze, unfreeze };
}
