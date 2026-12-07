import { api } from './apiClient';
import type { PinnableKind, SavedView } from './types';

/** The two real write surfaces phase 6 shipped (api_routes/views.py,
 * api_routes/pinning.py). */
export const viewsApi = {
  list: () => api.get<SavedView[]>('/views'),
  get: (id: number) => api.get<SavedView>(`/views/${id}`),
  create: (name: string, area_ids: number[] | null) =>
    api.post<SavedView>('/views', { name, area_ids }),
  remove: (id: number) => api.delete<void>(`/views/${id}`),
};

export const pinningApi = {
  setPinned: (kind: PinnableKind, id: number, pinned: boolean) =>
    api.patch<{ kind: string; id: number; pinned: boolean }>(`/pinning/${kind}/${id}`, {
      pinned,
    }),
};
