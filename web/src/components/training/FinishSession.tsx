import { useState } from 'react';
import { Button } from '../ui/Button';

interface FinishSessionProps {
  logged: number;
  prescribed: number;
  pending: boolean;
  onFinish: () => void;
}

/**
 * The end of the open Session's list, never sticky and never near the rest
 * timer (ticket 148). With sets still unlogged the first tap only arms the
 * button, and logging or removing a set disarms it (`SetLogSheet`'s
 * Remove set keys its arming to the entry the same way).
 */
export function FinishSession({ logged, prescribed, pending, onFinish }: FinishSessionProps) {
  const [armedAt, setArmedAt] = useState<number | null>(null);
  const missing = prescribed - logged;
  // Disarm during render, not in an effect: an effect would let one frame
  // show "Tap again" over a count it was never armed at.
  if (armedAt !== null && armedAt !== logged) setArmedAt(null);
  const armed = missing > 0 && armedAt === logged;

  const label = pending
    ? 'Finishing…'
    : armed
      ? `Finish with ${missing} ${missing === 1 ? 'set' : 'sets'} not logged? Tap again`
      : 'Finish';

  return (
    <Button
      variant={armed ? 'primary' : 'good'}
      className="training-finish"
      disabled={pending}
      onClick={() => (missing > 0 && !armed ? setArmedAt(logged) : onFinish())}
    >
      {label}
    </Button>
  );
}
