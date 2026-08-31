import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      // `injectManifest` (not `generateSW`) because the offline scope is
      // a deliberate, hand-written policy -- `Today` and the app-shell
      // chrome only, never `Growth` or an Area page (ticket 28's own
      // instruction) -- rather than the default "precache everything"
      // strategy `generateSW` would otherwise apply.
      strategies: 'injectManifest',
      srcDir: 'src',
      filename: 'sw.ts',
      injectManifest: {
        // Precache only the app shell's own build assets (JS/CSS/HTML) --
        // the *data* Today needs is fetched and cached at runtime by
        // `sw.ts`'s own fetch handler, scoped to the same allow-list.
        globPatterns: ['index.html', 'assets/*.{js,css}', 'icons/*'],
      },
      registerType: 'autoUpdate',
      manifest: {
        name: 'Life View',
        short_name: 'Life View',
        description: 'A personal hub for tasks, goals and habits.',
        // Sodium-instrument light-first ground (LVTM-0028) -- the
        // manifest colours are copied from `styles/tokens.css`'s own
        // light-theme tokens, never re-derived here.
        theme_color: '#15171a',
        background_color: '#f7f7f8',
        display: 'standalone',
        start_url: '/',
        scope: '/',
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      devOptions: {
        // Never register the service worker under `npm run dev` --
        // it would otherwise shadow live-reloaded assets during
        // development and Playwright's own dev-server runs.
        enabled: false,
      },
    }),
  ],
  server: {
    // Same-origin relative paths in every `fetch` call (apiClient.ts's
    // own docstring) -- proxied here to a local `uvicorn` in dev, and
    // served by `api.py`'s own static mount once built.
    proxy: {
      '/health': 'http://127.0.0.1:8000',
      '/widgets': 'http://127.0.0.1:8000',
      '/views': 'http://127.0.0.1:8000',
      '/pinning': 'http://127.0.0.1:8000',
    },
  },
})
