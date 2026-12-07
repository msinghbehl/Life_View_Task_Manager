/** What the streak panel derives on read about Shields (LVTM-0006).
 *
 * ⚠️ The client only draws these. The milestone rule lives in
 * `core.period_outcomes`; a client copy of it would drift, and the Shield
 * toast is never decided from one. */
export interface ShieldFields {
  /** The streak length at which the next Shield would be earned. */
  next_shield_at?: number;
  /** The last milestone at or below the streak, 0 before the first. */
  prev_shield_at?: number;
  shield_cap?: number;
  /** The milestone a Shield was earned at, set only for the one period
   * after the period that earned it closed. The Shield does not exist
   * on the tick, so this is when it gets announced. */
  shield_earned_at?: number | null;
}
