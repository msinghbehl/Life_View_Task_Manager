import '../ui/layout.css';
import '../ui/panel.css';
import '../forms/forms.css';
import './training-sheets.css';
import './card-editor.css';
import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { EmptyState } from '../ui/EmptyState';
import { Button } from '../ui/Button';
import { SlotEditSheet } from './SlotEditSheet';
import { CardioSlotEditSheet } from './CardioSlotEditSheet';
import { CardioSlotList } from './CardioSlotList';
import { previewParts } from './targetLine';
import { useTrainingPrograms } from '../../hooks/useTraining';
import { useProgramNext, useReorderSlots } from '../../hooks/useCardEdit';
import type { NextCard, NextSlot } from '../../lib/cardEditApi';

type Editing = { cardId: number; slotId: number | null; cardio: boolean } | null;

/** `ids` with the one at `index` swapped with its neighbour `by` away. */
function moved(ids: number[], index: number, by: -1 | 1): number[] {
  const next = [...ids];
  [next[index], next[index + by]] = [next[index + by], next[index]];
  return next;
}

interface SlotRowProps {
  slot: NextSlot;
  canUp: boolean;
  canDown: boolean;
  onEdit: () => void;
  onMove: (by: -1 | 1) => void;
}

function SlotRow({ slot, canUp, canDown, onEdit, onMove }: SlotRowProps) {
  const [shape, weight] = previewParts(slot, '· opens at');
  const figuresId = `slot-${slot.id}-figures`;
  return (
    <li className="card-editor__slot">
      <button
        type="button"
        className="card-editor__row"
        aria-label={`Edit ${slot.exercise_name}`}
        aria-describedby={figuresId}
        onClick={onEdit}
      >
        <span className="row-name">{slot.exercise_name}</span>
        <span className="card-editor__figures num" id={figuresId}>
          <span>{shape}</span> <span>{weight}</span>
        </span>
      </button>
      <span className="card-editor__moves">
        <button
          type="button"
          className="card-editor__move"
          aria-label={`Move ${slot.exercise_name} up`}
          disabled={!canUp}
          onClick={() => onMove(-1)}
        >
          ↑
        </button>
        <button
          type="button"
          className="card-editor__move"
          aria-label={`Move ${slot.exercise_name} down`}
          disabled={!canDown}
          onClick={() => onMove(1)}
        >
          ↓
        </button>
      </span>
    </li>
  );
}

function CardPanel({ card, onEdit }: { card: NextCard; onEdit: (slotId: number | null, cardio: boolean) => void }) {
  const reorder = useReorderSlots();
  const ids = card.slots.map((s) => s.id);
  const headingId = `card-${card.id}-heading`;
  const move = (index: number, by: -1 | 1) => reorder.mutate({ cardId: card.id, slotIds: moved(ids, index, by) });
  return (
    <section className="section panel card-editor" aria-labelledby={headingId}>
      <h2 className="eyebrow" id={headingId}>
        <span>{card.name}</span>
        <span className="n">{card.slots.length + card.cardio_slots.length}</span>
      </h2>
      <ol className="rows card-editor__slots">
        {card.slots.map((slot, index) => (
          <SlotRow
            key={slot.id}
            slot={slot}
            canUp={index > 0 && !reorder.isPending}
            canDown={index < card.slots.length - 1 && !reorder.isPending}
            onEdit={() => onEdit(slot.id, false)}
            onMove={(by) => move(index, by)}
          />
        ))}
      </ol>
      {reorder.isError && <p className="row-error">Couldn't move it — try again.</p>}
      <Button
        variant="secondary"
        className="card-editor__add"
        aria-label={`Add exercise to ${card.name}`}
        onClick={() => onEdit(null, false)}
      >
        Add exercise
      </Button>
      <CardioSlotList card={card} onEdit={(slotId) => onEdit(slotId, true)} />
    </section>
  );
}

/**
 * `/train/program` (ticket 153): every live Card of the Program in ring
 * order, each with its Slots as the next Session opens them. Configuration,
 * so it lives in the web UI (LVTM-0009); `/train` stays the act surface and
 * links here quietly. An open Session keeps its own frozen list (LVTM-0032),
 * and an edit made now beats its result (D4, ticket 129 D1).
 */
export function CardEditorPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const requested = Number(searchParams.get('program_id')) || null;
  const { data: programs, isLoading: programsLoading } = useTrainingPrograms();
  const live = (programs ?? []).filter((p) => !p.deleted && p.active);
  const program = requested ? live.find((p) => p.id === requested) : live[0];
  const { data, isLoading, isError } = useProgramNext(program?.id);
  const [editing, setEditing] = useState<Editing>(null);

  const card = editing && data?.cards.find((c) => c.id === editing.cardId);
  const strength = card && !editing?.cardio;
  const slot = strength && editing?.slotId != null ? card.slots.find((s) => s.id === editing.slotId) : null;
  const cardioSlot =
    card && editing?.cardio && editing.slotId != null ? card.cardio_slots.find((s) => s.id === editing.slotId) : null;

  return (
    <main className="page standalone-page" data-testid="card-editor-page">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate(-1)} aria-label="Back">
          ‹
        </button>
        <h1>Edit cards</h1>
      </header>
      <div className="page__scroll">
        {programsLoading || isLoading ? (
          <p className="section-hint card-editor__hint">Loading…</p>
        ) : isError ? (
          <EmptyState kind="empty-and-broken" level="h2" title="Couldn't load this" body="The Program's cards couldn't be fetched." />
        ) : !program || !data ? (
          <EmptyState kind="empty-and-correct" level="h2" title="No training Program yet" body="There are no cards to edit." />
        ) : (
          <div className="panel-stack">
            {data.session_open && (
              <p className="training-numpad__banner card-editor__open" role="note">
                A session is open. Changes start with the next one.
              </p>
            )}
            {data.cards.map((c) => (
              <CardPanel key={c.id} card={c} onEdit={(slotId, cardio) => setEditing({ cardId: c.id, slotId, cardio })} />
            ))}
          </div>
        )}
      </div>
      {card && editing?.cardio && (cardioSlot || editing.slotId == null) && (
        <CardioSlotEditSheet
          key={`cardio-${card.id}-${editing.slotId ?? 'add'}`}
          card={card}
          slot={cardioSlot ?? null}
          onClose={() => setEditing(null)}
        />
      )}
      {card && strength && (slot || editing?.slotId == null) && (
        <SlotEditSheet
          key={`${card.id}-${editing?.slotId ?? 'add'}`}
          card={card}
          slot={slot ?? null}
          onClose={() => setEditing(null)}
        />
      )}
    </main>
  );
}
