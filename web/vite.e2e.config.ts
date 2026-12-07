import { defineConfig, mergeConfig, type Plugin } from 'vite'
import base from './vite.config.ts'

// Ticket 160 D3. The Playwright suite previews a built app on :4173, and
// `vite preview` inherits `server.proxy`, which points at 127.0.0.1:8000.
// Since the 2026-11-01 cutover that is the LIVE app, so a request a spec
// forgot to mock would quietly read real data instead of failing. This
// config is used only by playwright.config.ts's preview command;
// `npm run dev` keeps its proxy, which local development wants.

// The prefixes `server.proxy` forwards. Mocks (`page.route`) answer before a
// request reaches the preview, so only an UNMOCKED request gets this far.
const API_PREFIXES = ['/health', '/widgets', '/views', '/pinning']

const refuseUnmockedApi: Plugin = {
  name: 'e2e-refuse-unmocked-api',
  configurePreviewServer(server) {
    server.middlewares.use((req, res, next) => {
      const path = (req.url ?? '').split('?')[0]
      if (!API_PREFIXES.some((p) => path === p || path.startsWith(`${p}/`))) return next()
      res.statusCode = 502
      res.setHeader('content-type', 'application/json')
      res.end(JSON.stringify({ detail: `e2e: unmocked request to ${path}; add it to the spec's mocks` }))
    })
  },
}

export default defineConfig(
  mergeConfig(base, {
    preview: { proxy: {} },
    plugins: [refuseUnmockedApi],
  }),
)
