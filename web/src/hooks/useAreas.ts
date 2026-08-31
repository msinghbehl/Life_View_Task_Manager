import { useQuery } from '@tanstack/react-query';
import { areasApi, FALLBACK_SEED_AREAS } from '../lib/gapApi';
import type { AreaRow } from '../lib/types';

/** GET /areas is a documented gap (see lib/gapApi.ts) — falls back to the
 * seed list from CONTEXT.md only so names render instead of bare ids.
 * Never treat `FALLBACK_SEED_AREAS` as authoritative: Areas are
 * extensible data, not a code enum (LVTM-0003). */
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
