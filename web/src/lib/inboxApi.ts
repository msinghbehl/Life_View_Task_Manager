/**
 * The Inbox: held `Unclassified` captures and what to do with them.
 */
import { api } from './apiClient';

/** `Unclassified` (CONTEXT.md's own term — raw captured text held after
 * classification failed twice), served by `api_routes/inbox.py`. */
export interface UnclassifiedRow {
  id: number;
  raw_text: string;
  captured_at: string;
}

export const unclassifiedApi = {
  list: () => api.get<UnclassifiedRow[]>('/unclassified'),
  /** ⚠️ 501s on the API process — re-classification needs an OpenRouter
   * call only `bot.py` makes. Reachable as `/retry <id>` in Telegram
   * instead; the Inbox offers Keep/Dismiss, which need no model. */
  retry: (id: number) => api.post<{ ok: true }>(`/unclassified/${id}/retry`),
  keep: (id: number, body: { kind: string; body: string; area_id: number | null }) =>
    api.post<{ ok: true; item_id: number }>(`/unclassified/${id}/keep`, body),
  dismiss: (id: number) => api.post<{ ok: true }>(`/unclassified/${id}/dismiss`),
};
