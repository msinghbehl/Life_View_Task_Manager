/**
 * What the cardio Slot sheet sends (ticket 176 D2), decided in one place.
 * Minutes are whole numbers; increment blank is the default of 5 (`null`) and
 * 0 is an interval Slot that never grows; notes blank is none. An edit sends
 * only what changed, and an edit that changes nothing sends nothing.
 */
import type { CardioSlot, CardioSlotFields, Zone } from './cardioApi';

export interface CardioFormFields {
  minLo: string;
  minHi: string;
  zone: Zone;
  increment: string;
  notes: string;
}

export const cardioDefaults: CardioFormFields = { minLo: '25', minHi: '35', zone: 2, increment: '', notes: '' };

export function cardioFieldsFrom(slot: CardioSlot): CardioFormFields {
  return {
    minLo: String(slot.min_lo),
    minHi: String(slot.min_hi),
    zone: slot.zone,
    increment: slot.increment == null ? '' : String(slot.increment),
    notes: slot.notes ?? '',
  };
}

const WHOLE = /^\s*\d+\s*$/;

export function parseCardioFields(f: CardioFormFields): CardioSlotFields | string {
  if (!WHOLE.test(f.minLo) || !WHOLE.test(f.minHi)) return 'Minutes are whole numbers.';
  const min_lo = Number(f.minLo);
  const min_hi = Number(f.minHi);
  if (min_lo <= 0) return 'The range starts above 0 minutes.';
  if (min_hi < min_lo) return 'The top of the range is below its bottom.';
  if (f.increment.trim() && !WHOLE.test(f.increment)) return 'The step is a whole number of minutes.';
  return {
    min_lo,
    min_hi,
    zone: f.zone,
    increment: f.increment.trim() ? Number(f.increment) : null,
    notes: f.notes.trim() ? f.notes.trim() : null,
  };
}

/** The changed fields only, or `null` when nothing changed. */
export function cardioEditBody(
  slot: CardioSlot,
  exerciseId: number,
  parsed: CardioSlotFields,
): Partial<CardioSlotFields & { exercise_id: number }> | null {
  const body: Partial<CardioSlotFields & { exercise_id: number }> = {};
  if (exerciseId !== slot.exercise_id) body.exercise_id = exerciseId;
  for (const key of ['min_lo', 'min_hi', 'zone', 'increment', 'notes'] as const) {
    if (parsed[key] !== slot[key]) Object.assign(body, { [key]: parsed[key] });
  }
  return Object.keys(body).length > 0 ? body : null;
}
