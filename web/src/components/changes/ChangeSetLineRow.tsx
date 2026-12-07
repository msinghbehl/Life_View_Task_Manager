import type { ChangeSetLine, ReasonSource } from '../../lib/changeSetsApi';
import { formatMonthDay } from '../../lib/dates';

const SOURCE_TAG: Record<ReasonSource, string> = {
  log: 'your log',
  chat: 'you said',
  standing_fact: 'standing fact',
};

interface ChangeSetLineRowProps {
  line: ChangeSetLine;
  busy: boolean;
  onToggle: (selected: boolean) => void;
}

/** One line of a Change set. The impact leads: it is computed by the app,
 * the one part of the screen the agent cannot soften (LVTM-0042). A
 * deselected line dims but stays, so the whole proposal is always visible. */
export function ChangeSetLineRow({ line, busy, onToggle }: ChangeSetLineRowProps) {
  const fact = line.cited_fact;
  return (
    <li className="cs-line" data-selected={line.selected ? 'yes' : 'no'} data-testid={`cs-line-${line.position}`}>
      <div className="cs-line__body">
        <span className="cs-line__kind">{line.kind.replace(/_/g, ' ')}</span>
        <p className="cs-line__impact">{line.shown_impact}</p>
        <p className="cs-line__reason">
          <span className={`cs-line__source cs-line__source--${line.reason_source}`}>
            {SOURCE_TAG[line.reason_source]}
            {fact && ` · ${formatMonthDay(fact.said_on)}`}
          </span>{' '}
          {line.reason}
        </p>
        {fact && <blockquote className="cs-line__quote">“{fact.quote}”</blockquote>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={line.selected}
        aria-label={`Include line ${line.position}`}
        className="cs-line__switch"
        disabled={busy}
        onClick={() => onToggle(!line.selected)}
      >
        <span className="cs-line__track" aria-hidden="true"><span /></span>
      </button>
    </li>
  );
}
