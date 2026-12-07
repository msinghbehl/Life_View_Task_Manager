/**
 * Entries: logging one, reading a day's, voiding one, and a day's nutrition.
 */
import { api } from './apiClient';

/**
 * ⚠️ **This API has TWO amount conventions, and they are not
 * interchangeable.** Both send a `string`, so TypeScript cannot tell them
 * apart and picking the wrong one is silently wrong by a factor of 100 —
 * which is exactly how `$33` was written as `$3,300.00`
 * ([72](../../../updates/shipped/72-bug-a-dollar-entry-was-scaled-twice.md)).
 *
 * | Payload | Send | Server |
 * |---|---|---|
 * | `LogEntryPayload.amount` | the **raw typed text** (`"33"`) | `Unit.parse` scales it (`api_routes/entries.py`) |
 * | `CreateEntityPayload.amount` | the **raw typed text** | `Unit.parse` scales it (`api_routes/entities.py`) |
 * | `SupersedePayload.value` | the **scaled integer** (`"3300"`) | `_parse_scaled_int`, no scaling (`api_routes/versions.py`) |
 * | `CorrectPayload.value` | the **scaled integer** | `_parse_scaled_int`, no scaling |
 *
 * So `parseAmount` belongs on the version payloads and **must not** touch
 * the entry/entity ones, where it is a validator only. Before adding a
 * third amount-carrying route, pick one of these two and say which here —
 * do not invent a third.
 */

export interface LogEntryPayload {
  allowance_ids: number[];
  /** ⚠️ The raw typed decimal (`"33"`), NOT `parseAmount`'s scaled
   * integer — the server scales this one. See the table above. */
  amount: string;
  occurred_on: string;
  note?: string;
}

export const entryApi = {
  log: (payload: LogEntryPayload) => api.post<{ id: number }>('/entries', payload),
};

/** The same row as `EntryRow` below; `entriesEditApi` predates it. */
export type EntryRowOnDay = EntryRow;

export const entriesEditApi = {
  onDay: (day: string) => api.get<EntryRowOnDay[]>(`/entries?on=${day}`),
  /** ⚠️ Void, not delete (LVTM-0002). `Remaining`, the Breach verdict,
   * the Mark and the XP are all folds over the Entry log, so this
   * re-folds every figure it touched immediately, with no repair step. */
  void: (entryId: number) => api.delete<void>(`/entries/${entryId}`),
};

/** One (Entry, Allowance) pair as `GET /entries?on=` returns it — an
 * Entry counting against two Allowances appears twice. */
export interface EntryRow {
  id: number;
  amount: number;
  unit: string;
  note: string | null;
  created_at: string;
  allowance_id: number;
  allowance_name: string;
}

/** One food eaten on a day, with its quantity and summed totals. */
export interface NutritionRow {
  food: string;
  quantity: number;
  calories: number;
  protein_g: number;
}

export const entriesApi = {
  listOn: (on: string) => api.get<EntryRow[]>(`/entries?on=${on}`),
  nutritionOn: (on: string) => api.get<NutritionRow[]>(`/entries/nutrition?on=${on}`),
};
