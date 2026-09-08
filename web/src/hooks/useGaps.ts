import { useQuery } from '@tanstack/react-query';
import { coachingApi, economyApi, overdueGoalsApi, unclassifiedApi } from '../lib/gapApi';

/** Every hook here targets a documented-but-not-yet-real route (see
 * lib/gapApi.ts). Each fails soft to an empty result rather than
 * throwing, so a page missing this data still renders its designed
 * empty-and-correct shape instead of an unhandled error. */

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


/** The windowed Growth total (ticket 56). Its own endpoint, rather than
 * a number reverse-engineered from a share fraction. */
export function useGrowthTotal(since: string, until: string) {
  return useQuery({
    queryKey: ['gap', 'growth-total', since, until],
    queryFn: () => economyApi.growth(since, until),
  });
}
