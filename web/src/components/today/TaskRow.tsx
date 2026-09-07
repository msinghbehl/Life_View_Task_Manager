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
export function TaskRow({ id, body, areaId, completable }: TaskRowProps) {
  const areaName = useAreaName(areaId);
  const queryClient = useQueryClient();
  const complete = useMutation({
    mutationFn: () => itemsApi.complete(id),
    // Both the due-today list and the dateless one can contain this row,
    // and completing it changes the heatmap and XP folds too, so refetch
    // the widgets rather than surgically removing one row.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['widget'] }),
  });

  return (
    <li data-done={complete.isPending ? 'pending' : 'no'}>
      {completable ? (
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
