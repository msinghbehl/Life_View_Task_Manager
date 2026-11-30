// The shapes `GET /coverage` answers (ticket 110), split out of `trainingApi.ts` to keep it under 300 lines.

/** One `GET /coverage` muscle row (ticket 110). `band` is `null` for an
 * unbanded support muscle (`forearms`/`neck`/`traps`/`lower back`/
 * `abductors`/`adductors`) -- reported, never scored (ADR 0035's
 * amendment). */
export interface CoverageItem {
  muscle: string;
  /** Weighted weekly-equivalent sets: primary 1.0, secondary 0.5 (a
   * declared convention -- see `secondary_weight_note` on the response
   * this item lives in, never hardcode "0.5" again at a render site
   * without that note alongside it). */
  weekly_sets: number;
  status: 'below_mv' | 'maintaining' | 'in_band' | 'above_mav' | 'unbanded';
  banded: boolean;
  band: { mv: number; mev: number; mav: number } | null;
  /** Whole days since the muscle last got a logged set as a primary (ticket
   * 158 D2); `null` = never. Not windowed: the window bounds volume only. */
  days_since: number | null;
}

export type CoverageWindow = '7d' | '30d';

export interface CoverageResponse {
  program_id: number;
  window: CoverageWindow;
  /** Always `0.5` -- sent as data, not just prose, so a render site can
   * assert it rather than hardcode it. */
  secondary_weight: number;
  secondary_weight_note: string;
  items: CoverageItem[];
}
