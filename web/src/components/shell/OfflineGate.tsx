import { useReachability } from '../../hooks/useReachability';
import { EmptyState } from '../ui/EmptyState';

/**
 * ⚠️ `Growth` and every Area page stay dark without Tailscale,
 * deliberately (ticket 28 "App shell and offline") — the Check-in
 * already carries the day ahead, at-risk streaks and the coaching note
 * into chat, so there is nothing to preserve offline here that chat
 * hasn't already delivered. `Today` renders no such gate; its own data
 * is what the service worker caches.
 *
 * `unreachable` is a calmer, non-`--bad` zone that names Tailscale by
 * name and carries a Retry action (LVTM-0005/LVTM-0028) -- never
 * described as an error, since it names its own one-toggle fix.
 */
function OfflineGate({ label, children }: { label: string; children: React.ReactNode }) {
  const { reachable, recheck } = useReachability();
  if (reachable) return <>{children}</>;

  return (
    <main className="page">
      <EmptyState
        kind="unreachable"
        level="h1"
        title={`${label} needs Tailscale`}
        body="This screen stays dark without a Tailscale connection to the VPS. Turn Tailscale back on and retry."
        actionLabel="Retry"
        onAction={recheck}
      />
    </main>
  );
}

export function OfflineGrowthGate({ children }: { children: React.ReactNode }) {
  return <OfflineGate label="Growth">{children}</OfflineGate>;
}

export function OfflineAreaGate({ children }: { children: React.ReactNode }) {
  return <OfflineGate label="This Area">{children}</OfflineGate>;
}
