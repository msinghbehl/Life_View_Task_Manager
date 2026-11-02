/**
 * Growth's windowed economy reads (Lost, Forgone, Growth) and the
 * coaching-note archive. Every figure carries its window (LVTM-0012).
 */
import { api } from './apiClient';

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
 * Served by `api_routes/economy.py`.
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
