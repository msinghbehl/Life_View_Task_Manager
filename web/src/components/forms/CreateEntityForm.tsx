import './forms.css';
import '../ui/layout.css';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { useAreas } from '../../hooks/useAreas';
import { entityApi, type CreateEntityPayload, type EntityKindForCreate } from '../../lib/entitiesApi';
import { Button } from '../ui/Button';
import { missingField, saveErrorText } from './createFormValidity';

// Index == value sent to the server, which stores weekdays in
// `date.weekday()` numbering (Mon=0..Sun=6, `core/habits.py`) -- this
// order must match that, not calendar display convention.
const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/**
 * The deep-linked create form (`?from=<item id>&kind=habit`, ticket 28's
 * hardest UI constraint) — arrives cold from a Telegram chat link with
 * no surrounding navigation, so it renders **outside** `ShellLayout`
 * (no bottom nav, no theme toggle chrome fighting for thumb space) and
 * must be usable in one screen on a phone.
 *
 * ⚠️ RESOLUTION of the one-screen-vs-permanent-fields tension (ticket 28
 * names this "the design problem" and asks it be resolved deliberately,
 * not fought around):
 *   1. The permanent fields (`direction`, `period`, `schedule_kind`) are
 *      NOT split into a separate wizard step — that would break the
 *      one-screen constraint the cold-arrival context demands.
 *   2. Instead, each permanent field is visually tagged with a small
 *      "Permanent" badge inline, so the cost is legible at the exact
 *      point of decision rather than buried in a disclosure elsewhere.
 *   3. A single, unmissable warning banner sits directly above those
 *      fields (not scattered per-field) naming the archive-and-recreate
 *      consequence once, in plain language.
 *   4. Save stays disabled until an explicit "I understand these three
 *      are permanent" checkbox is ticked — one deliberate extra tap
 *      that gates the irreversible fields without adding a screen or a
 *      route. This is friction placed exactly where LVTM-0024/0025 says
 *      the cost actually lives, not spread thin across the whole form.
 * A dateless Task or a Goal carries none of the three permanent fields,
 * so it skips the banner and checkbox entirely — friction is scoped to
 * the entities that actually have something irreversible to set.
 *
 * This route is also reached warm, in-app (an Area page's "+ Add"
 * affordance links here with `area_id` so the picker doesn't have to be
 * re-chosen) — so the post-save screen offers "Add another" and "Go to
 * Area" rather than assuming Telegram is the only place to return to;
 * the close-this-tab hint only shows when `from_item_id` marks a genuine
 * cold arrival from a chat link.
 */
