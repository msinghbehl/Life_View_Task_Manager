import { useQuery } from '@tanstack/react-query';
import { areasApi, FALLBACK_SEED_AREAS } from '../lib/areasApi';
import type { AreaRow } from '../lib/types';
import type { AreaSummary } from '../lib/areaSummaryTypes';

/** Falls back to the seed list from CONTEXT.md only if GET /areas is
 * ever unreachable, so names render instead of bare ids. Never treat
 * `FALLBACK_SEED_AREAS` as authoritative: Areas are extensible data,
 * not a code enum (LVTM-0003). */
export function useAreas() {
  return useQuery<AreaRow[]>({
    queryKey: ['areas'],
    queryFn: async () => {
      try {
        return await areasApi.list();
      } catch {
        return FALLBACK_SEED_AREAS;
      }
    },
    staleTime: Infinity,
  });
}

export function useAreaName(areaId: number | null | undefined): string {
  const { data } = useAreas();
  if (areaId == null) return '';
  return data?.find((a) => a.id === areaId)?.name ?? `Area ${areaId}`;
}

/** The hub's per-Area summaries. ⚠️ A separate query from `useAreas`: the
 * list is `staleTime: Infinity` (names rarely change), whereas these are
 * folds that move with every write, and the global invalidation after a
 * mutation refreshes them. */
export function useAreaSummaries() {
  return useQuery<AreaSummary[]>({
    queryKey: ['areas-summary'],
    queryFn: async () => (await areasApi.summary()).items,
  });
}
