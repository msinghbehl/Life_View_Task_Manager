import './forms.css';
import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { versionApi, type SupersedePayload } from '../../lib/gapApi';
import { formatShort, nextBoundary, todayIso } from '../../lib/dates';
import { ApiError } from '../../lib/apiClient';

interface SupersedeSheetProps {
  entityKind: 'habit' | 'allowance';
  entityId: number;
  field: SupersedePayload['field'];
  currentValue: string;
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
export function SupersedeSheet({ entityKind, entityId, field, currentValue, granularity, onClose }: SupersedeSheetProps) {
  const queryClient = useQueryClient();
  const [value, setValue] = useState(currentValue);
  const effectiveFrom = nextBoundary(todayIso(), granularity);

  const mutation = useMutation({
    mutationFn: () => versionApi.supersede(entityKind, entityId, { field, value }),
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
