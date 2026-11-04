/**
 * Linking a Habit, Allowance or Task to a Goal (LVTM-0009: the web configures;
 * LVTM-0019: a Goal absorbs what serves it). Links cross Areas freely.
 *
 * ⚠️ Nothing here refreshes a screen: `lib/queryClient.ts` invalidates
 * every query after any mutation, so a saved link shows in the Goal block
 * and leaves the loose lists without a hand-listed key.
 */
import { api } from './apiClient';

export type LinkableKind = 'habit' | 'allowance' | 'task';

export const goalLinksApi = {
  link: (goalId: number, kind: LinkableKind, entityId: number) =>
    api.post<{ link_id: number }>(`/goals/${goalId}/links`, {
      entity_kind: kind,
      entity_id: entityId,
    }),
  unlink: (goalId: number, kind: LinkableKind, entityId: number) =>
    api.delete<{ unlinked: true }>(`/goals/${goalId}/links/${kind}/${entityId}`),
};
