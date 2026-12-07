import { useCallback, useEffect, useRef, useState } from 'react';

/** Default rest between sets (ticket 130 D4). */
export const DEFAULT_REST_SECONDS = 90;
/** Amount the `+30 s` button adds to a running rest. */
export const REST_EXTEND_SECONDS = 30;

const SECONDS_KEY = 'lv.rest.seconds';
const sessionKey = (sessionId: number) => `lv.rest.${sessionId}`;

/** The only thing stored for a running rest: a start instant and a length.
 * Remaining time is always derived from these two, never counted down
 * (D2), so a locked phone reads the right number the moment it wakes. */
export interface RestRecord {
  startedAt: number;
  restSeconds: number;
}

export type RestStatus = 'idle' | 'running' | 'done';

export interface RestTimerState {
  status: RestStatus;
  remainingSeconds: number;
  start: () => void;
  extend: () => void;
  skip: () => void;
}

function isValidSeconds(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0 && value <= 3600;
}

/** Last chosen rest length, or the default. Empty or throwing storage
 * (private mode, blocked site data) falls back silently (D4). */
export function readRememberedSeconds(): number {
  try {
    const raw = window.localStorage.getItem(SECONDS_KEY);
    const parsed = raw == null ? NaN : Number(raw);
    return isValidSeconds(parsed) ? parsed : DEFAULT_REST_SECONDS;
  } catch {
    return DEFAULT_REST_SECONDS;
  }
}

function writeRememberedSeconds(seconds: number): void {
  try {
    window.localStorage.setItem(SECONDS_KEY, String(seconds));
  } catch {
    // Storage refused: the length just isn't remembered this time.
  }
}

function readRecord(sessionId: number): RestRecord | null {
  try {
    const raw = window.sessionStorage.getItem(sessionKey(sessionId));
    if (raw == null) return null;
    const parsed = JSON.parse(raw) as Partial<RestRecord>;
    if (typeof parsed.startedAt !== 'number' || !isValidSeconds(parsed.restSeconds)) return null;
    return { startedAt: parsed.startedAt, restSeconds: parsed.restSeconds };
  } catch {
    return null;
  }
}

function writeRecord(sessionId: number, record: RestRecord | null): void {
  try {
    if (record == null) window.sessionStorage.removeItem(sessionKey(sessionId));
    else window.sessionStorage.setItem(sessionKey(sessionId), JSON.stringify(record));
  } catch {
    // Storage refused: the timer still works for this page's lifetime.
  }
}

/** Whole seconds left in a rest, derived from its start instant. */
export function remainingFor(record: RestRecord, now: number): number {
  return record.restSeconds - Math.floor(Math.max(0, now - record.startedAt) / 1000);
}

function vibrateOnce(): void {
  try {
    navigator.vibrate?.(200);
  } catch {
    // Vibration unsupported or refused: the on-screen "Rest done" still shows.
  }
}

/**
 * The rest countdown for one open Session (ticket 130). Shows nothing
 * until a set is logged (`start`), then re-reads `Date.now()` every
 * second and on `visibilitychange`, so the figure is always
 * `restSeconds - elapsed` and never a decremented counter.
 */
export function useRestTimer(sessionId: number): RestTimerState {
  const [record, setRecord] = useState<RestRecord | null>(() => readRecord(sessionId));
  const [now, setNow] = useState(() => Date.now());
  const remainingRef = useRef<number | null>(null);

  const remaining = record ? remainingFor(record, now) : 0;
  const status: RestStatus = !record ? 'idle' : remaining > 0 ? 'running' : 'done';

  useEffect(() => {
    if (!record) return;
    const tick = () => setNow(Date.now());
    tick();
    const id = window.setInterval(tick, 1000);
    document.addEventListener('visibilitychange', tick);
    return () => {
      window.clearInterval(id);
      document.removeEventListener('visibilitychange', tick);
    };
  }, [record]);

  // Runs out: vibrate once, on the transition while mounted. A rest that
  // expired while the page was closed stays silent when reopened. The
  // remembered length is rewritten (idempotently) on every done read.
  useEffect(() => {
    if (!record) {
      remainingRef.current = null;
      return;
    }
    const previous = remainingRef.current;
    remainingRef.current = remaining;
    if (remaining <= 0) {
      writeRememberedSeconds(record.restSeconds);
      if (previous != null && previous > 0) vibrateOnce();
    }
  }, [record, remaining]);

  const start = useCallback(() => {
    const next: RestRecord = { startedAt: Date.now(), restSeconds: readRememberedSeconds() };
    writeRecord(sessionId, next);
    setNow(next.startedAt);
    setRecord(next);
  }, [sessionId]);

  const extend = useCallback(() => {
    setRecord((current) => {
      if (!current) return current;
      const next = { ...current, restSeconds: current.restSeconds + REST_EXTEND_SECONDS };
      writeRecord(sessionId, next);
      return next;
    });
  }, [sessionId]);

  const skip = useCallback(() => {
    if (record) writeRememberedSeconds(record.restSeconds);
    writeRecord(sessionId, null);
    setRecord(null);
  }, [record, sessionId]);

  return { status, remainingSeconds: Math.max(0, remaining), start, extend, skip };
}
