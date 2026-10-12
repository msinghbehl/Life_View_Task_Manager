import '../ui/layout.css';
import './area.css';
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Link } from 'react-router-dom';
import { GaugeRow } from '../ui/GaugeRow';
import { MeasureChart } from '../ui/MeasureChart';
import { StreakStrip } from '../ui/StreakStrip';
import { Heatmap } from '../ui/Heatmap';
import { EmptyState, EmptyStateFromServer } from '../ui/EmptyState';
import { LogEntrySheet, type LogEntryAllowanceChoice } from '../forms/LogEntrySheet';
import { VersionManager } from '../forms/VersionManager';
import {
  useGoalProgress,
  useHeatmap,
  useMeasureChart,
  useRemainingGauge,
  useStreakPanel,
} from '../../hooks/useWidgets';
import { useAreaName } from '../../hooks/useAreas';
import {
  bufferBandStart,
  loggedAmount,
  loggedFillFraction,
  type StreakPanelItem,
} from '../../lib/types';
import { todayIso, windowSince } from '../../lib/dates';
import { TrainEntryLink } from '../training/TrainEntryLink';
import { CoveragePanel } from './CoveragePanel';
import { UnavailableExercises } from './UnavailableExercises';

/**
 * ⚠️ ONE component for every Area (LVTM-0017) — `Fitness` and Area #7
 * render through this exact file pointed at different `area_id`s. There
 * are no bespoke Area pages; a new hand-written page here would reopen
 * that ADR. A review surface — the live "how much am I still allowed
 * today" gauge belongs to Today and the bot, which answer it faster
 * (ticket 28), so this page's gauge row is informational, not the
 * primary reason to visit.
 *
 * ⚠️ A page rendering two of seven sections must still look designed
 * (day one, when every Area is empty) — every section below renders its
 * own `EmptyState` rather than collapsing or hiding when its widget
 * returns nothing, so a two-of-seven-populated Area never reads as
 * broken.
 *
 * ⚠️ Review-fix note: the day-one/empty treatment originally had zero
 * create affordances anywhere on the page, leaving no in-context way to
 * create anything from a genuinely empty Area. The settled decision
 * (updates/shipped/21-empty-states-and-app-shell.md, D3) and
 * `prototypes/21-empty-states-and-app-shell.html`'s own day-one surface
 * both show "exactly one create affordance per section" (`+ Add a
 * Goal`/`+ Add a Habit`/etc, dashed chips). `CreateAffordance` below adds
 * this to the three genuinely-creatable entity sections (Allowances,
 * Habits, Goals) -- Discipline and Measured are secondary VIEWS of the
 * same Allowance/Goal rows shown above them, not separately-creatable
 * entities, so they deliberately don't get their own affordance (that
 * would just invite a duplicate).
 */
function CreateAffordance({ kind, areaId, label }: { kind: string; areaId: number; label: string }) {
  return (
    <Link to={`/create?kind=${kind}&area_id=${areaId}`} className="area-create-affordance">
      + {label}
    </Link>
  );
}
/** The number beside a Habit on an Area page. Mirrors Today's rule
 * (ticket 48): an n-per-week Habit shows its progress through the week,
 * because its streak stays 0 until the week is satisfied and "0" after a
 * gym visit reads as "that did not register". Returns an em dash while
 * the current-state call is still in flight, never a fabricated 0. */
function habitFigure(now: StreakPanelItem | undefined): string {
  if (!now) return '—';
  const done = now.period_done ?? 0;
  const required = now.period_required ?? 0;
  if (required === 0) return '—';
  if (now.cadence === 'week') return `${done}/${required}`;
  return `${done >= required ? '✓ ' : ''}${now.current_streak ?? 0}d`;
}

