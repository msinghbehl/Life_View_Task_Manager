import { MutationCache, QueryClient } from '@tanstack/react-query';

/**
 * ⚠️ **Every write refreshes every read, here and nowhere else.** Every
 * number this API returns is a fold over the same append-only logs
 * (LVTM-0006, LVTM-0026): a Task completion moves the list, the Mark, the
 * XP and the Level; a Habit tick moves the streak, the gauge and Growth.
 * There is no key a write can safely skip, so a mutation never names
 * what it invalidates — this cache invalidates everything once it
 * settles.
 *
 * This replaced hand-typed per-mutation key lists. They were wrong three
 * ways: a key that matched nothing (73: `['widget']` for a list keyed
 * `['filtered-list', ...]`), a list that went stale as queries were added
 * (`refreshEverythingADayTouches` never named Areas, training or Growth's
 * month-by-month), and a mutation with no list at all (`CreateEntityForm`:
 * a new Habit stayed missing from its Area and Today until a reload).
 *
 * Optimistic updates (`onMutate` + `setQueryData` + rollback) stay in
 * their own hooks; they decide what the screen shows *before* the server
 * answers, which this does not.
 */
export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    mutationCache: new MutationCache({
      onSettled: () => client.invalidateQueries(),
    }),
    defaultOptions: {
      queries: {
        // Server state lives only in React Query's cache (this project's
        // own rule: never mirror a fold into a client store) -- a short
        // stale time keeps folded numbers close to fresh without
        // re-fetching on every render.
        staleTime: 10_000,
        retry: 1,
      },
    },
  });
  return client;
}
