import './forms.css';
import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { versionApi } from '../../lib/gapApi';
import { ApiError } from '../../lib/apiClient';

interface CorrectSheetProps {
  entityKind: 'habit' | 'allowance';
  entityId: number;
  versionId: number;
  currentValue: string;
  onClose: () => void;
}

/**
 * ⚠️ Correcting is a SEPARATE, deliberately QUIETER action (story 28) —
 * reached only from a version-history row's own small "Correct" link
 * (never from the same button as Supersede), and rendered with `Button`
 * variant `secondary` (Button.tsx's own instruction: never equal visual
 * weight to the primary edit path). Claiming the past was wrong is an
 * in-place edit with no "effective date" framing at all — there is
 * nothing to phase in, because a Correction asserts the record was
 * always wrong, not that it changes going forward.
 *
 * ⚠️ NOT_YET_ON_SERVER: `PATCH /{kind}s/{id}/versions/{versionId}`.
 */
export function CorrectSheet({ entityKind, entityId, versionId, currentValue, onClose }: CorrectSheetProps) {
  const queryClient = useQueryClient();
  const [value, setValue] = useState(currentValue);

  const mutation = useMutation({
    mutationFn: () => versionApi.correct(entityKind, entityId, { version_id: versionId, value }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [`${entityKind}-versions`, entityId] });
      onClose();
    },
  });

  return (
    <Sheet open onClose={onClose} title="Correct a past value">
      <p className="form-title">Correct this record</p>
      <p className="form-sub">
        This says the past value was always wrong — not that it's changing from here on. Use Supersede
        instead for an ordinary retune.
      </p>
      <div className="form-body">
        <div className="field field--amount">
          <label htmlFor="correct-value">Corrected value</label>
          <input id="correct-value" type="text" value={value} onChange={(e) => setValue(e.target.value)} />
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
          <Button type="button" variant="secondary" onClick={() => mutation.mutate()} disabled={mutation.isPending}>
            {mutation.isPending ? 'Saving…' : 'Correct'}
          </Button>
        </div>
      </div>
    </Sheet>
  );
}
