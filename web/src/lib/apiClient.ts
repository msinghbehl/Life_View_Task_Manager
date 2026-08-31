/**
 * The one fetch layer every hook goes through.
 *
 * `api.py` serves this frontend's build from the same origin (phase 7's
 * static-mount job — see the repo-root `api.py` diff), so every call here
 * is a same-origin relative path; `vite.config.ts` proxies the same paths
 * to a local `uvicorn` during `npm run dev`.
 *
 * ⚠️ Read this before adding a call: phase 6 (ticket 27) shipped a
 * **read-mostly** API. The only write routes that exist are
 * `POST/DELETE /views` and `PATCH /pinning/{kind}/{id}`. Ticket 28 (this
 * phase) asks for UI that creates entities, logs Entries, supersedes/
 * corrects Versions, backfills, sweeps and curates Motivation — none of
 * which has a server route yet. Those calls below are marked
 * `NOT_YET_ON_SERVER` and will 404 against the real API; the UI they back
 * is still built and screenshot-tested (Playwright mocks the response),
 * per this phase's own report to the human maintainer. Do not silently
 * invent `core`/`api_routes` behaviour to make them "work" — that is
 * explicitly out of scope for this phase. Each gap call still performs a
 * real `fetch` against its documented, sensibly-named route (rather than
 * short-circuiting client-side) so Playwright can mock the response and
 * the surface stays screenshot-able; against a real, undeployed backend
 * it 404s like any other missing route and the mutation UI shows a plain
 * "couldn't save" notice.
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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    // ⚠️ Review-fix note: an explicit `Accept: application/json` is what
    // lets `api.py`'s SPA fallback tell an API call apart from real
    // browser navigation to the same path -- `/areas` is both a React
    // Router page AND a planned `GET /areas` API route (see
    // `lib/gapApi.ts`), a genuine namespace collision. Without this
    // header, every unmatched GET (including a genuinely-missing API
    // route) silently returned the SPA shell as a 200 instead of a real
    // 404.
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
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
