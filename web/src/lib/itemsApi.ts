/**
 * Completing and removing an Item.
 */
import { api } from './apiClient';

export const itemsApi = {
  /** ⚠️ A completion is an **event**, so it is a POST to its own path
   * rather than a status field — `PATCH item.status` is refused on
   * purpose (`api_routes/edit.py`). */
  complete: (id: number) => api.post<{ ok: true }>(`/items/${id}/complete`),
  /** ⚠️ Soft-delete (LVTM-0002) — the row survives with `deleted_at` set
   * and leaves the `_live` views every read goes through. Accepts any
   * kind: it is the action that *replaces* completion for an Idea or a
   * Note, which can never reach `Done` (ticket 75). Returns 204, so
   * there is no body to read. */
  remove: (id: number) => api.delete<void>(`/items/${id}`),
};
