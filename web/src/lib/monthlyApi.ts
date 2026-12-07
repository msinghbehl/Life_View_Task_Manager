import { api } from './apiClient';

/** One Area's figures for one month (ticket 124). `lost_xp` is
 * non-positive, matching `/economy/lost-forgone`. */
export interface AreaMonth {
  area_id: number;
  label: string;
  growth_xp: number;
  lost_xp: number;
  forgone_xp: number;
}

/** One calendar month, clipped to the requested window. Its Area cells
 * sum exactly to its own three figures — the server apportions them. */
export interface MonthBreakdown {
  month: string;
  since: string;
  until: string;
  partial: boolean;
  growth_xp: number;
  lost_xp: number;
  forgone_xp: number;
  areas: AreaMonth[];
}

/** ⚠️ No total across months, by design: a sum of every month since
 * launch is a lifetime total by another name (LVTM-0012). */
export interface MonthlyBreakdown {
  since: string;
  until: string;
  months: MonthBreakdown[];
}

export const monthlyApi = {
  get: (since: string, until: string) =>
    api.get<MonthlyBreakdown>(`/economy/monthly?since=${since}&until=${until}`),
};
