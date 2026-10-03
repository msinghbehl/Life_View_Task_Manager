import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { blockReviewApi } from '../lib/blockReviewApi';

function blockReviewKey(programId: number) {
  return ['training', 'block-review', programId] as const;
}

/** `GET /programs/{id}/block-review` -- a pure read (see
 * `blockReviewApi.ts`'s own docstring), so a plain query with no
 * optimistic shape is the right fit, matching `useProgramDetail`'s own
 * convention. Disabled with no `programId`, matching every other
 * training hook's "never fire with a missing id" guard. */
export function useBlockReviewStatus(programId: number | undefined) {
  return useQuery({
    queryKey: blockReviewKey(programId ?? -1),
    queryFn: () => blockReviewApi.get(programId as number),
    enabled: programId != null,
    staleTime: 30_000,
  });
}

/** Not optimistic -- generating is a real model call server-side with
 * real latency, so the UI shows its own pending state rather than
 * pretending a note already exists. */
export function useGenerateBlockReview(programId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => blockReviewApi.generate(programId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: blockReviewKey(programId) }),
  });
}

/** Applies the confirmed, per-Slot-selected diff. Invalidates both the
 * Block Review status (its own `note`/`gate` may now point at a fresh,
 * not-yet-due Block) and the Program detail (`useProgramDetail`'s own
 * query key -- the Slots this just wrote live there). */
export function useApplyBlockReview(programId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (selectedSlotIds: number[]) =>
      blockReviewApi.apply(programId, true, selectedSlotIds),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: blockReviewKey(programId) });
      queryClient.invalidateQueries({ queryKey: ['training', 'program-detail', programId] });
    },
  });
}
