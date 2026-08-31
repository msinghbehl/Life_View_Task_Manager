/// <reference lib="webworker" />
import { precacheAndRoute, cleanupOutdatedCaches } from 'workbox-precaching';
import { registerRoute } from 'workbox-routing';
import { NetworkFirst } from 'workbox-strategies';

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

registerRoute(
  ({ url }) => TODAY_DATA_ALLOWLIST.some((path) => url.pathname.startsWith(path)),
  new NetworkFirst({ cacheName: 'today-data', networkTimeoutSeconds: 3 }),
);

// The SPA shell itself, so a cold offline launch still renders the
// app frame (BottomNav, theme toggle) instead of a browser error page.
registerRoute(
  ({ request }) => request.mode === 'navigate',
  new NetworkFirst({ cacheName: 'app-shell', networkTimeoutSeconds: 3 }),
);

self.skipWaiting();
self.addEventListener('activate', () => self.clients.claim());
