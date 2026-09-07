import { useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { useAreas } from '../../hooks/useAreas';

interface KeepSheetProps {
  rawText: string;
  onCancel: () => void;
  onKeep: (payload: { kind: string; body: string; area_id: number | null }) => void;
}

/**
 * Manual triage for one held message: what is it, in which Area, and in
 * what words (ticket 49).
 *
 * ⚠️ The body is editable because the reason a message is sitting in the
 * Inbox at all is usually that the words as sent were not quite right.
 * The held row's own `raw_text` is left untouched by the server — this
 * edits what gets filed, never the record of what was actually said.
 *
 * ⚠️ No model call happens here. The person has already decided what the
 * thing is, which is exactly why this works on the API process while
 * `/retry` cannot (LVTM-0009: sorting your own inbox is configuring, and
 * re-classifying is an OpenRouter call only `bot.py` makes).
 */
export function KeepSheet({ rawText, onCancel, onKeep }: KeepSheetProps) {
  const { data: areas } = useAreas();
  const [body, setBody] = useState(rawText);
  const [kind, setKind] = useState('Note');
  const [areaId, setAreaId] = useState('');

  // `Unsorted` is never a choice you make by hand (LVTM-0003) — leaving
  // the field blank is what files there, exactly as an abstaining
  // classifier does.
  const placeable = (areas ?? []).filter((a) => a.name !== 'Unsorted');

  return (
    <Sheet open onClose={onCancel} title="Keep this">
      <p className="form-title">Keep this</p>
      <div className="form-body">
        <div className="field">
          <label htmlFor="keep-kind">What is it?</label>
          <select id="keep-kind" value={kind} onChange={(e) => setKind(e.target.value)}>
            {/* CONTEXT.md's own split: Task = will do, Idea = might do,
                Note = just know. */}
            <option value="Note">Note — just know</option>
            <option value="Task">Task — will do</option>
            <option value="Idea">Idea — might do</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="keep-body">Text</label>
          <textarea
            id="keep-body"
            rows={3}
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="keep-area">Area</label>
          <select id="keep-area" value={areaId} onChange={(e) => setAreaId(e.target.value)}>
            <option value="">Unsorted — decide later</option>
            {placeable.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </div>

        <div className="form-actions">
          <Button variant="quiet" onClick={onCancel}>
            Cancel
          </Button>
          <Button
            variant="primary"
            disabled={body.trim().length === 0}
            onClick={() =>
              onKeep({ kind, body: body.trim(), area_id: areaId === '' ? null : Number(areaId) })
            }
          >
            Keep
          </Button>
        </div>
      </div>
    </Sheet>
  );
}
