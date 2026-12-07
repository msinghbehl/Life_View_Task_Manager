import './coverage-panel.css';
import { useState } from 'react';
import type { CoverageCardio, CoverageWindow } from '../../lib/coverageTypes';
import { useCoverage, useSwapSuggestion, useTrainingPrograms } from '../../hooks/useTraining';
import { Figures } from '../training/Figures';

const WINDOWS: CoverageWindow[] = ['7d', '30d'];

const STATUS_LABEL: Record<string, string> = {
  below_mv: 'BELOW MV',
  maintaining: 'MAINTAINING',
  in_band: 'IN BAND',
  above_mav: 'ABOVE MAV',
  unbanded: 'SUPPORT',
};

/** The Cardio row in minutes, from the band's current numbers (ticket 179
 * D7): MV/MEV/MAV are set counts, and mean nothing for minutes. */
function cardioLabel({ status, band }: CoverageCardio): string {
  if (status === 'below_mv') return `below ${band.mv} min`;
  if (status === 'maintaining') return `below ${band.mev} min`;
  if (status === 'above_mav') return `above ${band.mav} min`;
  return 'in band';
}

/** `weekly_sets` renders to one decimal place -- a secondary-muscle
 * contribution is routinely a `.5`, and truncating it to an integer
 * would silently hide the one convention (ADR 0035) this whole panel is
 * required to keep visible. */
/** `today`, `3d ago`, `never` -- recency, never coloured by age (158 D2). */
export function formatAgo(days: number | null): string {
  if (days === null) return 'never';
  return days === 0 ? 'today' : `${days}d ago`;
}

function formatSets(value: number): string {
  return value.toFixed(1);
}

/** Exact on the server; whole minutes on screen (ticket 178 D3). */
function formatMinutes(value: number): string {
  return `${Math.round(value)} min`;
}

interface SwapOffersProps {
  muscle: string;
}

/** The ADR 0035 offer -- never a link, because nothing in this app can
 * yet apply it (see this ticket's own report: a Program-editing web
 * surface doesn't exist to deep-link into). Plain text, with equipment
 * named, so the user can go add the Slot themselves. */
function SwapOffers({ muscle }: SwapOffersProps) {
  const { data, isLoading } = useSwapSuggestion(muscle);
  if (isLoading) return <p className="coverage-panel__swap-status">Looking…</p>;
  if (!data || data.items.length === 0) {
    return (
      <p className="coverage-panel__swap-status">
        No available-equipment exercise trains {muscle} as a primary muscle right now.
      </p>
    );
  }
  return (
    <ul className="coverage-panel__swap-list">
      {data.items.map((item) => (
        <li key={item.id}>
          <span className="coverage-panel__swap-name">{item.name}</span>
          {item.equipment && <span className="coverage-panel__swap-equipment">{item.equipment}</span>}
        </li>
      ))}
    </ul>
  );
}

interface CoveragePanelProps {
  areaId: number;
}

/**
 * Ticket 110's own review panel -- renders **iff** the Area has a live,
 * active training Program, exactly as a Goal block renders iff there is
 * a Goal (LVTM-0017: no bespoke Area page, this is the generic layout's
 * one new section). One component serves both `7d` and `30d`
 * (LVTM-0018 -- the window is the mode switch, never a second widget).
 *
 * ⚠️ No data gate (unlike ticket 70's prose coach): one Session in, this
 * correctly renders "chest 2.0 sets, everything else 0" rather than
 * hiding until some threshold of history exists -- `core.training.coverage_logged`
 * itself needs no gate, so neither does this panel.
 */
export function CoveragePanel({ areaId }: CoveragePanelProps) {
  const { data: programs } = useTrainingPrograms();
  const program = programs?.find((p) => !p.deleted && p.active && p.area_id === areaId);
  const [window, setWindow] = useState<CoverageWindow>('7d');
  const [expandedMuscle, setExpandedMuscle] = useState<string | null>(null);
  const { data } = useCoverage(program?.id, window);

  if (!program) return null;

  return (
    <section className="section panel coverage-panel" aria-labelledby="coverage-heading">
      <h2 className="eyebrow" id="coverage-heading">
        <span>Coverage</span>
        <span className="n">{data ? data.items.length : ''}</span>
      </h2>
      <div className="coverage-panel__window" role="radiogroup" aria-label="Coverage window">
        {WINDOWS.map((w) => (
          <button
            key={w}
            type="button"
            role="radio"
            aria-checked={w === window}
            onClick={() => setWindow(w)}
          >
            {w}
          </button>
        ))}
      </div>
      {data && (
        <>
          <ul className="rows coverage-panel__rows">
            {data.items.map((item) => (
              <li key={item.muscle} data-status={item.status}>
                <span className="coverage-panel__who">
                  <span className="row-name coverage-panel__muscle">{item.muscle}</span>
                  <span className="num coverage-panel__ago">{formatAgo(item.days_since)}</span>
                </span>
                <span className="row-badge coverage-panel__badge" data-status={item.status}>
                  {STATUS_LABEL[item.status] ?? item.status}
                </span>
                <span className="num coverage-panel__sets">{formatSets(item.weekly_sets)}</span>
                {item.status === 'below_mv' && (
                  <button
                    type="button"
                    className="coverage-panel__swap-toggle"
                    aria-expanded={expandedMuscle === item.muscle}
                    onClick={() =>
                      setExpandedMuscle(expandedMuscle === item.muscle ? null : item.muscle)
                    }
                  >
                    swap?
                  </button>
                )}
                {expandedMuscle === item.muscle && (
                  <div className="coverage-panel__swap">
                    <SwapOffers muscle={item.muscle} />
                  </div>
                )}
              </li>
            ))}
            <li data-status={data.cardio.status} className="coverage-panel__cardio">
              <span className="coverage-panel__who">
                <span className="row-name">Cardio</span>
                <span className="num coverage-panel__ago">{formatAgo(data.cardio.days_since)}</span>
              </span>
              <span className="row-badge coverage-panel__badge" data-status={data.cardio.status}>
                {cardioLabel(data.cardio)}
              </span>
              <span className="num coverage-panel__sets">{formatMinutes(data.cardio.weekly_minutes)}</span>
            </li>
          </ul>
          <p className="section-hint coverage-panel__note">{data.secondary_weight_note}</p>
          <p className="section-hint coverage-panel__note">
            Cardio band: <Figures text={data.cardio.source} />
          </p>
        </>
      )}
    </section>
  );
}
