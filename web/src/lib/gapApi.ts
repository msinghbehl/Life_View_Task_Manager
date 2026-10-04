/**
 * Most calls in this file target a route that does **not** exist in
 * phase 6's shipped API (`api_routes/`). Ticket 28 (this phase) asked the
 * UI to be built for these surfaces regardless — logging Entries,
 * superseding/correcting Versions, backfilling, sweeping and curating
 * Motivation, and reading the coaching-note archive — so most of the
 * routes below remain a documented, sensibly-named contract for a
 * future backend phase to implement, not a guess baked into
 * `core`/`api_routes`.
 *
 * `GET /areas` and `POST /entities` (`areasApi`, `entityApi` below) are
 * the two exceptions — both now exist, in `api_routes/areas.py` and
 * `api_routes/entities.py`.
 *
 * Naming follows the REST style already used by `api_routes/views.py`
 * and `api_routes/pinning.py` (plural nouns, `PATCH` for partial writes,
 * a nested `/versions` sub-resource for supersede/correct mirroring the
 * "version-history strip" vocabulary in CONTEXT.md).
 *
 * See this phase's final report for the full list and why each remaining
 * one is a gap rather than an oversight.
 */
import { api } from './apiClient';
import type { AreaRow } from './types';

export const areasApi = {
  list: () => api.get<AreaRow[]>('/areas'),
};

/** The seed Areas CONTEXT.md documents as shipping by default. Used only
 * if GET /areas ever 404s (e.g. an older API build), so the UI has *a*
 * name to show instead of a bare id — never asserted as authoritative,
 * and never written back anywhere. */
export const FALLBACK_SEED_AREAS: AreaRow[] = [
  { id: 1, name: 'Fitness', pinned: false },
  { id: 2, name: 'Financial', pinned: false },
  { id: 3, name: 'Work', pinned: false },
  { id: 4, name: 'Career', pinned: false },
  { id: 5, name: 'Personal', pinned: false },
  { id: 6, name: 'Leisure', pinned: false },
];

export type EntityKindForCreate = 'habit' | 'goal' | 'task' | 'allowance';

export interface CreateEntityPayload {
  from_item_id?: number;
  kind: EntityKindForCreate;
  name: string;
  area_id: number;
  notes?: string;
  /** Permanent-after-creation fields (CONTEXT.md "Version"/"Archive") —
   * this form is the only place they are ever set. */
  direction?: 'cap' | 'floor';
  schedule_kind?: 'weekday_set' | 'n_per_week';
  weekdays?: number[];
  n_per_week?: number;
  period?: 'day' | 'week' | 'month';
  amount?: string;
  unit?: string;
}

export const entityApi = {
  create: (payload: CreateEntityPayload) => api.post<{ id: number }>('/entities', payload),
};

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

export interface BackfillPayload {
  occurred_on: string;
  note?: string;
}

export const backfillApi = {
  habitCompletion: (habitId: number, payload: BackfillPayload) =>
    api.post<{ id: number }>(`/habits/${habitId}/completions`, payload),
};

export const habitsApi = {
  /** Tick a Habit for a day. ⚠️ The same call serves today's ordinary
   * completion and a past day's Backfill — `core` treats both identically
   * and neither can lower a high-water mark. */
  complete: (habitId: number, day: string) =>
    api.post<{ id: number }>(`/habits/${habitId}/completions`, { occurred_on: day }),
  /** Un-tick it. ⚠️ NOT the inverse: this is a Correction ("that never
   * happened") and *may lower* `best_streak`, where completing never can
   * (LVTM-0027). Un-ticking a mis-tap has to be able to take the streak
   * back, or the stored peak becomes a record of mis-taps. */
  uncomplete: (habitId: number, day: string) =>
    api.delete<void>(`/habits/${habitId}/completions/${day}`),
};

export interface FreezePayload {
  day: string;
  until?: string;
  reason?: string;
}

export interface PauseMonth {
  month: string;
  days: number;
  reasons: string[];
}

export interface PauseHistory {
  frozen_days: number;
  window_days: number;
  reasons: string[];
  /** Days frozen in the current calendar month, and the last six months
   * oldest-first including the empty ones (ticket 117) — a trend with
   * the zeroes stripped out is a list of bad months, not a trend. */
  this_month: number;
  months: PauseMonth[];
}

/**
 * Freezing ONE commitment for a day (ticket 98).
 *
 * ⚠️ The server refuses a day before today, and that refusal — not the
 * `reason` field — is what stops this becoming a save-from-slip-up
 * button. A freeze of a still-winnable day is a prediction; one taken
 * after the day closed is a Correction (LVTM-0025) and belongs on its
 * own surface. The UI must never re-derive that rule locally; it asks
 * and renders what comes back.
 */
export const pauseApi = {
  freezeHabit: (habitId: number, payload: FreezePayload) =>
    api.post<{ id: number; frozen: true }>(`/habits/${habitId}/pause`, payload),
  unfreezeHabit: (habitId: number, pauseId: number) =>
    api.delete<void>(`/habits/${habitId}/pause/${pauseId}`),
  freezeAllowance: (allowanceId: number, payload: FreezePayload) =>
    api.post<{ id: number; frozen: true }>(`/allowances/${allowanceId}/pause`, payload),
  unfreezeAllowance: (allowanceId: number, pauseId: number) =>
    api.delete<void>(`/allowances/${allowanceId}/pause/${pauseId}`),
  history: (kind: 'habit' | 'allowance', id: number, days = 30) =>
    api.get<PauseHistory>(`/${kind}/${id}/pause-history?days=${days}`),
};

