import './forms.css';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button } from '../ui/Button';
import { SupersedeSheet } from './SupersedeSheet';
import { CorrectSheet } from './CorrectSheet';
import { versionApi, type SupersedePayload } from '../../lib/versionsApi';

interface VersionManagerProps {
  entityKind: 'habit' | 'allowance';
  entityId: number;
  field: SupersedePayload['field'];
  currentValue: string;
  granularity: 'day' | 'week' | 'month';
  /** Present for an amount-valued field (an Allowance bound), absent for
   * a non-amount one (a Habit schedule). Decides whether the edit sheets
   * show a human decimal or the raw stored value -- see `SupersedeSheet`. */
  unit?: string;
}

/**
 * The version-history strip (story 29) plus its two edit entry points.
 * ⚠️ Supersede is always the first, primary-weight action shown; Correct
 * is reached only per-row from the strip, quieter every time (story 28).
 * Neither path is ever chosen for the caller based on the size of the
 * edit — both are always visible, all the time, and the human picks.
 */
export function VersionManager({ entityKind, entityId, field, currentValue, granularity, unit }: VersionManagerProps) {
  const [open, setOpen] = useState(false);
  const [supersedeOpen, setSupersedeOpen] = useState(false);
  const [correctingVersionId, setCorrectingVersionId] = useState<number | null>(null);

  const { data: history } = useQuery({
    queryKey: [`${entityKind}-versions`, entityId],
    queryFn: async () => {
      try {
        return await versionApi.history(entityKind, entityId);
      } catch {
        return [];
      }
    },
    enabled: open,
  });

  return (
    <div className="version-manager">
      <button type="button" className="version-strip__correct" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
        {open ? 'Hide history' : 'History'}
      </button>
      {open && (
        <>
          <ul className="version-strip" data-testid="version-history-strip">
            {(history ?? []).map((v) => (
              <li key={v.id} className="version-strip__row" data-current={v.current}>
                <span className="version-strip__date num">{v.effective_from}</span>
                <span className="version-strip__value">{v.value}</span>
                {!v.current && (
                  <button
                    type="button"
                    className="version-strip__correct"
                    onClick={() => setCorrectingVersionId(v.id)}
                  >
                    Correct
                  </button>
                )}
              </li>
            ))}
          </ul>
          <Button variant="primary" onClick={() => setSupersedeOpen(true)}>
            Supersede
          </Button>
        </>
      )}
      {supersedeOpen && (
        <SupersedeSheet
          entityKind={entityKind}
          entityId={entityId}
          field={field}
          currentValue={currentValue}
          granularity={granularity}
          unit={unit}
          onClose={() => setSupersedeOpen(false)}
        />
      )}
      {correctingVersionId != null && (
        <CorrectSheet
          entityKind={entityKind}
          entityId={entityId}
          versionId={correctingVersionId}
          currentValue={currentValue}
          unit={unit}
          onClose={() => setCorrectingVersionId(null)}
        />
      )}
    </div>
  );
}
