import { useMemo, useState, type ReactNode } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Sheet } from '../ui/Sheet';
import { useAreas } from '../../hooks/useAreas';
import { useFilteredList, useGoalProgress, useRemainingGauge, useStreakPanel } from '../../hooks/useWidgets';
import { goalLinksApi, type LinkableKind } from '../../lib/goalLinksApi';
import type { GoalProgressItem } from '../../lib/types';
import './link-sheet.css';

const EVERYWHERE = { all_areas: true };
const OPEN_ITEMS = { status: 'Open', window: 'all' } as const;

type LinkSheetProps = { onClose: () => void } & (
  | { mode: 'goal'; goal: GoalProgressItem }
  | { mode: 'entity'; kind: LinkableKind; entityId: number; name: string }
);

interface Choice {
  id: string;
  title: string;
  sub: ReactNode;
  areaId: number;
  /** Everything the save needs to write this choice. */
  goalId: number;
  kind: LinkableKind;
  entityId: number;
}

const keyOf = (c: Pick<Choice, 'goalId' | 'kind' | 'entityId'>) => `${c.goalId}:${c.kind}:${c.entityId}`;

/** Link Habits/Allowances/Tasks to a Goal from either side (LVTM-0009: linking
 * is configuration, so it is a form, not a chat). Links cross Areas
 * (LVTM-0019); the Goal's own Area is listed first and other Areas carry
 * a tag. Save diffs the ticked set against the server's live links and
 * writes the difference, one call at a time.
 *
 * ⚠️ The baseline is read from the live Goal list on every render, never
 * snapshotted: after a partly failed save the diff is against what the
 * server now holds, so a retry writes only what is still missing. A
 * failure is shown, not swallowed. */
