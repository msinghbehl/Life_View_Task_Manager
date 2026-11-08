import { useEffect } from 'react';

/** The slice of the Screen Wake Lock API this hook uses. Typed locally so
 * it does not depend on which TypeScript DOM lib version ships it. */
interface ScreenWakeLockSentinel {
  released: boolean;
  release: () => Promise<void>;
}
interface ScreenWakeLockApi {
  request: (type: 'screen') => Promise<ScreenWakeLockSentinel>;
}

/**
 * Keeps the screen awake while mounted (ticket 130 D7), where the browser
 * supports the Screen Wake Lock API. Re-requested when the page becomes
 * visible again, since browsers release the lock on background. Silent
 * when unsupported or refused: the page must work without it.
 */
export function useWakeLock(): void {
  useEffect(() => {
    const api = (navigator as Navigator & { wakeLock?: ScreenWakeLockApi }).wakeLock;
    if (!api) return;

    let sentinel: ScreenWakeLockSentinel | null = null;
    let disposed = false;

    const acquire = async () => {
      if (disposed || document.visibilityState !== 'visible') return;
      if (sentinel && !sentinel.released) return;
      try {
        const next = await api.request('screen');
        if (disposed) void next.release().catch(() => undefined);
        else sentinel = next;
      } catch {
        // Refused (low battery, background tab, no permission): carry on.
      }
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') void acquire();
    };

    void acquire();
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      disposed = true;
      document.removeEventListener('visibilitychange', onVisibilityChange);
      if (sentinel && !sentinel.released) void sentinel.release().catch(() => undefined);
      sentinel = null;
    };
  }, []);
}
