import { api, buildQuery, type ScopeParams } from './apiClient';
import type {
  AreaShareResponse,
  GoalProgressItem,
  HeatmapDay,
  ItemRow,
  ListEnvelope,
  MeasureChartItem,
  ProgressionBadgeResponse,
  QueueCountResponse,
  RemainingGaugeItem,
  StreakPanelItem,
} from './types';

/** The nine fixed phase-6 widget endpoints (ticket 27) — one function per
 * route, each a thin, typed wrapper. No client-side re-derivation of
 * anything folded server-side (this project's own rule: never mirror a
 * fold into a client store). */

/** ⚠️ Review-fix note: these were plain `string` before, which let
 * `DueTodaySection`/`OpenLoopsSection` ship `sort: 'due_date'`/
 * `'created_at'` and `status: 'open'` (lowercase) -- none of which the
 * real server (`api_routes/widgets/lists.py`'s `_VALID_STATUSES`/
 * `_VALID_SORTS`) accepts, so both sections 400'd against a real
 * backend while every test passed against an msw mock that never
 * validated the query string. Literal unions matching the server's
 * exact accepted values make that exact bug class a compile error
 * instead of a silent runtime 400. */
export type FilteredListStatus = 'Open' | 'Done' | 'Promoted' | 'Deleted' | 'all';
export type FilteredListWindow = 'today' | 'dateless' | 'all';
export type FilteredListSort = 'urgency' | 'created';
export interface FilteredListOpts {
  status?: FilteredListStatus;
  window?: FilteredListWindow;
  sort?: FilteredListSort;
}

export const widgetApi = {
  /** ⚠️ `asOf` (ticket 104) reports on a PAST day. It is the day being
   * looked at, never "how far history has run" — the server keeps those
   * two apart and the client must not collapse them by, say, passing a
   * cached "today". Omit it entirely for the live page. */
  remainingGauge: (scope: ScopeParams, asOf?: string) =>
    api.get<ListEnvelope<RemainingGaugeItem>>(
      `/widgets/remaining-gauge${buildQuery(asOf ? { as_of: asOf } : {}, scope)}`,
    ),

  streakPanel: (
    scope: ScopeParams,
    entityKind: 'habit' | 'allowance',
    window: 'today' | '30d',
    asOf?: string,
  ) =>
    api.get<ListEnvelope<StreakPanelItem>>(
      `/widgets/streak-panel${buildQuery(
        { entity_kind: entityKind, window, ...(asOf ? { as_of: asOf } : {}) },
        scope,
      )}`,
    ),

  filteredList: (scope: ScopeParams, opts: FilteredListOpts = {}, asOf?: string) =>
    api.get<ListEnvelope<ItemRow>>(
      `/widgets/filtered-list${buildQuery({ ...opts, ...(asOf ? { as_of: asOf } : {}) }, scope)}`,
    ),

  queueCount: (scope: ScopeParams) =>
    api.get<QueueCountResponse>(`/widgets/queue-count${buildQuery({}, scope)}`),

  goalProgress: (scope: ScopeParams) =>
    api.get<ListEnvelope<GoalProgressItem>>(`/widgets/goal-progress${buildQuery({}, scope)}`),

  measureChart: (scope: ScopeParams) =>
    api.get<ListEnvelope<MeasureChartItem>>(`/widgets/measure-chart${buildQuery({}, scope)}`),

  heatmap: (scope: ScopeParams, since: string, until: string) =>
    api.get<ListEnvelope<HeatmapDay>>(`/widgets/heatmap${buildQuery({ since, until }, scope)}`),

  progressionBadge: (scope: ScopeParams) =>
    api.get<ProgressionBadgeResponse>(`/widgets/progression-badge${buildQuery({}, scope)}`),

  areaShare: (scope: ScopeParams, since: string, until: string) =>
    api.get<AreaShareResponse>(`/widgets/area-share${buildQuery({ since, until }, scope)}`),
};
