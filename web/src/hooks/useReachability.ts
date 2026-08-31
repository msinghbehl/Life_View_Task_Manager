import { useCallback, useEffect, useRef, useState } from 'react';
import { pingHealth } from '../lib/apiClient';

/** `unreachable` is a client-side inference from a failed `fetch`, never
 * a response body the API sends (api_routes/empty_state.py's own
 * docstring). Polls `/health`; a network error or non-OK response means
 * "blame Tailscale," per LVTM-0005.
 *
 * ⚠️ Review-fix note: `recheck` used to not exist -- `OfflineGate`'s
 * "Retry" button called `pingHealth()` directly and discarded the
 * result, so clicking it had no visible effect until the next 15s poll
 * tick or a browser `online` event happened to fire. `recheck` runs the
 * identical check this hook already polls with and feeds it into the
 * same state, so Retry updates the gate immediately. */
export function useReachability(pollMs = 15_000): { reachable: boolean; recheck: () => void } {
  const [reachable, setReachable] = useState(true);
  const cancelledRef = useRef(false);

  const check = useCallback(async () => {
    const ok = await pingHealth();
    if (!cancelledRef.current) setReachable(ok);
  }, []);

  useEffect(() => {
    cancelledRef.current = false;
    check();
    const id = window.setInterval(check, pollMs);
    const onOnline = () => check();
    const onOffline = () => setReachable(false);
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      cancelledRef.current = true;
      window.clearInterval(id);
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [pollMs, check]);

  return { reachable, recheck: check };
}
