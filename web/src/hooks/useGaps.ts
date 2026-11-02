import { useQuery } from '@tanstack/react-query';
import { coachingApi, economyApi } from '../lib/economyApi';
import { overdueGoalsApi } from '../lib/goalsApi';
import { unclassifiedApi } from '../lib/inboxApi';

/** Hooks for the reads ticket 28 built before their routes existed. The
 * name is historical; every route is real now. Each fails soft to an
 * empty result rather than throwing, so a page missing this data still
 * renders its designed empty-and-correct shape instead of an unhandled
 * error. */

export function useUnclassified() {
  return useQuery({
    queryKey: ['gap', 'unclassified'],
    queryFn: async () => {
      try {
        return await unclassifiedApi.list();
      } catch {
        return [];
      }
    },
  });
}

export function useOverdueGoals() {
  return useQuery({
    queryKey: ['gap', 'overdue-goals'],
    queryFn: async () => {
      try {
        return await overdueGoalsApi.list();
      } catch {
        return [];
      }
    },
  });
}

export function useCoachingArchive() {
  return useQuery({
    queryKey: ['gap', 'coaching-notes'],
    queryFn: async () => {
      try {
        return await coachingApi.archive();
      } catch {
        return [];
      }
    },
  });
}

export function useLostForgone(since: string, until: string) {
  return useQuery({
    queryKey: ['gap', 'lost-forgone', since, until],
    queryFn: async () => {
      try {
        return await economyApi.lostForgone(since, until);
      } catch {
        return { since, until, lost_xp: 0, forgone_xp: 0 };
      }
    },
  });
}


/** What produced the Forgone figure (ticket 76).
 *
 * ⚠️ Fetched only when the card is actually expanded (`enabled`), not on
 * every Growth render: the fold walks every Habit, Allowance, Goal and
 * Task, and `Growth` already pays for that walk three times over. The
 * breakdown is a question the user asks, not part of the page's resting
 * state.
 *
 * ⚠️ No `catch`-to-empty fallback here, unlike `useLostForgone`. An empty
 * list means "nothing was forgone", which is the opposite of what a
 * failed request means — and this panel exists precisely because a
 * confident-looking zero is what sent the user looking in the first
 * place. */
export function useForgoneDetail(since: string, until: string, enabled: boolean) {
  return useQuery({
    queryKey: ['gap', 'forgone-detail', since, until],
    queryFn: () => economyApi.forgoneDetail(since, until),
    enabled,
  });
}

/** The windowed Growth total (ticket 56). Its own endpoint, rather than
 * a number reverse-engineered from a share fraction. */
export function useGrowthTotal(since: string, until: string) {
  return useQuery({
    queryKey: ['gap', 'growth-total', since, until],
    queryFn: () => economyApi.growth(since, until),
  });
}