export function CreateEntityForm() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const fromItemId = params.get('from');
  const initialKind = (params.get('kind') as EntityKindForCreate | null) ?? 'habit';
  // ⚠️ Review-fix note: an Area page's per-section "+ Add" affordance
  // (D3's settled decision, `AreaPage.tsx`) links here with `area_id` so
  // the Area doesn't have to be re-picked — arriving cold from a chat
  // link (no `area_id`) still defaults to the picker's empty option.
  const initialAreaId = params.get('area_id');

  const { data: areas } = useAreas();
  const [kind, setKind] = useState<EntityKindForCreate>(initialKind);
  const [name, setName] = useState('');
  const [areaId, setAreaId] = useState<number | ''>(initialAreaId ? Number(initialAreaId) : '');
  const [direction, setDirection] = useState<'cap' | 'floor'>('cap');
  const [period, setPeriod] = useState<'day' | 'week' | 'month'>('week');
  const [scheduleKind, setScheduleKind] = useState<'weekday_set' | 'n_per_week'>('weekday_set');
  const [weekdays, setWeekdays] = useState<number[]>([]);
  const [nPerWeek, setNPerWeek] = useState(3);
  const [amount, setAmount] = useState('');
  const [unit, setUnit] = useState('COUNT');
  const [acknowledged, setAcknowledged] = useState(false);
  const [saved, setSaved] = useState(false);

  const hasPermanentFields = kind === 'habit' || kind === 'allowance';

  const mutation = useMutation({
    mutationFn: () => {
      const payload: CreateEntityPayload = {
        from_item_id: fromItemId ? Number(fromItemId) : undefined,
        kind,
        name,
        area_id: Number(areaId),
      };
      if (kind === 'allowance') {
        payload.direction = direction;
        payload.period = period;
        payload.amount = amount;
        payload.unit = unit;
      }
      if (kind === 'habit') {
        payload.schedule_kind = scheduleKind;
        if (scheduleKind === 'weekday_set') payload.weekdays = weekdays;
        else payload.n_per_week = nPerWeek;
      }
      return entityApi.create(payload);
    },
    onSuccess: () => setSaved(true),
  });

  const missing = missingField({ kind, scheduleKind, weekdays, nPerWeek, amount });
  const canSave =
    name.trim().length > 0 &&
    areaId !== '' &&
    (!hasPermanentFields || acknowledged) &&
    missing == null &&
    !mutation.isPending;

  // Clears the one-off fields (name, amount, schedule specifics) but
  // keeps Kind/Area as they were -- the common case coming out of a
  // save is "one more like that one", not starting over from scratch.
  const addAnother = () => {
    setName('');
    setAmount('');
    setWeekdays([]);
    setNPerWeek(3);
    setAcknowledged(false);
    mutation.reset();
    setSaved(false);
  };

  const areaName = areas?.find((a) => a.id === areaId)?.name;

  if (saved) {
    return (
      <main className="page standalone-page create-form-page">
        <div className="form-body" style={{ paddingTop: 40, textAlign: 'center' }}>
          <h1 className="form-title">Saved</h1>
          <p className="form-sub">
            {name || 'Your ' + kind} {areaName ? `added to ${areaName}` : 'saved'}.
          </p>
          <div className="form-actions" style={{ justifyContent: 'center', marginTop: 24 }}>
            <Button type="button" variant="secondary" onClick={addAnother}>
              Add another {kind}
            </Button>
            <Button
              type="button"
              variant="primary"
              onClick={() => navigate(areaId !== '' ? `/areas/${areaId}` : '/areas')}
            >
              {areaName ? `Go to ${areaName}` : 'Go to Areas'}
            </Button>
          </div>
          {fromItemId && (
            <p className="form-sub" style={{ marginTop: 20 }}>
              Or close this tab to go back to Telegram.
            </p>
          )}
        </div>
      </main>
    );
  }

  return (
    <main className="page standalone-page create-form-page" data-testid="create-entity-form">
      <h1 className="form-title">New {kind}</h1>
      <p className="form-sub">
        {fromItemId ? `Promoted from a captured message (#${fromItemId})` : 'Created directly'}
      </p>
      <form
        className="form-body"
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate();
        }}
      >
        <div className="field">
          <label htmlFor="entity-kind">Kind</label>
          <select id="entity-kind" value={kind} onChange={(e) => setKind(e.target.value as EntityKindForCreate)}>
            <option value="habit">Habit</option>
            <option value="allowance">Allowance</option>
            <option value="goal">Goal</option>
            <option value="task">Task</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="entity-name">Name</label>
          <input id="entity-name" type="text" value={name} onChange={(e) => setName(e.target.value)} required />
        </div>

        <div className="field">
          <label htmlFor="entity-area">Area</label>
          <select
            id="entity-area"
            value={areaId}
            onChange={(e) => setAreaId(e.target.value ? Number(e.target.value) : '')}
            required
          >
            <option value="">Choose an Area…</option>
            {areas?.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </div>

        {hasPermanentFields && (
          <>
            <div className="perm-warning">
              <span aria-hidden="true">⚠</span>
              <span>
                <strong>Direction, period and schedule are permanent.</strong> Once this{' '}
                {kind === 'habit' ? 'Habit' : 'Allowance'} is created they cannot be edited — getting one
                wrong means archiving it and creating a new one from scratch.
              </span>
            </div>

            {kind === 'allowance' && (
              <>
                <div className="field">
                  <label htmlFor="entity-direction">
                    Direction <span className="row-badge">Permanent</span>
                  </label>
                  <select
                    id="entity-direction"
                    value={direction}
                    onChange={(e) => setDirection(e.target.value as 'cap' | 'floor')}
                  >
                    <option value="cap">Cap — spend down from a bound</option>
                    <option value="floor">Floor — build up to a bound</option>
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="entity-period">
                    Period <span className="row-badge">Permanent</span>
                  </label>
                  <select id="entity-period" value={period} onChange={(e) => setPeriod(e.target.value as 'day' | 'week' | 'month')}>
                    <option value="day">Daily</option>
                    <option value="week">Weekly</option>
                    <option value="month">Monthly</option>
                  </select>
                </div>
                <div className="field field--amount">
                  <label htmlFor="entity-amount">Bound amount</label>
                  <input
                    id="entity-amount"
                    type="text"
                    inputMode="decimal"
                    value={amount}
                    onChange={(e) => setAmount(e.target.value)}
                    required
                  />
                </div>
                <div className="field">
                  <label htmlFor="entity-unit">Unit</label>
                  <select id="entity-unit" value={unit} onChange={(e) => setUnit(e.target.value)}>
                    {/* Every member of core.units.Unit -- an option missing
                        here is a unit you cannot create an Allowance in. */}
                    <option value="USD">USD</option>
                    <option value="POUNDS">Pounds</option>
                    <option value="CALORIES">Calories</option>
                    <option value="MINUTES">Minutes</option>
                    <option value="GRAMS">Grams</option>
                    <option value="FLUID_OUNCES">Fluid ounces</option>
                    <option value="COUNT">Count</option>
                  </select>
                </div>
              </>
            )}

            {kind === 'habit' && (
              <>
                <div className="field">
                  <label htmlFor="entity-schedule-kind">
                    Schedule kind <span className="row-badge">Permanent</span>
                  </label>
                  <select
                    id="entity-schedule-kind"
                    value={scheduleKind}
                    onChange={(e) => setScheduleKind(e.target.value as 'weekday_set' | 'n_per_week')}
                  >
                    <option value="weekday_set">Specific weekdays</option>
                    <option value="n_per_week">N times per week</option>
                  </select>
                </div>
                {scheduleKind === 'weekday_set' ? (
                  <div className="field">
                    <label id="weekday-set-label">Which days</label>
                    <div className="chiprow" role="group" aria-labelledby="weekday-set-label">
                      {WEEKDAY_LABELS.map((label, i) => (
                        <button
                          type="button"
                          key={i}
                          className="chip"
                          aria-pressed={weekdays.includes(i)}
                          onClick={() =>
                            setWeekdays((prev) =>
                              prev.includes(i) ? prev.filter((d) => d !== i) : [...prev, i],
                            )
                          }
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="field">
                    <label htmlFor="entity-n-per-week">Times per week</label>
                    <input
                      id="entity-n-per-week"
                      type="number"
                      min={1}
                      max={7}
                      value={nPerWeek}
                      onChange={(e) => setNPerWeek(Number(e.target.value))}
                    />
                  </div>
                )}
              </>
            )}

            <div className="field-choice-list" style={{ marginBottom: 16 }}>
              <label>
                <input type="checkbox" checked={acknowledged} onChange={(e) => setAcknowledged(e.target.checked)} />
                I understand direction, period and schedule can't be changed later.
              </label>
            </div>
          </>
        )}

        {mutation.isError && <p className="form-notice" role="alert">{saveErrorText(mutation.error)}</p>}
        {missing && <p className="section-hint">{missing}</p>}

        <div className="form-actions">
          <Button type="submit" variant="primary" disabled={!canSave}>
            {mutation.isPending ? 'Saving…' : `Create ${kind}`}
          </Button>
        </div>
      </form>
    </main>
  );
}
