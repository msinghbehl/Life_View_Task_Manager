import { useQuery } from '@tanstack/react-query';
import type { ScopeParams } from '../lib/apiClient';
import { widgetApi, type FilteredListOpts } from '../lib/widgetApi';

/** One `useQuery` per widget endpoint — server state lives here and only
 * here (this project's own rule: never mirror a fold into a client
 * store). `scopeKey` exists purely so React Query's cache key reflects
 * the scope without JSON.stringify-ing a `Set`. */
const scopeKey = (scope: ScopeParams) => [
  scope.view_id ?? null,
  scope.all_areas ?? false,
  (scope.area_id ?? []).slice().sort(),
];

export function useRemainingGauge(scope: ScopeParams) {
  return useQuery({
    queryKey: ['remaining-gauge', scopeKey(scope)],
    queryFn: () => widgetApi.remainingGauge(scope),
  });
}

export function useStreakPanel(
  scope: ScopeParams,
  entityKind: 'habit' | 'allowance',
  window: 'today' | '30d',
) {
  return useQuery({
    queryKey: ['streak-panel', entityKind, window, scopeKey(scope)],
    queryFn: () => widgetApi.streakPanel(scope, entityKind, window),
  });
}

export function useFilteredList(scope: ScopeParams, opts: FilteredListOpts = {}) {
  return useQuery({
    queryKey: ['filtered-list', opts, scopeKey(scope)],
    queryFn: () => widgetApi.filteredList(scope, opts),
  });
}

export function useQueueCount(scope: ScopeParams) {
  return useQuery({
    queryKey: ['queue-count', scopeKey(scope)],
    queryFn: () => widgetApi.queueCount(scope),
  });
}

export function useGoalProgress(scope: ScopeParams) {
  return useQuery({
    queryKey: ['goal-progress', scopeKey(scope)],
    queryFn: () => widgetApi.goalProgress(scope),
  });
}

export function useMeasureChart(scope: ScopeParams) {
  return useQuery({
    queryKey: ['measure-chart', scopeKey(scope)],
    queryFn: () => widgetApi.measureChart(scope),
  });
}

export function useHeatmap(scope: ScopeParams, since: string, until: string) {
  return useQuery({
    queryKey: ['heatmap', since, until, scopeKey(scope)],
    queryFn: () => widgetApi.heatmap(scope, since, until),
  });
}

export function useProgressionBadge(scope: ScopeParams) {
  return useQuery({
    queryKey: ['progression-badge', scopeKey(scope)],
    queryFn: () => widgetApi.progressionBadge(scope),
  });
}

export function useAreaShare(scope: ScopeParams, since: string, until: string) {
  return useQuery({
    queryKey: ['area-share', since, until, scopeKey(scope)],
    queryFn: () => widgetApi.areaShare(scope, since, until),
    enabled: scope.area_id?.length === 1 && !scope.all_areas,
  });
}
