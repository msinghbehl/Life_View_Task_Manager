/// <reference lib="webworker" />
import { precacheAndRoute, cleanupOutdatedCaches } from 'workbox-precaching';
import { registerRoute } from 'workbox-routing';
import { NetworkFirst } from 'workbox-strategies';
import { ExpirationPlugin } from 'workbox-expiration';

declare const self: ServiceWorkerGlobalScope;

/**
 * ⚠️ Deliberately narrow cache scope (ticket 28 "App shell and
 * offline"): `Today` and the app-shell chrome ONLY. `Growth` and every
 * Area page stay dark without Tailscale — the Check-in already carries
 * the day ahead, at-risk streaks and the coaching note into chat, so
 * there is nothing worth caching for those two surfaces. Do not widen
 * this allow-list to "cache everything" without re-reading that
 * decision; it is a stated requirement, not an oversight.
 */

// The build's own JS/CSS/HTML shell -- injected by vite-plugin-pwa's
// `injectManifest` strategy from `vite.config.ts`'s `globPatterns`.
precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();

/** Today's own data calls -- the only widget routes this worker ever
 * caches. Network-first so a reachable VPS always wins; the cached copy
 * only serves Today when Tailscale is off. */
const TODAY_DATA_ALLOWLIST = [
  '/widgets/remaining-gauge',
  '/widgets/streak-panel',
  '/widgets/filtered-list',
  '/widgets/queue-count',
];

/** Marks a response that came out of the cache rather than off the wire.
 *
 * ⚠️ `Today` renders no offline gate (`OfflineGate` covers `Growth` and
 * Area pages only), so a cached Today is pixel-identical to a live one —
 * which is how a phone showing two-day-old data looked exactly like a
 * phone showing today's (ticket 80). The worker is the only layer that
 * knows which one it served, so it has to say. */
export const FROM_CACHE_HEADER = 'x-lv-from-cache';

registerRoute(
  ({ url }) => TODAY_DATA_ALLOWLIST.some((path) => url.pathname.startsWith(path)),
  new NetworkFirst({
    cacheName: 'today-data',
    // ⚠️ Was 3s. A phone waking from sleep re-establishes Tailscale, wakes
    // its radio and may relay via DERP; 3 seconds is routinely not enough,
    // and every timeout silently served the cache instead. The Mac, on a
    // warm direct connection, never hit it — which is exactly why this
    // looked like an iPhone-only fault.
    networkTimeoutSeconds: 10,
    plugins: [
      // ⚠️ There was no expiration at all, so a cached entry never aged
      // out and the fallback could be arbitrarily old. A day-old gauge is
      // worse than no gauge: it is a confident, wrong number.
      new ExpirationPlugin({ maxAgeSeconds: 24 * 60 * 60, maxEntries: 32 }),
      {
        cachedResponseWillBeUsed: async ({ cachedResponse }) => {
          if (!cachedResponse) return cachedResponse;
          // Headers on a cached Response are immutable, so this rebuilds
          // it rather than mutating in place.
          const headers = new Headers(cachedResponse.headers);
          headers.set(FROM_CACHE_HEADER, cachedResponse.headers.get('date') ?? '1');
          return new Response(await cachedResponse.blob(), {
            status: cachedResponse.status,
            statusText: cachedResponse.statusText,
            headers,
          });
        },
      },
    ],
  }),
);

// The SPA shell itself, so a cold offline launch still renders the
// app frame (BottomNav, theme toggle) instead of a browser error page.
registerRoute(
  ({ request }) => request.mode === 'navigate',
  new NetworkFirst({ cacheName: 'app-shell', networkTimeoutSeconds: 10 }),
);

self.skipWaiting();
self.addEventListener('activate', () => self.clients.claim());
