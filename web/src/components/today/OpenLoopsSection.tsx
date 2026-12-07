import { EmptyState, EmptyStateFromServer, QuietNote, QuietWin } from '../ui/EmptyState';
import { useFilteredList } from '../../hooks/useWidgets';
import { TaskRow } from './TaskRow';

/**
 * Fourth in Today's fixed order. "Open loops" are dateless open Tasks
 * and captures that never got a `due_date` -- still real outstanding
 * work, just not clock-bound, so they render below the dated queue
 * rather than being folded into it (a dateless item sorting into "Due
 * today" would misreport when it's actually due). Truncates nothing
 * (LVTM-0021), same as every other Today section.
 *
 * ⚠️ Review-fix note: `status`/`sort` are now literal-union typed
 * (`../../lib/widgetApi`'s `FilteredListOpts`) after this component
 * originally shipped `status: 'open'` (lowercase) and `sort: 'created_at'`
 * (the real value is `'created'`) -- both 400'd against the real server
 * with no `isError` branch to catch it, so this section silently
 * rendered nothing in every real deployment.
 */
export function OpenLoopsSection() {
  const { data, isLoading, isError } = useFilteredList(
    { all_areas: true },
    { status: 'Open', window: 'dateless', sort: 'created' },
  );
  if (isLoading) return null;

  if (isError || !data) {
    return (
      <section className="section panel" aria-labelledby="open-loops-heading">
        <h2 className="eyebrow" id="open-loops-heading">
          <span>Anytime</span>
        </h2>
        <EmptyState kind="empty-and-broken" title="Couldn't load this" body="Open loops couldn't be fetched." />
      </section>
    );
  }

  return (
    <section className="section panel" aria-labelledby="open-loops-heading">
      <h2 className="eyebrow" id="open-loops-heading">
        <span>Anytime</span>
        <span className="n">{data.items.length}</span>
      </h2>
      {data.empty?.reason === 'empty-and-complete' ? (
        // ⚠️ The server's message repeats the title ("Nothing outstanding —
        // the queue is drained"), so the quiet line carries the title alone.
        <QuietWin text="Nothing outstanding" />
      ) : data.empty?.reason === 'empty-and-correct' && !data.empty.fix_action ? (
        // ⚠️ Same duplication as above: the server's "Nothing here yet."
        // repeated the card's own title, in a card taller than the rows it
        // stands in for. A quiet line says what will land here instead.
        <QuietNote title="Nothing here yet" body="Ideas, notes and dateless tasks you capture land here." />
      ) : data.empty ? (
        <EmptyStateFromServer
          reason={data.empty.reason}
          message={data.empty.message}
          fixAction={data.empty.fix_action}
        />
      ) : (
        <ul className="rows">
          {data.items.map((item) => (
            <TaskRow
              key={item.id}
              id={item.id}
              body={item.body}
              areaId={item.area_id}
              // ⚠️ This section is dateless *Items*, not only Tasks — an
              // Idea or a Note lives here too and never reaches Done
              // (it is promoted or deleted), so only a Task gets the
              // control.
              completable={item.kind === 'Task'}
            />
          ))}
        </ul>
      )}
    </section>
  );
}


