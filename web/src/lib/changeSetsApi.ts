/**
 * A pending Change set (ticket 167), served by `api_routes/change_sets.py`.
 *
 * ⚠️ There is deliberately no `approve` here, and the server has no route for
 * one (LVTM-0042). The screen asks; the Telegram ✅ approves.
 */
import { api } from './apiClient';

export type ReasonSource = 'log' | 'chat' | 'standing_fact';

/** A Standing fact (ticket 169): kept with the quote and the date it came
 * from, so its age shows wherever it is cited. */
export interface StandingFact {
  id: number;
  statement: string;
  quote: string;
  said_on: string;
}

export interface ChangeSetLine {
  position: number;
  kind: string;
  reason: string;
  reason_source: ReasonSource;
  selected: boolean;
  shown_impact: string;
  /** A Correction or Backfill: it changes days already closed (ticket 171). */
  rewrites_history: boolean;
  /** The Standing fact a `standing_fact` reason cites, else `null`. */
  cited_fact: StandingFact | null;
}

export interface PendingChangeSet {
  id: number;
  summary: string;
  created_at: string;
  lines: ChangeSetLine[];
  /** An unanswered request whose fingerprint matches this exact selection. */
  approval_requested: boolean;
}

/** A Goal lifecycle event nobody has asked the agent about yet (ticket 170). */
export interface Reshape {
  goal_id: number;
  goal_name: string;
  event: 'created' | 'achieved' | 'missed' | 'extended';
  event_date: string;
  question: string;
}

export const changeSetsApi = {
  pending: () => api.get<PendingChangeSet | null>('/change-sets/pending'),
  standingFacts: () => api.get<StandingFact[]>('/change-sets/standing-facts'),
  reshapes: () => api.get<Reshape[]>('/change-sets/reshapes'),
  select: (setId: number, position: number, selected: boolean) =>
    api.put<PendingChangeSet>(`/change-sets/${setId}/lines/${position}/selected`, { selected }),
  requestApproval: (setId: number) =>
    api.post<{ request_id: number }>(`/change-sets/${setId}/approval-request`),
  discard: (setId: number) => api.post<{ ok: true }>(`/change-sets/${setId}/discard`),
};