export function LinkSheet(props: LinkSheetProps) {
  const { onClose } = props;
  const { data: goals } = useGoalProgress(EVERYWHERE);
  const { data: habits } = useStreakPanel(EVERYWHERE, 'habit', 'today');
  const { data: gauges } = useRemainingGauge(EVERYWHERE);
  const { data: openItems } = useFilteredList(EVERYWHERE, OPEN_ITEMS);
  const { data: areas } = useAreas();
  const areaName = (id: number) => areas?.find((a) => a.id === id)?.name ?? `Area ${id}`;

  const goalList = useMemo(() => goals?.items ?? [], [goals]);
  const live = useMemo(() => {
    const set = new Set<string>();
    for (const g of goalList) {
      for (const h of g.linked.habits) set.add(`${g.goal_id}:habit:${h.id}`);
      for (const a of g.linked.allowances) set.add(`${g.goal_id}:allowance:${a.id}`);
      for (const t of g.linked.tasks) set.add(`${g.goal_id}:task:${t.id}`);
    }
    return set;
  }, [goalList]);

  const entityArea =
    props.mode === 'entity'
      ? [
          ...(habits?.items ?? []).map((h) => ({ k: 'habit', id: h.entity_id, area: h.area_id })),
          ...(gauges?.items ?? []).map((a) => ({ k: 'allowance', id: a.allowance_id, area: a.area_id })),
        ].find((e) => e.k === props.kind && e.id === props.entityId)?.area
      : undefined;

  const choices: Choice[] = useMemo(() => {
    if (props.mode === 'goal') {
      const g = props.goal;
      const base = { goalId: g.goal_id };
      // ⚠️ Open Tasks are offered; a Task already linked here stays listed even once Done,
      // so it can still be unticked. Ideas and Notes are not Tasks and never appear.
      const openTasks = (openItems?.items ?? []).filter((i) => i.kind === 'Task');
      const openIds = new Set(openTasks.map((t) => t.id));
      const taskSub = (due: string | null, done: boolean): ReactNode => (
        <>
          Task · {done ? 'done' : due ? 'due' : 'no date'}
          {due && <> <span className="num">{due}</span></>}
        </>
      );
      const taskChoices = [
        ...openTasks.map((t) => ({
          ...base, id: `t${t.id}`, title: t.body, areaId: t.area_id ?? g.area_id, kind: 'task' as const,
          entityId: t.id, sub: taskSub(t.due_date, false),
        })),
        ...g.linked.tasks.filter((t) => !openIds.has(t.id)).map((t) => ({
          ...base, id: `t${t.id}`, title: t.name, areaId: t.home_area_id, kind: 'task' as const,
          entityId: t.id, sub: taskSub(t.due_date, t.status === 'Done'),
        })),
      ];
      return [
        ...(habits?.items ?? []).map((h) => ({
          ...base, id: `h${h.entity_id}`, title: h.name, areaId: h.area_id, kind: 'habit' as const,
          entityId: h.entity_id,
          sub: h.cadence === 'week' ? `Habit · ${h.period_required}× a week` : 'Habit · daily',
        })),
        ...(gauges?.items ?? []).map((a) => ({
          ...base, id: `a${a.allowance_id}`, title: a.name, areaId: a.area_id, kind: 'allowance' as const,
          entityId: a.allowance_id,
          sub: `Allowance · ${a.direction === 'cap' ? 'cap' : 'floor'} per ${a.period}`,
        })),
        ...taskChoices,
      ].sort((x, y) => Number(y.areaId === g.area_id) - Number(x.areaId === g.area_id));
    }
    const { kind, entityId } = props;
    return goalList
      .map((g) => ({
        id: `g${g.goal_id}`, title: g.name, sub: g.kind === 'dated' ? 'Goal · dated' : 'Goal · open-ended',
        areaId: g.area_id, goalId: g.goal_id, kind, entityId,
      }))
      .sort((x, y) => Number(y.areaId === entityArea) - Number(x.areaId === entityArea));
  }, [props, habits, gauges, openItems, goalList, entityArea]);

  const [picked, setPicked] = useState<Set<string> | null>(null);
  const selected = picked ?? live;
  const home = props.mode === 'goal' ? props.goal.area_id : entityArea;

  const save = useMutation({
    mutationFn: async () => {
      for (const c of choices) {
        const want = selected.has(keyOf(c));
        const has = live.has(keyOf(c));
        if (want && !has) await goalLinksApi.link(c.goalId, c.kind, c.entityId);
        if (!want && has) await goalLinksApi.unlink(c.goalId, c.kind, c.entityId);
      }
    },
    onSuccess: onClose,
  });

  const title = props.mode === 'goal' ? `Link to ${props.goal.name}` : `Link ${props.name} to a goal`;
  const loading = !goals || (props.mode === 'goal' && (!habits || !gauges || !openItems));
  const changes = choices.filter((c) => selected.has(keyOf(c)) !== live.has(keyOf(c))).length;
  return (
    <Sheet open onClose={onClose} title={title}>
      <div className="link-sheet">
        <h2 className="link-sheet__title">{title}</h2>
        <p className="link-sheet__lead">
          {props.mode === 'goal'
            ? 'Linked items show inside this goal and nowhere else on the Area page.'
            : 'Pick the goals this serves. It will show inside each one.'}
        </p>
        {loading ? (
          <p className="link-sheet__lead">Loading…</p>
        ) : choices.length === 0 ? (
          <p className="link-sheet__lead">Nothing to link yet.</p>
        ) : (
          <ul className="link-sheet__list">
            {choices.map((c) => (
              <li key={c.id}>
                <label className="link-pick">
                  <input
                    type="checkbox"
                    checked={selected.has(keyOf(c))}
                    onChange={(e) => {
                      const next = new Set(selected);
                      if (e.target.checked) next.add(keyOf(c));
                      else next.delete(keyOf(c));
                      setPicked(next);
                    }}
                  />
                  <span className="link-pick__text">
                    {c.title}
                    <small>{c.sub}</small>
                  </span>
                  {c.areaId !== home && <span className="link-pick__tag">{areaName(c.areaId)}</span>}
                </label>
              </li>
            ))}
          </ul>
        )}
        {save.isError && (
          <p className="link-sheet__error" role="alert">
            Couldn't save every link: {save.error instanceof Error ? save.error.message : 'try again'}.
            Nothing is hidden, so check the list and save again.
          </p>
        )}
        <div className="link-sheet__buttons">
          <button type="button" className="link-sheet__save" disabled={save.isPending || changes === 0} onClick={() => save.mutate()}>
            {save.isPending ? 'Saving…' : 'Save links'}
          </button>
          <button type="button" className="link-sheet__cancel" onClick={onClose}>
            Cancel
          </button>
        </div>
      </div>
    </Sheet>
  );
}
