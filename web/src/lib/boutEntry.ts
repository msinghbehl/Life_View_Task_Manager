/**
 * Typing a Bout in and reading one back (ticket 176 D0, D0b). Distance shows
 * in miles, a code constant rather than a setting; it is stored in metres.
 * Duration is typed as minutes and seconds and stored as seconds. Fields stay
 * text until they are sent, like `setEntry.ts`.
 */
import type { BoutValues, CardioVerdict, Zone } from './cardioApi';

export const DISTANCE_UNIT = 'mi';
const METRES_PER_MILE = 1609.344;

export interface BoutFields {
  minutes: string;
  seconds: string;
  zone: Zone;
  /** Miles, up to 2 decimals. Blank: no distance. */
  distance: string;
  /** Beats per minute. Blank: none. */
  avgHr: string;
}

export function milesToMetres(miles: number): number {
  return Math.round(miles * METRES_PER_MILE);
}

export function metresToMiles(metres: number): string {
  return (metres / METRES_PER_MILE).toFixed(2);
}

/** `20 min` or `20:05 min`: never a bare `20:00`, which reads as a clock time
 * after a date (ticket 177 D5). */
export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return secs === 0 ? `${mins} min` : `${mins}:${String(secs).padStart(2, '0')} min`;
}

export function fieldsFromBout(bout: BoutValues): BoutFields {
  return {
    minutes: String(Math.floor(bout.duration_s / 60)),
    seconds: String(bout.duration_s % 60),
    zone: bout.zone,
    distance: bout.distance_m == null ? '' : metresToMiles(bout.distance_m),
    avgHr: bout.avg_hr == null ? '' : String(bout.avg_hr),
  };
}

export const emptyFields = (zone: Zone): BoutFields => ({ minutes: '', seconds: '', zone, distance: '', avgHr: '' });

const WHOLE = /^\d+$/;
const MILES = /^\d*(\.\d{0,2})?$/;

/** The values to send, or the reason they cannot be sent. */
export function parseBout(fields: BoutFields): BoutValues | string {
  const minutes = fields.minutes.trim() || '0';
  const seconds = fields.seconds.trim() || '0';
  if (!WHOLE.test(minutes) || !WHOLE.test(seconds)) return 'Minutes and seconds are whole numbers.';
  if (Number(seconds) > 59) return 'Seconds run 0 to 59.';
  const duration_s = Number(minutes) * 60 + Number(seconds);
  if (duration_s <= 0) return 'How long did it take?';

  const distance = fields.distance.trim();
  if (distance && (!MILES.test(distance) || Number(distance) <= 0)) {
    return `Distance is in ${DISTANCE_UNIT}, up to 2 decimals.`;
  }
  const hr = fields.avgHr.trim();
  if (hr && (!WHOLE.test(hr) || Number(hr) < 30 || Number(hr) > 250)) return 'Average heart rate is 30 to 250.';

  return {
    duration_s,
    zone: fields.zone,
    distance_m: distance ? milesToMetres(Number(distance)) : null,
    avg_hr: hr ? Number(hr) : null,
  };
}

export function sameBout(a: BoutValues, b: BoutValues): boolean {
  return a.duration_s === b.duration_s && a.zone === b.zone && a.distance_m === b.distance_m && a.avg_hr === b.avg_hr;
}

/** `32:05 min · 3.36 mi · Zone 2 · 141 bpm`, leaving out what was not logged. */
export function boutLine(bout: BoutValues): string {
  return [
    formatDuration(bout.duration_s),
    bout.distance_m == null ? null : `${metresToMiles(bout.distance_m)} ${DISTANCE_UNIT}`,
    `Zone ${bout.zone}`,
    bout.avg_hr == null ? null : `${bout.avg_hr} bpm`,
  ]
    .filter(Boolean)
    .join(' · ');
}

type Range = { min_lo: number; min_hi: number };
const rangeText = (p: Range) => (p.min_lo === p.min_hi ? `${p.min_lo}` : `${p.min_lo}–${p.min_hi}`);

/** `Zone 2 · 25–35 min` (D3, D6). */
export function prescriptionLine(p: Range & { zone: number }): string {
  return `Zone ${p.zone} · ${rangeText(p)} min`;
}

/** The finish receipt's cardio line (ticket 177 D5), e.g.
 * `Stationary Bike: top reached in Zone 2 — next 30–40 min`. */
export function cardioVerdictLine(v: CardioVerdict): string {
  const range = `${rangeText(v)} min`;
  if (v.interval) return `${v.exercise_name}: interval, holds at ${range}`;
  const said = {
    progress: `top reached in Zone ${v.zone} — next ${range}`,
    above_zone: `held — above Zone ${v.zone}`,
    hold: `held at ${range}`,
    no_bout: `no bout logged — holds at ${range}`,
  }[v.status];
  return `${v.exercise_name}: ${said}`;
}
