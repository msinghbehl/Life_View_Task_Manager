import { useSyncExternalStore } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { servedFromCacheAt, subscribeToCacheState } from '../../lib/apiClient';

function agoLabel(at: number): string {
  const minutes = Math.max(0, Math.round((Date.now() - at) / 60_000));
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hr ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? 'yesterday' : `${days} days ago`;
}

/**
 * Says so when `Today` is showing the service worker's cached copy rather
 * than live data (ticket 80).
 *
 * ⚠️ `Today` renders no `OfflineGate` — that covers `Growth` and Area
 * pages, which stay dark without Tailscale, while `Today`'s whole point
 * is that it survives offline (ticket 28). The consequence nobody had
 * drawn out: a cached `Today` is **pixel-identical to a live one**. A
 * phone whose Tailscale had dropped showed two-day-old gauges and
 * completed tasks still sitting as pending, looking exactly as
 * authoritative as the Mac beside it showing the truth.
 *
 * ⚠️ This is the smallest thing that fixes that, and deliberately not an
 * `OfflineGate` for `Today`: gating would throw away the offline copy,
 * which is the feature. Showing it **and labelling it** keeps both.
 *
 * ⚠️ Not `--bad`. Being offline is routine here (LVTM-0005: the app is
 * reachable only over Tailscale, so losing it is expected, not an error),
 * and LVTM-0028 reserves `--bad` for breaches and the alert zone. It
 * names Tailscale, exactly as `unreachable` does, because that is the
 * one-toggle fix.
 */
export function StaleDataBanner() {
  // ⚠️ `useSyncExternalStore`, not `useState` + `useEffect`. The first
  // API response frequently lands BEFORE an effect has had a chance to
  // subscribe, so a subscribe-in-effect version silently missed the very
  // first cached read — the one that matters — and the banner never
  // appeared at all.
  const cachedAt = useSyncExternalStore(subscribeToCacheState, servedFromCacheAt);
  const queryClient = useQueryClient();

  if (cachedAt === null) return null;

  return (
    <div className="stale-banner" role="status">
      <span className="stale-banner__text">
        Showing saved data from {agoLabel(cachedAt)} — can&apos;t reach the VPS. Check Tailscale.
      </span>
      <button
        type="button"
        className="stale-banner__retry"
        onClick={() => queryClient.invalidateQueries()}
      >
        Retry
      </button>
    </div>
  );
}
