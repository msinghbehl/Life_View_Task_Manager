import { useQuery } from '@tanstack/react-query';
import { monthlyApi } from '../lib/monthlyApi';

/** Growth, Lost and Forgone per month, by Area (ticket 124).
 *
 * ⚠️ No `catch`-to-empty fallback, unlike `useLostForgone`: a failed
 * request rendered as a column of zeros would read as a month where
 * nothing happened, which is the opposite of the truth. */
export function useMonthlyBreakdown(since: string, until: string) {
  return useQuery({
    queryKey: ['economy', 'monthly', since, until],
    queryFn: () => monthlyApi.get(since, until),
  });
}
