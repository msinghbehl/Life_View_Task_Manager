import { useMutation, useQuery } from '@tanstack/react-query';
import { changeSetsApi } from '../lib/changeSetsApi';

/** The one pending Change set, or `null`. */
export function usePendingChangeSet() {
  return useQuery({ queryKey: ['change-sets', 'pending'], queryFn: changeSetsApi.pending });
}

/** The live Standing facts, read-only (ticket 169). */
export function useStandingFacts() {
  return useQuery({ queryKey: ['change-sets', 'standing-facts'], queryFn: changeSetsApi.standingFacts });
}

/** Open Re-shapes, pushed or not (ticket 170). */
export function useReshapes() {
  return useQuery({ queryKey: ['change-sets', 'reshapes'], queryFn: changeSetsApi.reshapes });
}

/** Each write re-reads the pending set through `lib/queryClient.ts`, which
 * refreshes every query after every write. */
export function useChangeSetActions(setId: number) {
  return {
    select: useMutation({
      mutationFn: (v: { position: number; selected: boolean }) =>
        changeSetsApi.select(setId, v.position, v.selected),
    }),
    requestApproval: useMutation({ mutationFn: () => changeSetsApi.requestApproval(setId) }),
    discard: useMutation({ mutationFn: () => changeSetsApi.discard(setId) }),
  };
}
