import './forms.css';
import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { versionApi, type SupersedePayload } from '../../lib/gapApi';
import { formatShort, nextBoundary, todayIso } from '../../lib/dates';
import { ApiError } from '../../lib/apiClient';
import { formatAmountForInput, parseAmount } from '../../lib/units';

interface SupersedeSheetProps {
  entityKind: 'habit' | 'allowance';
  entityId: number;
  field: SupersedePayload['field'];
  currentValue: string;
  /** Set for an amount-valued field (an Allowance bound), absent for a
   * non-amount one (a Habit schedule). ⚠️ Amounts cross the wire as
   * scaled integers (LVTM-0007: $100.00 is `10000`), so without this the
   * input showed a raw `10000` where a human reads a price, and sent
   * whatever was typed unscaled -- someone entering `150` meaning $150
   * would have set the bound to $1.50. */
  unit?: string;
  /** The smallest unit this field divides into — decides the next
   * boundary (CONTEXT.md's own definition), never chosen by how big the
   * edit is (LVTM-0025). */
  granularity: 'day' | 'week' | 'month';
  onClose: () => void;
}

/**
 * ⚠️ Superseding is the DEFAULT, ordinary edit path (ticket 28 story 27)
 * — always reached directly, always primary-weight (`Button` variant
 * `primary`), and its confirmation always states the real computed
 * effective date rather than a vague "soon." ⚠️ Nothing here reads the
 * size of the value change to decide anything — the effective date comes
 * from `nextBoundary`, a pure function of today's date and the field's
 * granularity alone.
 *
 * ⚠️ NOT_YET_ON_SERVER: `POST /{kind}s/{id}/versions` (lib/gapApi.ts).
 */
export function SupersedeSheet({ entityKind, entityId, field, currentValue, granularity, unit, onClose }: SupersedeSheetProps) {
  const queryClient = useQueryClient();
  const [value, setValue] = useState(
    unit ? formatAmountForInput(Number(currentValue), unit) : currentValue,
  );
  const effectiveFrom = nextBoundary(todayIso(), granularity);

  const mutation = useMutation({
    // ⚠️ Scaled back to the stored integer before it leaves. The input
    // holds what a human typed ('150'); the wire wants `15000`.
    mutationFn: () =>
      versionApi.supersede(entityKind, entityId, {
        field,
        value: unit ? String(parseAmount(value, unit)) : value,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [`${entityKind}-versions`, entityId] });
      onClose();
    },
  });

  return (
    <Sheet open onClose={onClose} title="Supersede">
      <p className="form-title">Change {field}</p>
      <div className="form-body">
        <div className="effective-date-banner" data-testid="supersede-effective-date">
          Takes effect tomorrow, <strong>{formatShort(effectiveFrom)}</strong>. Everything up to then
          keeps judging against the current value.
        </div>
        <div className="field field--amount">
          <label htmlFor="supersede-value">New value</label>
          <input id="supersede-value" type="text" value={value} onChange={(e) => setValue(e.target.value)} />
        </div>
        {mutation.isError && (
          <p className="form-notice" role="alert">
            {mutation.error instanceof ApiError
              ? "Couldn't save yet — try again shortly."
              : 'Something went wrong.'}
          </p>
        )}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="button" variant="primary" onClick={() => mutation.mutate()} disabled={mutation.isPending}>
            {mutation.isPending ? 'Saving…' : 'Supersede'}
          </Button>
        </div>
      </div>
    </Sheet>
  );
}
