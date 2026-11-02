/**
 * Curation: the Unsorted sweep and the Motivation library.
 */
import { api } from './apiClient';

export interface SweepGroup {
  from_area_id: number;
  from_area_name: string;
  to_area_id: number;
  to_area_name: string;
  count: number;
  xp: number;
  items: { id: number; name: string; xp: number }[];
}

export interface SweepPreviewResponse {
  batch_id: string;
  /** Every `xp` below is growth since this date, never a lifetime total
   * (LVTM-0012) — the UI must render it beside the figures. */
  since: string;
  total_items: number;
  total_xp: number;
  groups: SweepGroup[];
}

export const sweepApi = {
  preview: (toAreaId: number) =>
    api.post<SweepPreviewResponse>('/sweep/preview', { to_area_id: toAreaId }),
  /** ⚠️ Opt-IN, per item: `selectedItemIds` are the rows the human
   * actually ticked. Anything absent stays where it is. Replaced a
   * per-group exclusion list — substring matching is noisy enough that a
   * one-tap group accept silently mis-filed correctly-classified data. */
  apply: (batchId: string, selectedItemIds: number[]) =>
    api.post<{ moved: number; xp: number }>('/sweep/apply', {
      batch_id: batchId,
      selected_item_ids: selectedItemIds,
    }),
  undo: (batchId: string) => api.post<{ ok: true }>('/sweep/undo', { batch_id: batchId }),
};

export interface MotivationItem {
  id: number;
  kind: 'quote' | 'clip';
  clip_type?: 'video' | 'voice' | 'photo';
  text?: string;
  caption?: string;
  tags: string[];
  shown_count: number;
  last_shown_on: string | null;
  telegram_message_link?: string;
  retired: boolean;
}

export const motivationApi = {
  list: () => api.get<MotivationItem[]>('/motivation'),
  retire: (id: number) => api.patch<{ ok: true }>(`/motivation/${id}`, { retired: true }),
  edit: (id: number, patch: Partial<Pick<MotivationItem, 'text' | 'caption' | 'tags'>>) =>
    api.patch<{ ok: true }>(`/motivation/${id}`, patch),
};
