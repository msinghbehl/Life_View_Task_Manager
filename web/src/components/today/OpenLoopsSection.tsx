import { EmptyState, EmptyStateFromServer } from '../ui/EmptyState';
import { useFilteredList } from '../../hooks/useWidgets';
import { useAreaName } from '../../hooks/useAreas';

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
      <section className="section" aria-labelledby="open-loops-heading">
        <h2 className="eyebrow" id="open-loops-heading">
          <span>Open loops</span>
        </h2>
        <EmptyState kind="empty-and-broken" title="Couldn't load this" body="Open loops couldn't be fetched." />
      </section>
    );
  }

  return (
    <section className="section" aria-labelledby="open-loops-heading">
      <h2 className="eyebrow" id="open-loops-heading">
        <span>Open loops</span>
        <span className="n">{data.items.length}</span>
      </h2>
      {data.empty ? (
        <EmptyStateFromServer
          reason={data.empty.reason}
          message={data.empty.message}
          fixAction={data.empty.fix_action}
        />
      ) : (
        <ul className="rows">
          {data.items.map((item) => (
            <OpenLoopRow key={item.id} body={item.body} areaId={item.area_id} />
          ))}
        </ul>
      )}
    </section>
  );
}

function OpenLoopRow({ body, areaId }: { body: string; areaId: number | null }) {
  const areaName = useAreaName(areaId);
  return (
    <li>
      <span className="row-name">{body}</span>
      {areaId != null && <span className="row-area">{areaName}</span>}
    </li>
  );
}
