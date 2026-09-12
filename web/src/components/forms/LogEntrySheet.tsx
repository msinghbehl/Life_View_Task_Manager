import './forms.css';
import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { entryApi } from '../../lib/gapApi';
import { ApiError } from '../../lib/apiClient';
import { formatAmount, parseAmount } from '../../lib/units';
import { todayIso } from '../../lib/dates';

export interface LogEntryAllowanceChoice {
  id: number;
  name: string;
  unit: string;
}

interface LogEntrySheetProps {
  onClose: () => void;
  /** Preselected when raised from a specific gauge row on Today
   * (ticket 28 story 25). */
  allowanceId?: number;
  allowanceName?: string;
  allowanceUnit?: string;
  /** Offered as a picker when raised from an Area page's "today" heatmap
   * cell instead, where no single Allowance is already in view. */
  areaAllowances?: LogEntryAllowanceChoice[];
}

/**
 * A form, not a tile (ticket 28) -- raised from a gauge row's `+` button
 * or an Area page's today cell. Supports backdating (story 26): the date
 * field accepts any day up to and including today, never a future one,
 * and a backdated write here is a normal Entry, not the versioned
 * Correction/Backfill machinery (LVTM-0025) -- an Entry is an
 * append-only log row from day one, so logging it late changes nothing
 * about what kind of write it is.
 *
 * ⚠️ NOT_YET_ON_SERVER: `POST /entries` (see lib/gapApi.ts::entryApi).
 */
export function LogEntrySheet({
  onClose,
  allowanceId,
  allowanceName,
  allowanceUnit,
  areaAllowances,
}: LogEntrySheetProps) {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(allowanceId ?? null);
  const [amountText, setAmountText] = useState('');
  const [occurredOn, setOccurredOn] = useState(todayIso());
  const [note, setNote] = useState('');
  const [amountError, setAmountError] = useState<string | null>(null);

  const choices = areaAllowances ?? [];
  const unit =
    allowanceUnit ?? choices.find((c) => c.id === selectedId)?.unit ?? 'COUNT';
  const selectedName =
    allowanceName ?? choices.find((c) => c.id === selectedId)?.name ?? '';

  const mutation = useMutation({
    mutationFn: () => {
      if (selectedId == null) throw new Error('Pick what this Entry counts against first.');
      // ⚠️ Sends the RAW typed text, never `parseAmount`'s scaled integer.
      // `POST /entries` scales server-side through the Allowance's own
      // Unit (`api_routes/entries.py`: "amount arrives as a human-typed
      // decimal string"), so pre-scaling here scaled it twice and wrote
      // $33 as $3,300.00 — see
      // updates/shipped/72-bug-a-dollar-entry-was-scaled-twice.md.
      // `parseAmount` is still the client-side *validator* below; it is
      // deliberately not the thing that goes over the wire.
      return entryApi.log({
        allowance_ids: [selectedId],
        amount: amountText.trim(),
        occurred_on: occurredOn,
        note: note || undefined,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['remaining-gauge'] });
      queryClient.invalidateQueries({ queryKey: ['heatmap'] });
      onClose();
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setAmountError(null);
    try {
      parseAmount(amountText, unit);
    } catch {
      setAmountError(`That doesn't look like a valid amount for ${unit}.`);
      return;
    }
    mutation.mutate();
  };

  const isBackdated = occurredOn !== todayIso();

  return (
    <Sheet open onClose={onClose} title={`Log an entry${selectedName ? ` — ${selectedName}` : ''}`}>
      <p className="form-title">Log an entry</p>
      {selectedName && <p className="form-sub">Against {selectedName}</p>}
      <form className="form-body" onSubmit={handleSubmit}>
        {choices.length > 0 && allowanceId == null && (
          <div className="field">
            <label id="log-entry-target-label">What does this count against?</label>
            <div className="field-choice-list" role="radiogroup" aria-labelledby="log-entry-target-label">
              {choices.map((c) => (
                <label key={c.id}>
                  <input
                    type="radio"
                    name="allowance"
                    value={c.id}
                    checked={selectedId === c.id}
                    onChange={() => setSelectedId(c.id)}
                  />
                  {c.name}
                </label>
              ))}
            </div>
          </div>
        )}

        <div className="field field--amount">
          <label htmlFor="log-entry-amount">Amount ({unit.toLowerCase()})</label>
          <input
            id="log-entry-amount"
            type="text"
            inputMode="decimal"
            value={amountText}
            onChange={(e) => setAmountText(e.target.value)}
            placeholder={formatAmount(0, unit)}
            required
          />
          {amountError && <span className="field__error">{amountError}</span>}
        </div>

        <div className="field">
          <label htmlFor="log-entry-date">Date</label>
          <input
            id="log-entry-date"
            type="date"
            value={occurredOn}
            max={todayIso()}
            onChange={(e) => setOccurredOn(e.target.value)}
            required
          />
          {isBackdated && (
            <span className="field__hint">Backdated — recorded as though logged on this day.</span>
          )}
        </div>

        <div className="field">
          <label htmlFor="log-entry-note">Note (optional)</label>
          <textarea
            id="log-entry-note"
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>

        {mutation.isError && (
          <p className="form-notice" role="alert">
            {mutation.error instanceof ApiError
              ? "Couldn't save this entry — try again shortly."
              : mutation.error instanceof Error
                ? mutation.error.message
                : "Couldn't save this entry."}
          </p>
        )}

        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={mutation.isPending || selectedId == null}>
            {mutation.isPending ? 'Saving…' : 'Save entry'}
          </Button>
        </div>
      </form>
    </Sheet>
  );
}
