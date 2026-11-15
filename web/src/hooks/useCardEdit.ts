import { useMutation, useQuery } from '@tanstack/react-query';
import { cardEditApi, type Prescription, type SlotEdit } from '../lib/cardEditApi';

/** The Card editor's one read (ticket 153): every live Slot as it next opens. */
export function useProgramNext(programId: number | undefined) {
  return useQuery({
    queryKey: ['training', 'program-next', programId ?? -1],
    queryFn: () => cardEditApi.programNext(programId as number),
    enabled: programId != null,
  });
}

/** None optimistic: each write re-seeds a Slot or is refused with a reason
 * the sheet shows (a 409 for a second Slot of one exercise, or a Card's last
 * one). The global mutation cache then refetches every read
 * (`lib/queryClient.ts`), this page's included. */
export function useEditSlot() {
  return useMutation({
    mutationFn: ({ slotId, body }: { slotId: number; body: SlotEdit }) => cardEditApi.editSlot(slotId, body),
  });
}

export function useAddSlot() {
  return useMutation({
    mutationFn: ({ cardId, body }: { cardId: number; body: Prescription & { exercise_id: number } }) =>
      cardEditApi.addSlot(cardId, body),
  });
}

export function useRemoveSlot() {
  return useMutation({ mutationFn: (slotId: number) => cardEditApi.removeSlot(slotId) });
}

export function useReorderSlots() {
  return useMutation({
    mutationFn: ({ cardId, slotIds }: { cardId: number; slotIds: number[] }) =>
      cardEditApi.reorderSlots(cardId, slotIds),
  });
}
