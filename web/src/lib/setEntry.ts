import { formatAmountForInput, parseAmount } from './units';
import { formatHold } from './timedHold';

/** The four efforts one set can carry (tickets 140, 151): reps left in the
 * tank, coded hardest first so the hardest set is the minimum. */
export type Rir = 0 | 1 | 2 | 3;

/** One table drives the picker's labels, the chip marks and the screen
 * reader text, so they can never disagree. */
export const EFFORTS: ReadonlyArray<{ rir: Rir; label: string; mark: string }> = [
  { rir: 0, label: 'Failed', mark: 'F' },
  { rir: 1, label: '0-1 left', mark: '0-1' },
  { rir: 2, label: '1-2 left', mark: '1-2' },
  { rir: 3, label: '3+ left', mark: '3+' },
];

export function effortMark(rir: Rir | null): string | null {
  return EFFORTS.find((e) => e.rir === rir)?.mark ?? null;
}

export type Field = 'reps' | 'weight';

/** 2.5 lb, in the scaled-integer units a load is always stored in. */
export const WEIGHT_STEP = 25;
const WEIGHT_STEP_TEXT = '2.5';
export const STEP_LABEL: Record<Field, string> = { reps: '1', weight: WEIGHT_STEP_TEXT };

const MAX_REPS_DIGITS = 3;
const MAX_WEIGHT_WHOLE_DIGITS = 4;

/**
 * The keypad's whole state. Both numbers stay as the text the lifter typed
 * and the scaled integer is derived from it (`loadOf`), never kept: a float
 * in state is the bug LVTM-0007 exists to prevent.
 *
 * `fresh` is "the next key replaces this field" (a calculator's first key),
 * true on open and after selecting a field or stepping it.
 * `weightUnknown` is ticket 112's ramp-in: a brand-new exercise has no
 * weight yet, which is not the same thing as 0, and 0 is bodyweight (ticket 144).
 */
export interface Entry {
  reps: string;
  weight: string;
  weightUnknown: boolean;
  /** Ticket 144: load 0 on this exercise is bodyweight, so a typed weight is added to it. */
  bodyweight: boolean;
  /** Ticket 155: the "reps" field counts seconds held, and no effort is asked. */
  timed: boolean;
  active: Field;
  fresh: boolean;
  rir: Rir | null;
}

export type EntryAction =
  | { type: 'select'; field: Field }
  | { type: 'key'; key: string }
  | { type: 'backspace' }
  | { type: 'step'; field: Field; direction: 1 | -1 }
  | { type: 'effort'; rir: Rir };

export interface EntrySeed {
  reps: number;
  /** A scaled integer (LVTM-0007). */
  load: number;
  loadUnknown: boolean;
  /** The server's verdict that load 0 is bodyweight on this exercise (ticket 144). */
  bodyweight: boolean;
  /** A hold (ticket 155): `reps` is seconds. */
  timed: boolean;
  rir: Rir | null;
}

export function initialEntry(seed: EntrySeed): Entry {
  return {
    reps: String(seed.reps),
    weight: formatAmountForInput(seed.load, 'POUNDS'),
    weightUnknown: seed.loadUnknown && seed.load === 0,
    bodyweight: seed.bodyweight,
    timed: seed.timed,
    active: 'reps',
    fresh: true,
    // A hold has no reps left to count, so a stale effort never rides along.
    rir: seed.timed ? null : seed.rir,
  };
}

export function repsOf(entry: Entry): number {
  return Number.parseInt(entry.reps, 10) || 0;
}

/** The scaled integer to send. An unknown weight sends 0, as before. */
export function loadOf(entry: Entry): number {
  if (entry.weightUnknown || entry.weight === '' || entry.weight === '.') return 0;
  return parseAmount(entry.weight, 'POUNDS');
}

/** What the weight button shows: "—" until a weight exists, "Bodyweight" at 0,
 * then the typed text (added to bodyweight, on an exercise that is one). */
export function weightLabel(entry: Entry): string {
  if (entry.weightUnknown) return '—';
  if (loadOf(entry) === 0) return 'Bodyweight';
  return `${entry.bodyweight ? 'BW + ' : ''}${entry.weight} lb`;
}

/** The count field's text: the typed reps, or a hold's seconds (`43 s`, `1:05`). */
export function repsLabel(entry: Entry): string {
  if (entry.timed) return formatHold(repsOf(entry));
  return entry.reps === '' ? '0' : entry.reps;
}

export function sameSet(entry: Entry, seed: EntrySeed): boolean {
  return repsOf(entry) === seed.reps && loadOf(entry) === seed.load && entry.rir === seed.rir;
}

function typeInto(text: string, key: string, fresh: boolean, field: Field): string {
  const base = fresh ? '' : text;
  if (field === 'reps') {
    if (key === '.') return text;
    const next = base === '0' ? key : base + key;
    return next.length > MAX_REPS_DIGITS ? text : next;
  }
  if (key === '.') {
    if (base.includes('.')) return text;
    return base === '' ? '0.' : `${base}.`;
  }
  const [whole = '', frac] = base.split('.');
  if (frac !== undefined) return frac.length >= 1 ? text : base + key;
  const next = whole === '0' ? key : base + key;
  return next.length > MAX_WEIGHT_WHOLE_DIGITS ? text : next;
}

function stepped(entry: Entry, field: Field, direction: 1 | -1): Entry {
  if (field === 'reps') {
    const next = Math.max(0, repsOf(entry) + direction);
    return { ...entry, reps: String(next), active: 'reps', fresh: true };
  }
  if (entry.weightUnknown && direction < 0) return { ...entry, active: 'weight', fresh: true };
  const next = Math.max(0, loadOf(entry) + direction * WEIGHT_STEP);
  return {
    ...entry,
    weight: formatAmountForInput(next, 'POUNDS'),
    weightUnknown: false,
    active: 'weight',
    fresh: true,
  };
}

/** Returns the same object for a no-op, so callers can tell "nothing
 * changed" by identity (the Remove confirmation relies on that). */
export function entryReducer(entry: Entry, action: EntryAction): Entry {
  switch (action.type) {
    case 'select':
      return { ...entry, active: action.field, fresh: true };
    case 'key': {
      const text = entry.active === 'reps' ? entry.reps : entry.weight;
      const next = typeInto(text, action.key, entry.fresh, entry.active);
      if (next === text && !entry.fresh) return entry;
      return entry.active === 'reps'
        ? { ...entry, reps: next, fresh: false }
        : { ...entry, weight: next, weightUnknown: false, fresh: false };
    }
    case 'backspace': {
      if (entry.active === 'weight' && entry.weightUnknown) return entry;
      const text = entry.active === 'reps' ? entry.reps : entry.weight;
      const next = text.slice(0, -1);
      return entry.active === 'reps'
        ? { ...entry, reps: next, fresh: false }
        : { ...entry, weight: next, fresh: false };
    }
    case 'step':
      return stepped(entry, action.field, action.direction);
    case 'effort':
      if (entry.timed) return entry;
      return { ...entry, rir: entry.rir === action.rir ? null : action.rir };
  }
}