export interface EntryRowOnDay {
  id: number;
  amount: number;
  unit: string;
  note: string | null;
  created_at: string;
  allowance_id: number;
  allowance_name: string;
}

export const entriesEditApi = {
  onDay: (day: string) => api.get<EntryRowOnDay[]>(`/entries?on=${day}`),
  /** ⚠️ Void, not delete (LVTM-0002). `Remaining`, the Breach verdict,
   * the Mark and the XP are all folds over the Entry log, so this
   * re-folds every figure it touched immediately, with no repair step. */
  void: (entryId: number) => api.delete<void>(`/entries/${entryId}`),
};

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

/** `Unclassified` (CONTEXT.md's own term — raw captured text held after
 * classification failed twice) has **no `core`/`api_routes` module at
 * all** yet, unlike `Unsorted` (`core.items.count_unsorted_items`, wired
 * to `QueueCount`). The Alert zone (LVTM-0021) and `/inbox` both need it
 * regardless, so it is modelled here against a documented, not-yet-real
 * route rather than left out. */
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

/**
 * `GoalStatus` in `core/goals.py` is only `active | achieved | missed` —
 * there is no `overdue` value, and slip-count/days-overdue (needed for
 * the Alert zone's "slips-exhausted-first, then longest-overdue" order,
 * LVTM-0021) are not fields any of the nine widgets return. Modelled
 * here as its own documented gap rather than mis-deriving "overdue" from
 * `GoalProgress`'s `status` field, which cannot represent it.
 */
export interface OverdueGoalRow {
  goal_id: number;
  name: string;
  area_id: number;
  days_overdue: number;
  slips_exhausted: boolean;
}

export const overdueGoalsApi = {
  list: () => api.get<OverdueGoalRow[]>('/goals/overdue'),
};

export interface CoachingNote {
  id: number;
  period_key: string;
  body: string;
  created_at: string;
  current: boolean;
}

export const coachingApi = {
  archive: () => api.get<CoachingNote[]>('/coaching-notes'),
};

/**
 * Growth's "Lost / Forgone side by side" row (ticket 28 story 13) needs
 * two windowed totals neither of the nine phase-6 widgets returns —
 * `RemainingGauge`/`StreakPanel`/`GoalProgress` describe current state,
 * not a windowed economic summary, and none of the nine separates a
 * **Lost** figure (LVTM-0014's realized loss from destroyed accumulated
 * state) from a **Forgone** one (LVTM-0013's pre-commitment counterfactual).
 * Modelled here as a read-side gap alongside the others already in this
 * file, distinct from the write-mutation gaps `apiClient.ts` documents.
 */
export interface LostForgoneSummary {
  since: string;
  until: string;
  lost_xp: number;
  forgone_xp: number;
}

export interface ForgoneRow {
  entity_kind: 'habit' | 'allowance' | 'goal' | 'task';
  entity_id: number;
  name: string;
  area_id: number | null;
  on: string;
  xp: number;
  /** How many priced slots this row groups — an `n_per_week` Habit that
   * missed 3 emits three units for one period, and three identical rows
   * would read as three separate failures. */
  units: number;
  period_start: string | null;
  period_end: string | null;
  headline: string;
  /** Present only when something non-obvious decided the verdict — today
   * that means a bound that changed mid-period, so the period was judged
   * against a day-weighted blend rather than the latest value. */
  note: string | null;
}

export interface ForgoneDetail {
  since: string;
  until: string;
  forgone_xp: number;
  items: ForgoneRow[];
}

export interface DayFreeze {
  day: string;
  frozen: boolean;
  reason: string | null;
  /** ⚠️ Whether this day may still be frozen or un-frozen — a past day
   * may not, because that would rewrite a settled verdict. Comes from the
   * server so the UI never keeps its own copy of the rule. */
  can_change: boolean;
}

export const daysApi = {
  freezeState: (day: string) => api.get<DayFreeze>(`/days/${day}/freeze`),
  freeze: (day: string, reason?: string) =>
    api.post<{ id: number }>(`/days/${day}/freeze`, reason ? { reason } : {}),
  unfreeze: (day: string) => api.delete<void>(`/days/${day}/freeze`),
};

export const economyApi = {
  lostForgone: (since: string, until: string) =>
    api.get<LostForgoneSummary>(`/economy/lost-forgone?since=${since}&until=${until}`),
  /** ⚠️ The windowed Growth total, which previously had no endpoint at
   * all — the page inferred it from `area-share`'s reduced fraction and
   * printed 3 where the real figure was 120. */
  growth: (since: string, until: string) =>
    api.get<{ since: string; until: string; growth_xp: number }>(
      `/economy/growth?since=${since}&until=${until}`,
    ),
  /** ⚠️ What produced the Forgone figure (ticket 76). The figure alone
   * named no entity, no day and no reason, so it could be read but not
   * acted on — and acting on it is the only thing Forgone is for. */
  forgoneDetail: (since: string, until: string) =>
    api.get<ForgoneDetail>(`/economy/forgone-detail?since=${since}&until=${until}`),
};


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
