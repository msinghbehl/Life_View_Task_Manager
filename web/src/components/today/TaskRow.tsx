import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useAreaName } from '../../hooks/useAreas';
import { itemsApi } from '../../lib/gapApi';

interface TaskRowProps {
  id: number;
  body: string;
  areaId: number | null;
  /** Ideas and Notes never reach `Done` — they are promoted or deleted
   * — so they get no checkbox rather than one that always refuses. */
  completable: boolean;
  /** A finished Task stays on the page, ticked, rather than vanishing.
   * Disappearing is poor feedback — it reads as "did that work?" — and
   * the done count needs it present to be countable at all. */
  done?: boolean;
}

/**
 * One Task on `Today`, with the control that finishes it (ticket 50).
 *
 * ⚠️ Until now this row rendered text and an Area and nothing else, so
 * `Today` could list a Task due today and offer no way to close it. The
 * route it needed had never been built either — `api_routes/edit.py`
 * refused `PATCH item.status` and pointed at `core.items.complete_task`,
 * which nothing exposed.
 */
export function TaskRow({ id, body, areaId, completable, done = false }: TaskRowProps) {
  const areaName = useAreaName(areaId);
  const queryClient = useQueryClient();
  const complete = useMutation({
    mutationFn: () => itemsApi.complete(id),
    // Both the due-today list and the dateless one can contain this row,
    // and completing it changes the heatmap and XP folds too, so refetch
    // the widgets rather than surgically removing one row.
    //
    // ⚠️ These keys must match `hooks/useWidgets.ts` EXACTLY. This was
    // `['widget']`, which matched no list query at all (only
    // `NutritionTodaySection`'s unrelated `['widget','nutrition']`), so
    // the POST landed, nothing refetched, and the row stayed unticked
    // until a manual reload — the write looked lost when it wasn't. An
    // invalidation key is a hand-typed string with nothing to check it
    // against, so a typo here fails silently and only in the browser;
    // see updates/shipped/73-bug-completing-a-task-never-refreshed.md.
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['filtered-list'] }); // both task lists
      queryClient.invalidateQueries({ queryKey: ['heatmap'] }); // the day's Mark
      queryClient.invalidateQueries({ queryKey: ['progression-badge'] }); // Level/XP
      queryClient.invalidateQueries({ queryKey: ['gap'] }); // Growth's XP figures
      queryClient.invalidateQueries({ queryKey: ['widget', 'nutrition'] });
    },
  });

  return (
    <li className="task-row" data-done={done ? 'yes' : complete.isPending ? 'pending' : 'no'}>
      {done ? (
        <span className="task-check task-check--done" aria-label="Done">
          ✓
        </span>
      ) : completable ? (
        <button
          type="button"
          className="task-check"
          aria-label={`Mark "${body}" done`}
          disabled={complete.isPending}
          onClick={() => complete.mutate()}
        >
          {complete.isPending ? '…' : ''}
        </button>
      ) : (
        <span className="task-check task-check--none" aria-hidden="true" />
      )}
      <span className="row-name">{body}</span>
      {areaId != null && <span className="row-area">{areaName}</span>}
    </li>
  );
}
