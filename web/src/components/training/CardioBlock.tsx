import { useState } from 'react';
import { boutLine, prescriptionLine } from '../../lib/boutEntry';
import type { Bout, SessionCardioBlock } from '../../lib/cardioApi';
import { EditBoutSheet } from './EditBoutSheet';
import { LogBoutSheet } from './LogBoutSheet';

interface CardioBlockProps {
  block: SessionCardioBlock;
  sessionId: number;
  /** A finished Session: adding is a Backfill and editing a Correction (D4). */
  finished: boolean;
}

/**
 * One cardio prescription in a Session (ticket 176 D3/D4): `Zone 2 · 25–35 min`,
 * the Slot's notes, then each logged Bout, tappable to correct or remove. It
 * renders after the strength blocks and moves no set count.
 */
export function CardioBlock({ block, sessionId, finished }: CardioBlockProps) {
  const { prescribed_bout: prescribed, bouts } = block;
  const [editing, setEditing] = useState<Bout | null>(null);
  const [adding, setAdding] = useState(false);
  const name = prescribed.exercise_name;

  return (
    <li className="training-exercise cardio-block" data-complete={bouts.length > 0 ? 'yes' : 'no'}>
      <div className="training-exercise__head">
        <span className="training-exercise__name">{name}</span>
      </div>
      <p className="training-exercise__target num">{prescriptionLine(prescribed)}</p>
      {prescribed.notes && <p className="cardio-block__notes">{prescribed.notes}</p>}
      {bouts.length > 0 && (
        <ul className="cardio-block__bouts" aria-label={`${name} bouts`}>
          {bouts.map((bout) => (
            <li key={bout.id}>
              <button
                type="button"
                className="cardio-bout"
                aria-label={`Edit bout ${boutLine(bout)}`}
                onClick={() => setEditing(bout)}
              >
                <span className="num">{boutLine(bout)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="cardio-block__add" onClick={() => setAdding(true)}>
        {finished ? `Add a ${name} bout` : `Log ${name}`}
      </button>
      {adding && (
        <LogBoutSheet sessionId={sessionId} prescribed={prescribed} backfill={finished} onClose={() => setAdding(false)} />
      )}
      {editing && (
        <EditBoutSheet
          bout={editing}
          exerciseName={name}
          context={prescriptionLine(prescribed)}
          correction={finished}
          onClose={() => setEditing(null)}
        />
      )}
    </li>
  );
}
