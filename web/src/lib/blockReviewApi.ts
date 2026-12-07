/**
 * Typed wrappers over ticket 113's Block Review HTTP surface
 * (`api_routes/training_block_review.py`) -- split out of `trainingApi
 * .ts` rather than grown into it, matching this project's own "many
 * small files" convention (`trainingApi.ts` is already near its own
 * ~300-line budget).
 *
 * ⚠️ `GET /programs/{id}/block-review` never generates anything -- it is
 * a pure read, safe to poll/refetch freely. Only `generate`/`apply`
 * write (`apply` is the one path that can touch a Slot, and only
 * behind `confirmed: true`).
 */
import { api } from './apiClient';

export interface BlockReviewBlock {
  id: number;
  started_on: string;
  ended_on: string | null;
}

export interface BlockReviewGate {
  ok: boolean;
  shortfalls: string[];
  message: string | null;
}

export interface BlockReviewNote {
  id: number;
  body: string;
  created_at: string;
}

export interface BlockReviewStatus {
  program_id: number;
  block: BlockReviewBlock;
  due: boolean;
  gate: BlockReviewGate;
  note: BlockReviewNote | null;
}

/** One live Slot's mechanical, fold-only proposed change
 * (`core.training.block_review_diff.build_program_diff`'s own shape). A `"hold"`
 * Slot never appears here at all -- there is nothing to diff. */
export interface BlockReviewDiffEntry {
  slot_id: number;
  card_id: number;
  card_name: string;
  exercise_id: number;
  exercise_name: string;
  /** A hold (ticket 155): the summary's range is already worded in seconds. */
  timed: boolean;
  status: 'progress' | 'needs_increment';
  applicable: boolean;
  current: { load: number; rep_lo: number; rep_hi: number };
  next: { load: number | null; rep_lo: number; rep_hi: number };
  summary: string;
}

export interface BlockReviewGenerateResult {
  status: 'not_due' | 'refused' | 'generated';
  block_id: number | null;
  shortfalls: string[];
  message: string | null;
  note: string | null;
  diff: BlockReviewDiffEntry[];
}

export interface BlockReviewApplyResult {
  ok: true;
  written: number;
}

export const blockReviewApi = {
  get: (programId: number) =>
    api.get<BlockReviewStatus>(`/programs/${programId}/block-review`),
  generate: (programId: number) =>
    api.post<BlockReviewGenerateResult>(`/programs/${programId}/block-review/generate`),
  /** `selectedSlotIds` is opt-IN per Slot (mirroring `sweepApi.apply`'s
   * own `selectedItemIds`) -- an empty array is "reviewed, approved
   * nothing", a legitimate outcome, not an error. `confirmed` must be
   * `true` or the server refuses with a 400. */
  apply: (programId: number, confirmed: boolean, selectedSlotIds: number[]) =>
    api.post<BlockReviewApplyResult>(`/programs/${programId}/block-review/apply`, {
      confirmed,
      selected_slot_ids: selectedSlotIds,
    }),
};
