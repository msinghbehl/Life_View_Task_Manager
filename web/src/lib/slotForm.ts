/**
 * What the Card editor's Sheet sends (ticket 153), decided in one place.
 *
 * D3: every figure is prefilled from where the next Session opens, and a save
 * that changes any of them sends all four, because a prescription write
 * re-seeds the Slot and the next Session then opens at exactly what was sent.
 * A range alone would drop the earned weight back to the Slot's stored seed.
 * A new exercise starts over (`increment: null`, 150's swap); its opens-at is
 * cleared to blank when it is picked, and blank is load 0.
 */
import { formatAmountForInput, parseAmount } from './units';
import type { NextSlot, Prescription, SlotEdit } from './cardEditApi';

export interface SlotFields {
  sets: string;
  repLo: string;
  repHi: string;
  /** Pounds as typed; blank is 0, "pick your weight" or bodyweight. */
  opensAt: string;
}

export function fieldsFrom(p: Prescription): SlotFields {
  return {
    sets: String(p.target_sets),
    repLo: String(p.rep_lo),
    repHi: String(p.rep_hi),
    opensAt: p.load === 0 ? '' : formatAmountForInput(p.load, 'POUNDS'),
  };
}

/** A new Slot's starting figures: a hold counts seconds (ticket 155). */
export function addDefaults(timed: boolean): SlotFields {
  return timed
    ? { sets: '3', repLo: '30', repHi: '60', opensAt: '' }
    : { sets: '3', repLo: '8', repHi: '10', opensAt: '' };
}

const WHOLE = /^\s*\d+\s*$/;
const POUNDS = /^\s*\d+(\.\d?)?\s*$/;

/** The four figures, or the first thing wrong with them, in words. */
export function parseFields(f: SlotFields): Prescription | string {
  if (!WHOLE.test(f.sets) || Number(f.sets) < 1) return 'Sets must be a whole number, 1 or more.';
  if (!WHOLE.test(f.repLo) || !WHOLE.test(f.repHi) || Number(f.repLo) < 1) {
    return 'The range must be whole numbers, 1 or more.';
  }
  if (Number(f.repHi) < Number(f.repLo)) return 'The top of the range is below its bottom.';
  if (f.opensAt.trim() !== '' && !POUNDS.test(f.opensAt)) return 'Opens at is pounds, like 45 or 27.5.';
  return {
    target_sets: Number(f.sets),
    rep_lo: Number(f.repLo),
    rep_hi: Number(f.repHi),
    load: f.opensAt.trim() === '' ? 0 : parseAmount(f.opensAt, 'POUNDS'),
  };
}

/** The PATCH body for an edit, or `null` when nothing would change (the
 * server refuses an empty edit; Save is disabled instead of sending it). */
export function editBody(slot: NextSlot, exerciseId: number, p: Prescription): SlotEdit | null {
  if (exerciseId !== slot.exercise_id) return { exercise_id: exerciseId, ...p, increment: null };
  const same =
    p.target_sets === slot.target_sets && p.rep_lo === slot.rep_lo && p.rep_hi === slot.rep_hi && p.load === slot.load;
  return same ? null : p;
}
