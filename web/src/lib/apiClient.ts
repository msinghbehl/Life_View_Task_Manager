/**
 * The one fetch layer every hook goes through.
 *
 * `api.py` serves this frontend's build from the same origin (phase 7's
 * static-mount job — see the repo-root `api.py` diff), so every call here
 * is a same-origin relative path; `vite.config.ts` proxies the same paths
 * to a local `uvicorn` during `npm run dev`.
 *
 * ⚠️ Read this before adding a call: every path must be a route the
 * server serves. `tests/test_web_api_contract.py` matches each `api.*()`
 * call in `web/src` against FastAPI's OpenAPI paths and fails on one that
 * isn't. Ticket 28 once built nine surfaces against routes that did not
 * exist yet; all of them exist now, and the test keeps it that way.
 */

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export type ScopeParams = { area_id?: number[]; all_areas?: boolean; view_id?: number };

function appendScope(params: URLSearchParams, scope: ScopeParams): void {
  if (scope.view_id != null) {
    params.set('view_id', String(scope.view_id));
    return;
  }
  if (scope.all_areas) {
    params.set('all_areas', 'true');
    return;
  }
  for (const id of scope.area_id ?? []) {
    params.append('area_id', String(id));
  }
}

export function buildQuery(
  base: Record<string, string | number | boolean | undefined>,
  scope?: ScopeParams,
): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(base)) {
    if (value !== undefined) params.set(key, String(value));
  }
  if (scope) appendScope(params, scope);
  const qs = params.toString();
  return qs ? `?${qs}` : '';
}

/** Set by `sw.ts` on any response it served from its own cache instead of
 * the network.
 *
 * ⚠️ `Today` has no offline gate by design (`OfflineGate` covers `Growth`
 * and Area pages only), so a cached Today is pixel-identical to a live
 * one — a phone showing two-day-old gauges looked exactly like a phone
 * showing this morning's (ticket 80). The service worker is the only
 * layer that knows which it served; this is how that fact reaches the
 * UI. */
const FROM_CACHE_HEADER = 'x-lv-from-cache';

/** Which API reads are currently being served from the service worker's
 * cache rather than the network, and when each of those copies was
 * originally fetched.
 *
 * ⚠️ **Per-URL, not a single last-seen flag.** `Today` issues about six
 * reads in parallel. A single flag set by whichever response landed last
 * was meaningless: one cached gauge followed by five live reads cleared
 * itself instantly, so the banner never appeared for the exact situation
 * it exists for — a partly-stale page. A read is stale until a *live*
 * response for that same URL replaces it.
 *
 * ⚠️ Module-level rather than React state: `request` is a plain function
 * called from every hook, and threading a return channel through all of
 * them would change ten signatures to carry one fact that is global
 * anyway. */
const cachedReads = new Map<string, number>();
const cacheListeners = new Set<() => void>();

/** ⚠️ A **primitive** (epoch ms, or `null`), never a `Date` or a
 * recomputed object. `useSyncExternalStore` compares snapshots by
 * identity, so a fresh object each call would look like a change on every
 * render and loop forever. Held in a variable and only reassigned when it
 * genuinely moves. */
let cacheSnapshot: number | null = null;

export function servedFromCacheAt(): number | null {
  return cacheSnapshot;
}

export function subscribeToCacheState(fn: () => void): () => void {
  cacheListeners.add(fn);
  return () => {
    cacheListeners.delete(fn);
  };
}

function noteCacheState(url: string, res: Response): void {
  const marker = res.headers.get(FROM_CACHE_HEADER);
  if (marker) {
    const parsed = marker === '1' ? Date.now() : new Date(marker).getTime();
    cachedReads.set(url, Number.isNaN(parsed) ? Date.now() : parsed);
  } else if (!cachedReads.delete(url)) {
    return; // a live read that was already live -- nothing moved
  }
  // The oldest stale copy on the page is the honest thing to report: it
  // is the worst the user is looking at, not the most flattering.
  const next = cachedReads.size === 0 ? null : Math.min(...cachedReads.values());
  if (next === cacheSnapshot) return;
  cacheSnapshot = next;
  for (const fn of cacheListeners) fn();
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    // ⚠️ Review-fix note: an explicit `Accept: application/json` is what
    // lets `api.py`'s SPA fallback tell an API call apart from real
    // browser navigation to the same path -- `/areas` is both a React
    // Router page AND the `GET /areas` API route (`lib/areasApi.ts`),
    // a genuine namespace collision. Without this
    // header, every unmatched GET (including a genuinely-missing API
    // route) silently returned the SPA shell as a 200 instead of a real
    // 404.
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  noteCacheState(path, res);
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new ApiError(body || res.statusText, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'PATCH', body: body ? JSON.stringify(body) : undefined }),
  /** `PUT /sessions/{id}/rir` (ticket 107d) is this file's first PUT --
   * every earlier partial write used PATCH. Added rather than reused,
   * since PATCH/PUT are not interchangeable and the training API's own
   * route decorator says PUT. */
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'PUT', body: body ? JSON.stringify(body) : undefined }),
  delete: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
};

/** Polled by `useReachability` to infer the client-side-only
 * `unreachable` state (api_routes/empty_state.py's own docstring: a
 * response's *absence*, never a response body, is that signal). */
export async function pingHealth(): Promise<boolean> {
  try {
    const res = await fetch('/health', { cache: 'no-store' });
    return res.ok;
  } catch {
    return false;
  }
}
