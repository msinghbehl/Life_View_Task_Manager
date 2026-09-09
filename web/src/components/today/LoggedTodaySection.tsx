import '../ui/layout.css';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { entriesApi, type EntryRow } from '../../lib/gapApi';
import { formatAmount } from '../../lib/units';
import { todayIso } from '../../lib/dates';

/**
 * What was actually logged today, row by row (ticket 62).
 *
 * ⚠️ A gauge answers "how much is left" and says nothing about which
 * rows produced it. A food resolved to the wrong entry — a chicken
 * breast logged at 110 cal instead of 190, twice — is invisible until
 * the total looks wrong, and by then there is no way to find the row
 * that caused it. This is the audit view: it exists to be checked
 * against what you remember eating.
 *
 * Collapsed by default, like the other horizons, because it is a review
 * surface rather than something you act on.
 */
export function LoggedTodaySection() {
  const [open, setOpen] = useState(false);
  const today = todayIso();
  const { data } = useQuery({
    queryKey: ['widget', 'entries', today],
    queryFn: () => entriesApi.listOn(today),
  });

  if (!data || data.length === 0) return null;

  // ⚠️ Group CONSECUTIVE rows sharing a note, not all rows sharing one.
  //
  // One food writes one Entry *per unit* (ticket 34 D2 — an Entry carries
  // a single amount and unit), so a banana is two Entries with two ids
  // and the same note, written back to back. Grouping by id alone showed
  // every food twice; grouping by note alone merged two bananas eaten
  // hours apart into one row reading "121 cal · 1 g · 121 cal · 1 g".
  //
  // Keying on `created_at` does not work either: the two Entries are
  // written sequentially and their timestamps differ by milliseconds.
  //
  // The endpoint orders by entry id, so the Entries of one capture are
  // always adjacent — a run is exactly "logged together", which is the
  // thing being grouped.
  const groups: { key: string; label: string; parts: EntryRow[] }[] = [];
  for (const row of data) {
    const last = groups[groups.length - 1];
    if (last && row.note != null && last.label === row.note) {
      last.parts.push(row);
    } else {
      groups.push({
        key: `${row.id}`,
        label: row.note ?? row.allowance_name,
        parts: [row],
      });
    }
  }

  return (
    <section className="section" aria-labelledby="logged-today-heading">
      <h2 className="eyebrow" id="logged-today-heading">
        <button
          type="button"
          className="eyebrow__toggle"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <span className="eyebrow__caret" aria-hidden="true">
            {open ? '▾' : '▸'}
          </span>
          Logged today
        </button>
        <span className="n">{groups.length}</span>
      </h2>
      {open && (
        <ul className="rows">
          {groups.map(({ key, label, parts }) => (
            <li key={key}>
              <span className="row-name">{label}</span>
              <span className="row-age num">
                {parts.map((p) => amountLabel(p)).join(' · ')}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** ⚠️ `formatAmount` already appends the unit's own suffix (`' cal'`,
 * `' g'`, `' oz'` — see `units.ts`'s SUFFIX map), so a label added here
 * printed "190 cal cal". It needs nothing. */
function amountLabel(part: EntryRow): string {
  return formatAmount(part.amount, part.unit);
}
