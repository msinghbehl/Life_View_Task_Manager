import './rest-timer.css';
import type { RestStatus } from '../../hooks/useRestTimer';

interface RestTimerProps {
  status: RestStatus;
  remainingSeconds: number;
  onExtend: () => void;
  onSkip: () => void;
}

/** `m:ss` for a whole number of seconds (ticket 130 D5). */
function formatRest(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

/**
 * The rest countdown inside the sticky footer. Presentational only: the
 * clock lives in `useRestTimer`. The status region is always mounted so
 * `Rest done` is announced once, when its text changes; the visible
 * figure is `aria-live="off"` so the countdown is never read aloud.
 */
export function RestTimer({ status, remainingSeconds, onExtend, onSkip }: RestTimerProps) {
  return (
    <>
      <div role="status" className="rest-timer__announce">
        {status === 'done' ? 'Rest done' : ''}
      </div>
      {status !== 'idle' && (
        <div className={`rest-timer rest-timer--${status}`}>
          <button
            type="button"
            className="rest-timer__figure"
            aria-label={status === 'done' ? 'Dismiss rest timer' : 'Skip rest'}
            onClick={onSkip}
          >
            <span role="timer" aria-live="off" className="rest-timer__time num">
              {status === 'done' ? 'Rest done' : `Rest ${formatRest(remainingSeconds)}`}
            </span>
          </button>
          {status === 'running' && (
            <button type="button" className="rest-timer__extend num" onClick={onExtend}>
              +30 s
            </button>
          )}
        </div>
      )}
    </>
  );
}
