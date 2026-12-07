import './countdown-switch.css';
import { useCountdownSwitch } from '../../hooks/useCountdown';

/** "Count down every morning" on a Dated Goal's block (ticket 147c D1). The
 * soonest switched-on Goal leads Today and, from 147d, the 06:00 push. The
 * server refuses it on an Open-ended Goal, so it is never offered there. */
export function CountdownSwitch({ goalId, on }: { goalId: number; on: boolean }) {
  const toggle = useCountdownSwitch(goalId);
  return (
    <div className="countdown-switch">
      <button
        type="button"
        role="switch"
        aria-checked={on}
        className="countdown-switch__control"
        disabled={toggle.isPending}
        onClick={() => toggle.mutate(!on)}
      >
        <span className="countdown-switch__track" aria-hidden="true"><span /></span>
        Count down every morning
      </button>
      {toggle.isError && <p className="countdown-switch__error" role="alert">{toggle.error.message}</p>}
    </div>
  );
}
