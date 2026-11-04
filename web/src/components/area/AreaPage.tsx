import '../ui/layout.css';
import './area.css';
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Heatmap } from '../ui/Heatmap';
import { EmptyState, EmptyStateFromServer } from '../ui/EmptyState';
import { LogEntrySheet, type LogEntryAllowanceChoice } from '../forms/LogEntrySheet';
import {
  useGoalProgress,
  useHeatmap,
  useMeasureChart,
  useRemainingGauge,
  useStreakPanel,
} from '../../hooks/useWidgets';
import { useAreaName, useAreas } from '../../hooks/useAreas';
import { todayIso, windowSince } from '../../lib/dates';
import { TrainEntryLink } from '../training/TrainEntryLink';
import { CoveragePanel } from './CoveragePanel';
import { UnavailableExercises } from './UnavailableExercises';
import { GoalBlock } from './GoalBlock';
import { AreaSummaryLine } from './AreaSummaryLine';
import { CreateAffordance, LooseAllowances, LooseHabits } from './LooseRows';
import type { RowLookup } from './areaRows';

const EVERYWHERE = { all_areas: true };

/**
 * ⚠️ ONE component for every Area (LVTM-0017) — `Fitness` and Area #7
 * render through this exact file pointed at different `area_id`s. There
 * are no bespoke Area pages; a new hand-written page here would reopen
 * that ADR. A review surface — the live "how much am I still allowed
 * today" gauge belongs to Today and the bot.
 *
 * ⚠️ A Goal absorbs what serves it (LVTM-0019): its chart, its linked
 * Habits and Allowances render inside its block and nowhere else on this
 * page. The Area-scoped widget reads already leave linked items out, so
 * "Habits" and "Allowances" below are exactly the loose ones. The Goal
 * block still needs the linked items' strips and gauges, which only the
 * all-Areas reads carry (an all-Areas surface renders no Goal block, so
 * nothing is absorbed there) — hence the second set of reads, joined by id.
 *
 * ⚠️ A page rendering two of its sections must still look designed (day
 * one, when every Area is empty), so the loose lists render their own
 * empty states instead of collapsing.
 *
 * ⚠️ Each creatable section (Goals, Habits, Allowances) carries exactly
 * one create affordance (updates/shipped/21 D3).
 */
