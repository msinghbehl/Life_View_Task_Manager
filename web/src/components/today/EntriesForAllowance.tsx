import { useQuery } from '@tanstack/react-query';
import { entriesEditApi } from '../../lib/entriesApi';
import { useVoidEntry } from '../../hooks/useCommitmentEdits';
import { formatAmount } from '../../lib/units';

interface EntriesForAllowanceProps {
  allowanceId: number;
  day: string;
}

/**
 * What was actually logged against one Allowance today, and the control
 * that takes a row back (ticket 90).
 *
 * ⚠️ The gauge row had `+` and nothing else. A mis-tap or a wrong
 * quantity could only be undone from a terminal, so the one affordance
 * on the row could only ever make the number bigger — the user's own
 * framing: *"we have the ability to quickly add but not to remove"*.
 *
 * ⚠️ Voiding is not deleting (LVTM-0002). `Remaining`, the Breach
 * verdict, the Mark and the XP are folds over this same log, so the
 * figures re-fold the moment a row goes (LVTM-0026) — there is no repair
 * step to run and nothing to reconcile afterwards.
 */
export function EntriesForAllowance({ allowanceId, day }: EntriesForAllowanceProps) {
  // ⚠️ `day-entries` is in `useCommitmentEdits`' invalidation list, so
  // this list refreshes with the gauge above it rather than after it.
  const { data, isLoading } = useQuery({
    queryKey: ['day-entries', day],
    queryFn: () => entriesEditApi.onDay(day),
  });
  const voidEntry = useVoidEntry();

  if (isLoading) return <p className="entries-note">Loading…</p>;

  const mine = (data ?? []).filter((e) => e.allowance_id === allowanceId);
  if (mine.length === 0) {
    return <p className="entries-note">Nothing logged against this today.</p>;
  }

  return (
    <ul className="entries-list">
      {mine.map((e) => (
        <li key={e.id}>
          <span className="entries-list__amount num">{formatAmount(e.amount, e.unit)}</span>
          <span className="entries-list__note">{e.note ?? ''}</span>
          <button
            type="button"
            className="entries-list__void"
            aria-label={`Remove this ${formatAmount(e.amount, e.unit)} entry`}
            disabled={voidEntry.isPending}
            onClick={() => voidEntry.mutate(e.id)}
          >
            ×
          </button>
        </li>
      ))}
      {voidEntry.isError && (
        <li className="entries-note entries-note--bad" role="alert">
          Couldn&apos;t remove that — refresh and try again.
        </li>
      )}
    </ul>
  );
}
