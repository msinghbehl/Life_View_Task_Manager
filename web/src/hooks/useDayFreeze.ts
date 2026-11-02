import { useMutation, useQuery } from '@tanstack/react-query';
import { daysApi } from '../lib/freezeApi';

/**
 * Whether a given day is declared off (ticket 83). Freezing a day changes
 * what is *owed*, so every counter on the page moves -- refreshed by
 * `lib/queryClient.ts`, which invalidates every query after every write.
 */
export function useDayFreeze(day: string) {
  const query = useQuery({
    queryKey: ['day-freeze', day],
    queryFn: () => daysApi.freezeState(day),
  });
  const freeze = useMutation({ mutationFn: () => daysApi.freeze(day) });
  const unfreeze = useMutation({ mutationFn: () => daysApi.unfreeze(day) });
  return { state: query.data, freeze, unfreeze };
}
