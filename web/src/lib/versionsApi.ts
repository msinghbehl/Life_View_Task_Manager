/**
 * Supersede and Correct a Habit's or Allowance's versioned field
 * (LVTM-0024/0025). Their amounts are already scaled; see `entriesApi.ts`.
 */
import { api } from './apiClient';

export interface SupersedePayload {
  field: 'bound' | 'schedule';
  /** ⚠️ Already-scaled (`parseAmount`'s output) — the server does NOT
   * scale this one. Opposite of `LogEntryPayload.amount`. */
  value: string;
}

export interface CorrectPayload {
  version_id: number;
  /** ⚠️ Already-scaled, as `SupersedePayload.value`. */
  value: string;
}

export const versionApi = {
  supersede: (entityKind: 'habit' | 'allowance', entityId: number, payload: SupersedePayload) =>
    api.post<{ effective_from: string }>(
      `/${entityKind}s/${entityId}/versions`,
      payload,
    ),
  correct: (entityKind: 'habit' | 'allowance', entityId: number, payload: CorrectPayload) =>
    api.patch<{ ok: true }>(`/${entityKind}s/${entityId}/versions/${payload.version_id}`, payload),
  history: (entityKind: 'habit' | 'allowance', entityId: number) =>
    api.get<{ id: number; effective_from: string; value: string; current: boolean }[]>(
      `/${entityKind}s/${entityId}/versions`,
    ),
};
