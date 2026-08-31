import './curation.css';
import '../ui/layout.css';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useAreas } from '../../hooks/useAreas';
import { sweepApi } from '../../lib/gapApi';
import { Button } from '../ui/Button';
import { EmptyState } from '../ui/EmptyState';
import { ApiError } from '../../lib/apiClient';

/**
 * The Sweep preview (story 30-32) — the one operation that overwrites
 * correctly-classified data, so it is the only screen in this app that
 * shows a blast radius before committing to anything. ⚠️ Grouped by
 * **source** Area, collapsed by default, each group individually
 * opt-out-able, exactly **one** Apply action, and undo is **one** batch
 * call rather than a per-row reversal (story 32). ⚠️ Shows the XP moving
 * alongside the row counts (story 31) — a sweep can redraw a year of
 * `AreaShare`, and since there is no Ledger (LVTM-0026) the fold simply
 * re-reads, so the XP line here is the only place that re-attribution is
 * made visible before it happens.
 *
 * ⚠️ NOT_YET_ON_SERVER: `POST /sweep/preview`, `/sweep/apply`,
 * `/sweep/undo` (see lib/gapApi.ts::sweepApi).
 */
export function SweepPreview() {
  const navigate = useNavigate();
  const { data: areas } = useAreas();
  const [toAreaId, setToAreaId] = useState<number | ''>('');
  const [excluded, setExcluded] = useState<Set<number>>(new Set());
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [appliedBatch, setAppliedBatch] = useState<string | null>(null);

  const preview = useQuery({
    queryKey: ['sweep-preview', toAreaId],
    queryFn: () => sweepApi.preview(Number(toAreaId)),
    enabled: toAreaId !== '',
    retry: false,
  });

  const apply = useMutation({
    mutationFn: () => {
      if (!preview.data) throw new Error('No preview to apply.');
      return sweepApi.apply(preview.data.batch_id, Array.from(excluded));
    },
    onSuccess: () => setAppliedBatch(preview.data?.batch_id ?? null),
  });

  const undo = useMutation({
    mutationFn: (batchId: string) => sweepApi.undo(batchId),
    onSuccess: () => setAppliedBatch(null),
  });

  const toggleExpand = (areaId: number) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(areaId)) next.delete(areaId);
      else next.add(areaId);
      return next;
    });

  const toggleExclude = (areaId: number) =>
    setExcluded((prev) => {
      const next = new Set(prev);
      if (next.has(areaId)) next.delete(areaId);
      else next.add(areaId);
      return next;
    });

  const includedGroups = (preview.data?.groups ?? []).filter((g) => !excluded.has(g.from_area_id));
  const includedTotal = includedGroups.reduce((sum, g) => sum + g.count, 0);
  const includedXp = includedGroups.reduce((sum, g) => sum + g.xp, 0);

  return (
    <main className="page" data-testid="sweep-preview">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate('/areas')} aria-label="Back">
          ‹
        </button>
        <h1>Sweep preview</h1>
      </header>
      <div className="page__scroll">
        <section className="section">
          <div className="field">
            <label htmlFor="sweep-to-area">Re-attribute mis-filed items to</label>
            <select
              id="sweep-to-area"
              value={toAreaId}
              onChange={(e) => setToAreaId(e.target.value ? Number(e.target.value) : '')}
            >
              <option value="">Choose a target Area…</option>
              {areas?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
        </section>

        {appliedBatch && (
          <section className="section">
            <div className="sweep-applied" data-testid="sweep-applied">
              <p>Sweep applied.</p>
              <Button variant="secondary" onClick={() => undo.mutate(appliedBatch)} disabled={undo.isPending}>
                {undo.isPending ? 'Undoing…' : 'Undo entire sweep'}
              </Button>
            </div>
          </section>
        )}

        {toAreaId !== '' && !appliedBatch && (
          <section className="section">
            {preview.isError ? (
              <EmptyState
                kind="empty-and-broken"
                level="h2"
                title="Couldn't build a preview"
                body="The sweep preview route isn't live yet."
              />
            ) : !preview.data || preview.data.groups.length === 0 ? (
              <EmptyState
                kind="empty-and-complete"
                level="h2"
                title="Nothing to sweep"
                body="Every item is already correctly filed."
              />
            ) : (
              <>
                <div className="sweep-total" data-testid="sweep-total">
                  <span>
                    <strong className="num">{includedTotal}</strong> items
                  </span>
                  <span>
                    <strong className="num">{includedXp}</strong> XP moving
                  </span>
                </div>
                <ul className="sweep-groups">
                  {preview.data.groups.map((g) => (
                    <li key={g.from_area_id} className="sweep-group" data-excluded={excluded.has(g.from_area_id)}>
                      <div className="sweep-group__head">
                        <label className="sweep-group__toggle">
                          <input
                            type="checkbox"
                            checked={!excluded.has(g.from_area_id)}
                            onChange={() => toggleExclude(g.from_area_id)}
                          />
                          {g.from_area_name} → {g.to_area_name}
                        </label>
                        <button type="button" className="sweep-group__expand" onClick={() => toggleExpand(g.from_area_id)}>
                          {g.count} items · {g.xp} XP {expanded.has(g.from_area_id) ? '▾' : '▸'}
                        </button>
                      </div>
                      {expanded.has(g.from_area_id) && (
                        <ul className="sweep-group__items">
                          {g.items.map((item) => (
                            <li key={item.id}>
                              <span className="row-name">{item.name}</span>
                              <span className="row-age num">{item.xp} XP</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  ))}
                </ul>
                {apply.isError && (
                  <p className="form-notice" role="alert">
                    {apply.error instanceof ApiError ? "Couldn't apply yet — try again shortly." : 'Something went wrong.'}
                  </p>
                )}
                <div className="form-actions">
                  <Button variant="primary" onClick={() => apply.mutate()} disabled={apply.isPending || includedGroups.length === 0}>
                    {apply.isPending ? 'Applying…' : `Apply sweep (${includedTotal} items)`}
                  </Button>
                </div>
              </>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
