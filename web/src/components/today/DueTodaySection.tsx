import { EmptyState, EmptyStateFromServer } from '../ui/EmptyState';
import { useFilteredList } from '../../hooks/useWidgets';
import { useAreaName } from '../../hooks/useAreas';

/**
 * Third in Today's fixed order (`gauges → habits → due today → open
 * loops → inbox row`, LVTM-0020). `FilteredList` at `status=Open,
 * window=today, sort=urgency` -- a Task due today, dateless Tasks
 * excluded by construction since `window=today` matches `due_date`
 * exactly (LVTM-0022's "a dateless Task completion earns no mark" is the
 * same rule read from the economy side). Truncates nothing (LVTM-0021):
 * no `+N more`, ever, however long the list runs.
 *
 * ⚠️ Review-fix note: `status`/`sort` are now literal-union typed
 * (`../../lib/widgetApi`'s `FilteredListOpts`) after this component
 * originally shipped `status: 'open'` (lowercase) and `sort: 'due_date'`
 * (not a real sort value) -- both 400'd against the real server and
 * this section rendered nothing at all, since there was no `isError`
 * branch to catch it. Both are fixed now.
 */
export function DueTodaySection() {
  const { data, isLoading, isError } = useFilteredList(
    { all_areas: true },
    { status: 'Open', window: 'today', sort: 'urgency' },
  );
  if (isLoading) return null;

  if (isError || !data) {
    return (
      <section className="section" aria-labelledby="due-today-heading">
        <h2 className="eyebrow" id="due-today-heading">
          <span>Due today</span>
        </h2>
        <EmptyState kind="empty-and-broken" title="Couldn't load this" body="Due-today Tasks couldn't be fetched." />
      </section>
    );
  }

  return (
    <section className="section" aria-labelledby="due-today-heading">
      <h2 className="eyebrow" id="due-today-heading">
        <span>Due today</span>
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
            <DueTodayRow key={item.id} id={item.id} body={item.body} areaId={item.area_id} />
          ))}
        </ul>
      )}
    </section>
  );
}

function DueTodayRow({ body, areaId }: { id: number; body: string; areaId: number | null }) {
  const areaName = useAreaName(areaId);
  return (
    <li>
      <span className="row-name">{body}</span>
      {areaId != null && <span className="row-area">{areaName}</span>}
    </li>
  );
}