export function AreaPage() {
  const params = useParams<{ id: string }>();
  const navigate = useNavigate();
  const areaId = Number(params.id);
  const areaName = useAreaName(areaId);
  const { data: areas } = useAreas();
  const scope = { area_id: [areaId] };

  const { data: gauges } = useRemainingGauge(scope);
  const { data: habitStreaks } = useStreakPanel(scope, 'habit', '30d');
  const { data: allowanceStreaks } = useStreakPanel(scope, 'allowance', '30d');
  // ⚠️ Two windows, deliberately (LVTM-0018): `30d` carries the strip and
  // `today` the current-state figures. Asking only for `30d` rendered a
  // confident "0d" for every Habit, because that window never sends a streak.
  const { data: habitNow } = useStreakPanel(scope, 'habit', 'today');
  const { data: goals } = useGoalProgress(scope);
  const { data: measures } = useMeasureChart(scope);

  const { data: allGauges } = useRemainingGauge(EVERYWHERE);
  const { data: allHabits30d } = useStreakPanel(EVERYWHERE, 'habit', '30d');
  const { data: allHabitsNow } = useStreakPanel(EVERYWHERE, 'habit', 'today');
  const { data: allAllowances30d } = useStreakPanel(EVERYWHERE, 'allowance', '30d');
  const { data: allAllowancesNow } = useStreakPanel(EVERYWHERE, 'allowance', 'today');

  const today = todayIso();
  const since = windowSince(today, '30d', today);
  const { data: heatmap } = useHeatmap(scope, since, today);

  const [logSheetOpen, setLogSheetOpen] = useState(false);

  // ⚠️ A well-formed id is not a real one: `/areas/9999` used to render
  // "Area 9999" over a page of empty sections, which reads as an Area with
  // nothing in it rather than a dead link. Wait for the list before deciding.
  if (Number.isNaN(areaId) || (areas !== undefined && !areas.some((a) => a.id === areaId))) {
    return (
      <main className="page">
        <EmptyState kind="empty-and-broken" level="h1" title="No such Area" body="This link doesn't point at a real Area." />
      </main>
    );
  }

  const lookup: RowLookup = {
    habitOutcomes: new Map((allHabits30d?.items ?? []).map((h) => [h.entity_id, h.period_outcomes ?? []])),
    habitNow: new Map((allHabitsNow?.items ?? []).map((h) => [h.entity_id, h])),
    allowanceOutcomes: new Map((allAllowances30d?.items ?? []).map((a) => [a.entity_id, a.period_outcomes ?? []])),
    allowanceNow: new Map((allAllowancesNow?.items ?? []).map((a) => [a.entity_id, a])),
    gauges: new Map((allGauges?.items ?? []).map((g) => [g.allowance_id, g])),
  };
  const measureById = new Map((measures?.items ?? []).map((m) => [m.goal_id, m]));
  const goalItems = goals?.items ?? [];
  const looseHabits = habitStreaks?.items ?? [];
  const looseGauges = gauges?.items ?? [];
  const linkedHabitIds = new Set(goalItems.flatMap((g) => g.linked.habits.map((h) => h.id)));
  const linkedAllowanceIds = new Set(goalItems.flatMap((g) => g.linked.allowances.map((a) => a.id)));

  const allowanceChoices: LogEntryAllowanceChoice[] =
    gauges?.items.map((g) => ({ id: g.allowance_id, name: g.name, unit: g.unit })) ?? [];
  const habitNowById = new Map((habitNow?.items ?? []).map((h) => [h.entity_id, h]));

  return (
    <main className="page" data-testid="area-page">
      <div className="page__scroll">
        <header className="page__head area-hero">
          <button type="button" className="area-hero__back" onClick={() => navigate('/areas')} aria-label="Back to Areas">
            <span aria-hidden="true">‹</span> Areas
          </button>
          <h1>{areaName}</h1>
        </header>
        <AreaSummaryLine
          areaId={areaId}
          goals={goalItems.length}
          habits={looseHabits.length + linkedHabitIds.size}
          allowances={looseGauges.length + linkedAllowanceIds.size}
          habitsNow={allHabitsNow?.items ?? []}
        />
        {/* Ticket 107/110/123: Fitness's own entry points into /train. Each
            renders nothing for an Area with no live, active Program
            (LVTM-0017) -- the one generic layout stays generic. */}
        <div className="panel-stack area-training">
          <TrainEntryLink areaId={areaId} className="train-entry--area" withBlockReview />
          <CoveragePanel areaId={areaId} />
          <UnavailableExercises areaId={areaId} />
        </div>
        <div className="area-cols">
          <div className="panel-stack area-col">
            {goals?.empty ? (
              <section className="section panel" aria-labelledby="area-goals-heading">
                <h2 className="eyebrow" id="area-goals-heading">
                  <span>Goals</span>
                  <span className="n">0</span>
                </h2>
                <EmptyStateFromServer
                  reason={goals.empty.reason}
                  message={goals.empty.message}
                  fixAction={goals.empty.fix_action}
                />
              </section>
            ) : (
              goalItems.map((g) => (
                <GoalBlock key={g.goal_id} goal={g} measure={measureById.get(g.goal_id)} lookup={lookup} />
              ))
            )}
            {(!goals?.empty || goals.empty.reason === 'empty-and-correct') && (
              <CreateAffordance kind="goal" areaId={areaId} label="Add a Goal" />
            )}
          </div>
          <div className="panel-stack area-col">
            <LooseHabits areaId={areaId} items={looseHabits} empty={habitStreaks?.empty} now={habitNowById} />
            <LooseAllowances
              areaId={areaId}
              gauges={looseGauges}
              empty={gauges?.empty}
              outcomes={new Map((allowanceStreaks?.items ?? []).map((a) => [a.entity_id, a.period_outcomes ?? []]))}
              now={lookup.allowanceNow}
            />
            <section className="section panel" aria-labelledby="area-heatmap-heading">
              <h2 className="eyebrow" id="area-heatmap-heading">
                <span>Last 30 days</span>
              </h2>
              {/* ⚠️ Scoped to this Area (the server honours one Area now).
                  It used to draw everyone's commitments, so a miss in
                  Fitness painted Finance's page too. */}
              <p className="area-caption">Everything in {areaName}</p>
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
        </div>
      </div>

      {logSheetOpen && (
        <LogEntrySheet areaAllowances={allowanceChoices} onClose={() => setLogSheetOpen(false)} />
      )}
    </main>
  );
}
