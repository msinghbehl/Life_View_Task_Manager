import { Link, useNavigate } from 'react-router-dom';
import { EmptyState } from '../ui/EmptyState';
import { formatAmountNoSuffix } from '../../lib/units';
import { formatHold } from '../../lib/timedHold';
import { boutLine, cardioVerdictLine } from '../../lib/boutEntry';
import type { CardioGain, CardioVerdict } from '../../lib/cardioApi';
import { Figures } from './Figures';
import type { FinishGain } from '../../lib/trainingApi';

interface SessionFinishedProps {
  logged: number;
  total: number;
  /** The Session just finished -- its review screen is one tap away (ticket 141 D5). */
  sessionId: number;
  /** The Gains the finish response itself carried (ticket 158 D1). */
  gains: FinishGain[];
  /** Each cardio Slot's verdict and next range, from the same response (ticket 177 D5). */
  cardio: CardioVerdict[];
  /** The cardio Gains, one per Exercise (ticket 178 D1). */
  cardioGains: CardioGain[];
}

/** `80 × 6`, bodyweight `× 12`, a hold `45 s` -- the figures the set chips use. */
function gainFigure({ load, reps, timed }: FinishGain): string {
  if (timed) return formatHold(reps);
  if (load === 0) return `× ${reps}`;
  return `${formatAmountNoSuffix(load, 'POUNDS').replace(/\.0$/, '')} lb × ${reps}`;
}

/**
 * The terminal screen after "Finish" (ticket 107d). Rendered from a
 * snapshot `TrainPage` took at the moment of finishing, never from a
 * post-finish refetch of `GET /sessions/today` -- that refetch can
 * legitimately flip to a *preview of the next Card* the instant
 * `finished_at` lands (the ring advances on exactly that write,
 * LVTM-0032), which would otherwise yank this summary off the screen
 * mid-read and silently start showing tomorrow's workout instead.
 */
export function SessionFinished({ logged, total, sessionId, gains, cardio, cardioGains }: SessionFinishedProps) {
  const navigate = useNavigate();
  return (
    <>
      <EmptyState
        kind="empty-and-complete"
        level="h2"
        title="Session logged"
        body={
          <>
            {total > 0 && `${logged} of ${total} sets recorded.`}
            {gains.map((gain) => (
              <span className="session-gain" key={gain.exercise_id}>
                {`Gain: ${gain.name} `}
                <span className="session-gain__figure">{gainFigure(gain)}</span>
              </span>
            ))}
            {cardioGains.map((gain) => (
              <span className="session-gain session-cardio-gain" key={`cardio-gain-${gain.exercise_id}`}>
                {`Gain: ${gain.name} `}
                <Figures text={boutLine({ ...gain, avg_hr: null })} />
              </span>
            ))}
            {cardio.map((verdict) => (
              <span className="session-gain session-cardio" key={`cardio-${verdict.exercise_id}`}>
                <Figures text={cardioVerdictLine(verdict)} />
              </span>
            ))}
          </>
        }
        actionLabel="Back to Today"
        onAction={() => navigate('/')}
      />
      <Link className="training-review-link" to={`/train/sessions/${sessionId}`}>
        Review or correct this session
      </Link>
      <Link className="training-review-link" to={`/train/sessions/${sessionId}`}>
        Missed a set? Add it
      </Link>
    </>
  );
}