export function AreaPage() {
  const params = useParams<{ id: string }>();
  const navigate = useNavigate();
  const areaId = Number(params.id);
  const areaName = useAreaName(areaId);
  const scope = { area_id: [areaId] };

  const { data: gauges } = useRemainingGauge(scope);
  const { data: habitStreaks } = useStreakPanel(scope, 'habit', '30d');
  const { data: allowanceStreaks } = useStreakPanel(scope, 'allowance', '30d');
  // ⚠️ Two windows, deliberately. `30d` returns the marks strip and
  // `today` returns the current-state figures -- they are different
  // SHAPES from the same endpoint, which is LVTM-0018's whole point (the
  // window is the mode switch) and is asserted by
  // tests/test_api_window_mode_switch.py.
  //
  // This page was asking only for `30d` and then rendering
  // `{h.current_streak ?? 0}d`, a field that window never sends. Every
  // Habit therefore showed a confident "0d" however long its real streak
  // was, which read as "nothing I captured registered here". The `?? 0`
  // was what turned a missing field into a wrong number.
  const { data: habitNow } = useStreakPanel(scope, 'habit', 'today');
  const streakById = new Map((habitNow?.items ?? []).map((h) => [h.entity_id, h]));
  const { data: goals } = useGoalProgress(scope);
  const { data: measures } = useMeasureChart(scope);

  const today = todayIso();
  const since = windowSince(today, '30d', today);
  const { data: heatmap } = useHeatmap(scope, since, today);

  const [logSheetOpen, setLogSheetOpen] = useState(false);

  if (Number.isNaN(areaId)) {
    return (
      <main className="page">
        <EmptyState kind="empty-and-broken" level="h1" title="No such Area" body="This link doesn't point at a real Area." />
      </main>
    );
  }

  const allowanceChoices: LogEntryAllowanceChoice[] =
    gauges?.items.map((g) => ({ id: g.allowance_id, name: g.name, unit: g.unit })) ?? [];

  return (
    <main className="page" data-testid="area-page">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate('/areas')} aria-label="Back to Areas">
          ‹
        </button>
        <h1>{areaName}</h1>
      </header>
      <div className="page__scroll">
        {/* Ticket 107: the Fitness Area page's own named entry point into
            `/train` (LVTM-0017 -- this stays the one generic layout; the
            row itself renders nothing for any Area with no linked,
            active training Program, so five of six Areas show nothing
            extra here). */}
        <TrainEntryLink areaId={areaId} className="train-entry--area" withBlockReview />
        {/* Ticket 110: renders iff this Area has a live, active training
            Program (LVTM-0017) -- nothing extra for five of six Areas. */}
        <CoveragePanel areaId={areaId} />
        {/* Ticket 123: exercises flagged unavailable at this gym -- quiet,
            empty-renders-nothing. */}
        <UnavailableExercises areaId={areaId} />
        <section className="section" aria-labelledby="area-gauges-heading">
          <h2 className="eyebrow" id="area-gauges-heading">
            <span>Allowances</span>
            <span className="n">{gauges?.items.length ?? 0}</span>
          </h2>
          {gauges?.empty ? (
            <>
              <EmptyStateFromServer
                reason={gauges.empty.reason}
                message={gauges.empty.message}
                fixAction={gauges.empty.fix_action}
              />
              {gauges.empty.reason === 'empty-and-correct' && (
                <CreateAffordance kind="allowance" areaId={areaId} label="Add an Allowance" />
              )}
            </>
          ) : (
            <>
              <ul className="rows" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                {gauges?.items.map((g) => (
                  <li key={g.allowance_id} style={{ display: 'block', border: 'none', padding: 0 }}>
                    <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                      <GaugeRow
                        name={g.name}
                        remaining={g.remaining}
                        unit={g.unit}
                        period={g.period}
                        breached={g.breached}
                        pace={g.pace}
                        fillFraction={loggedFillFraction(g)}
                        logged={loggedAmount(g)}
                        buffer={g.buffer}
                        bufferBandStart={bufferBandStart(g)}
                        direction={g.direction}
                      />
                    </ul>
                    <VersionManager
                      entityKind="allowance"
                      entityId={g.allowance_id}
                      field="bound"
                      currentValue={String(g.bound)}
                      unit={g.unit}
                      granularity={g.period === 'day' ? 'day' : g.period === 'month' ? 'month' : 'week'}
                    />
                  </li>
                ))}
              </ul>
              <CreateAffordance kind="allowance" areaId={areaId} label="Add an Allowance" />
            </>
          )}
        </section>

        <section className="section" aria-labelledby="area-habits-heading">
          <h2 className="eyebrow" id="area-habits-heading">
            <span>Habits</span>
            <span className="n">{habitStreaks?.items.length ?? 0}</span>
          </h2>
          {habitStreaks?.empty ? (
            <>
              <EmptyStateFromServer
                reason={habitStreaks.empty.reason}
                message={habitStreaks.empty.message}
                fixAction={habitStreaks.empty.fix_action}
              />
              {habitStreaks.empty.reason === 'empty-and-correct' && (
                <CreateAffordance kind="habit" areaId={areaId} label="Add a Habit" />
              )}
            </>
          ) : (
            <>
              <ul className="rows">
                {habitStreaks?.items.map((h) => (
                  <li key={h.entity_id}>
                    <span className="row-name">{h.name}</span>
                    {h.period_outcomes && <StreakStrip outcomes={h.period_outcomes} />}
                    <span className="row-age num">{habitFigure(streakById.get(h.entity_id))}</span>
                  </li>
                ))}
              </ul>
              <CreateAffordance kind="habit" areaId={areaId} label="Add a Habit" />
            </>
          )}
        </section>

        <section className="section" aria-labelledby="area-allowance-streaks-heading">
          <h2 className="eyebrow" id="area-allowance-streaks-heading">
            <span>Discipline</span>
            <span className="n">{allowanceStreaks?.items.length ?? 0}</span>
          </h2>
          {allowanceStreaks?.empty ? (
            <EmptyStateFromServer
              reason={allowanceStreaks.empty.reason}
              message={allowanceStreaks.empty.message}
              fixAction={allowanceStreaks.empty.fix_action}
            />
          ) : (
            <ul className="rows">
              {allowanceStreaks?.items.map((a) => (
                <li key={a.entity_id}>
                  <span className="row-name">{a.name}</span>
                  {a.period_outcomes && <StreakStrip outcomes={a.period_outcomes} />}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="section" aria-labelledby="area-goals-heading">
          <h2 className="eyebrow" id="area-goals-heading">
            <span>Goals</span>
            <span className="n">{goals?.items.length ?? 0}</span>
          </h2>
          {goals?.empty ? (
            <>
              <EmptyStateFromServer
                reason={goals.empty.reason}
                message={goals.empty.message}
                fixAction={goals.empty.fix_action}
              />
              {goals.empty.reason === 'empty-and-correct' && (
                <CreateAffordance kind="goal" areaId={areaId} label="Add a Goal" />
              )}
            </>
          ) : (
            <>
              <ul className="rows">
                {goals?.items.map((g) => (
                  <li key={g.goal_id}>
                    <span className="row-name">{g.name}</span>
                    <span className="row-badge">{g.rung}</span>
                  </li>
                ))}
              </ul>
              <CreateAffordance kind="goal" areaId={areaId} label="Add a Goal" />
            </>
          )}
        </section>

        <section className="section" aria-labelledby="area-measures-heading">
          <h2 className="eyebrow" id="area-measures-heading">
            <span>Measured</span>
            <span className="n">{measures?.items.length ?? 0}</span>
          </h2>
          {measures?.empty ? (
            <EmptyStateFromServer
              reason={measures.empty.reason}
              message={measures.empty.message}
              fixAction={measures.empty.fix_action}
            />
          ) : (
            <ul className="rows">
              {measures?.items.map((m) => (
                <li key={m.goal_id} className="measure-row">
                  <span className="row-name">{m.name}</span>
                  {/* ⚠️ The chart replaces the bare current value, which
                      showed the Goal's START value whenever no Reading
                      existed — indistinguishable from a real measurement
                      that happened to equal it. */}
                  <MeasureChart
                    readings={m.readings}
                    unit={m.unit}
                    targetValue={m.target_value}
                    startValue={m.start_value}
                  />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="section" aria-labelledby="area-heatmap-heading">
          <h2 className="eyebrow" id="area-heatmap-heading">
            <span>Last 30 days</span>
          </h2>
          {heatmap?.items && heatmap.items.length > 0 ? (
            <Heatmap
              days={heatmap.items}
              onSelectDay={(day) => {
                if (day.date === today) setLogSheetOpen(true);
              }}
            />
          ) : (
            <EmptyState
              kind="empty-and-correct"
              title="No history yet"
              body="Nothing folds into a heatmap until this Area has a first logged day."
            />
          )}
        </section>
      </div>

      {logSheetOpen && (
        <LogEntrySheet areaAllowances={allowanceChoices} onClose={() => setLogSheetOpen(false)} />
      )}
    </main>
  );
}
