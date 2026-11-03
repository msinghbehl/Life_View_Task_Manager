import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useAreaName } from '../../hooks/useAreas';
import { itemsApi } from '../../lib/itemsApi';
import { TickGlyph } from './TickGlyph';
import { tickClass, useJustDone } from './tickState';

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
 * Everything an Item row can change about itself: finish it (ticket 50)
 * or delete it (ticket 75).
 *
 * ⚠️ Until ticket 50 this row rendered text and an Area and nothing else,
 * so `Today` could list a Task due today and offer no way to close it.
 * The route it needed had never been built either — `api_routes/edit.py`
 * refused `PATCH item.status` and pointed at `core.items.complete_task`,
 * which nothing exposed. That refusal names **two** functions, and
 * ticket 75 closed the second: an Idea or a Note renders in `Anytime` by
 * design, correctly gets no completion control, and had neither of the
 * two actions it is supposed to have instead.
 */

export function TaskRow({ id, body, areaId, completable, done = false }: TaskRowProps) {
  const areaName = useAreaName(areaId);
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  const { justDone, markDone, reset } = useJustDone();

  const complete = useMutation({
    mutationFn: () => itemsApi.complete(id),
  });

  const remove = useMutation({
    mutationFn: () => itemsApi.remove(id),
  });

  return (
    <li className="task-row" data-done={done ? 'yes' : complete.isPending ? 'pending' : 'no'}>
      {done ? (
        <span className={tickClass(true, justDone)} role="img" aria-label="Done">
          <TickGlyph burst={justDone} onSettled={reset} />
        </span>
      ) : completable ? (
        <button
          type="button"
          className="task-check"
          aria-label={`Mark "${body}" done`}
          disabled={complete.isPending}
          onClick={() => complete.mutate(undefined, { onSuccess: markDone })}
        >
          {complete.isPending ? '…' : <TickGlyph burst={false} onSettled={reset} />}
        </button>
      ) : (
        /* ⚠️ The slot stays blank rather than holding the delete control.
         * A `×` in the checkbox column would read as a *failed* state next
         * to the `✓` of a finished one — and this project encodes
         * met/missed by shape (LVTM-0022), so a cross there is actively
         * misleading. Keeping the column blank also preserves the row
         * alignment the whole visual language depends on (LVTM-0028:
         * "gauges are rows and rows only scan if the digits align"). */
        <span className="task-check task-check--none" aria-hidden="true" />
      )}

      <span className="row-name">{body}</span>
      {areaId != null && <span className="row-area">{areaName}</span>}

      {/* ⚠️ Offered only where there is no competing control.
       *
       * `DELETE /items/{id}` accepts every kind — a Task captured by
       * mistake is deletable too, and completing one to clear it would
       * book a Mark and XP for work never done. But a Task already has
       * its checkbox, and putting a destructive control beside it on a
       * phone invites the mis-tap. An Idea or a Note has an empty action
       * slot, so the control is unambiguous there. Widening this to Tasks
       * is a one-line change if it turns out to be wanted. */}
      {!done && !completable && (
        <span className="row-actions">
          {confirmingDelete ? (
            <>
              <button
                type="button"
                className="row-del row-del--confirm"
                onClick={() => remove.mutate()}
                disabled={remove.isPending}
              >
                {remove.isPending ? 'Deleting…' : 'Delete'}
              </button>
              <button
                type="button"
                className="row-del row-del--cancel"
                onClick={() => setConfirmingDelete(false)}
                disabled={remove.isPending}
              >
                Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              className="row-del"
              aria-label={`Delete "${body}"`}
              onClick={() => setConfirmingDelete(true)}
            >
              ×
            </button>
          )}
        </span>
      )}

      {/* A 400 here is reachable in normal use — the bot may have deleted
       * this row while the page held a stale list — so it is reported,
       * never swallowed into a control that simply stops responding. */}
      {remove.isError && (
        <span className="row-error" role="alert">
          Couldn&apos;t delete this — refresh and try again.
        </span>
      )}
    </li>
  );
}
