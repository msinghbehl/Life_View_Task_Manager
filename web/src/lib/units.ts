/**
 * Client-side mirror of `core/units.py`'s `Unit.format` — amounts arrive
 * over the wire as scaled integers (LVTM-0007) and must never be treated
 * as dollars/pounds/etc. directly. Decimal-place table copied verbatim
 * from `core/units.py::_DECIMAL_PLACES`; this file owns display only, no
 * parsing/arithmetic the server doesn't already do.
 */

const DECIMAL_PLACES: Record<string, number> = {
  USD: 2,
  POUNDS: 1,
  CALORIES: 0,
  MINUTES: 0,
  GRAMS: 0,
  FLUID_OUNCES: 0,
  COUNT: 0,
};

const SUFFIX: Record<string, string> = {
  USD: '',
  POUNDS: ' lb',
  CALORIES: ' cal',
  MINUTES: ' min',
  GRAMS: ' g',
  FLUID_OUNCES: ' oz',
  COUNT: '',
};

const PREFIX: Record<string, string> = {
  USD: '$',
};

export function formatAmount(amount: number, unit: string): string {
  const places = DECIMAL_PLACES[unit] ?? 0;
  const scale = 10 ** places;
  const sign = amount < 0 ? '-' : '';
  const whole = Math.floor(Math.abs(amount) / scale);
  const frac = Math.abs(amount) % scale;
  const prefix = PREFIX[unit] ?? '';
  const suffix = SUFFIX[unit] ?? '';
  const wholeStr = whole.toLocaleString('en-US');
  const body = places === 0 ? wholeStr : `${wholeStr}.${String(frac).padStart(places, '0')}`;
  return `${sign}${prefix}${body}${suffix}`;
}

/** The same amount shaped for an editable input: a bare decimal, with no
 * `$`, no thousands separators and no ` cal`/` lb` suffix.
 *
 * ⚠️ Distinct from `formatAmount` on purpose. `formatAmount` is for
 * *reading* a figure in a row; putting its output in a text input asks
 * someone to edit `$1,234.56 cal` and hope the parser copes. This is the
 * *writing* shape, and it round-trips exactly through `parseAmount`. */
export function formatAmountForInput(amount: number, unit: string): string {
  const places = DECIMAL_PLACES[unit] ?? 0;
  const scale = 10 ** places;
  const sign = amount < 0 ? '-' : '';
  const whole = Math.floor(Math.abs(amount) / scale);
  const frac = Math.abs(amount) % scale;
  return places === 0
    ? `${sign}${whole}`
    : `${sign}${whole}.${String(frac).padStart(places, '0')}`;
}

export function parseAmount(text: string, unit: string): number {
  const places = DECIMAL_PLACES[unit] ?? 0;
  const scale = 10 ** places;
  const value = Number.parseFloat(text.replace(/[^0-9.-]/g, ''));
  if (Number.isNaN(value)) throw new Error(`${text} is not a valid amount for ${unit}`);
  return Math.round(value * scale);
}

/** `formatAmount` without the trailing unit word, for "7.9 of 15.0 lb"
 * where the unit is said once at the end. */
export function formatAmountNoSuffix(amount: number, unit: string): string {
  const text = formatAmount(amount, unit);
  const suffix = SUFFIX[unit] ?? '';
  return suffix && text.endsWith(suffix) ? text.slice(0, -suffix.length) : text;
}
