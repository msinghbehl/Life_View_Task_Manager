import { useStandingFacts } from '../../hooks/useChangeSets';
import { formatMonthDay } from '../../lib/dates';

/** What the agent remembers about you (ticket 169), collapsed at the foot of
 * `/changes`. Read-only on purpose: a fact is retired by a Change set line
 * you approve, never by a button here. */
export function RememberedFacts() {
  const { data: facts } = useStandingFacts();
  if (!facts || facts.length === 0) return null;

  return (
    <details className="section panel cs-remembered" data-testid="cs-remembered">
      <summary className="cs-remembered__summary">
        Remembered <span className="num">{facts.length}</span>
      </summary>
      <ul className="cs-remembered__list">
        {facts.map((fact) => (
          <li key={fact.id} className="cs-remembered__fact">
            <p className="cs-remembered__statement">{fact.statement}</p>
            <blockquote className="cs-line__quote">“{fact.quote}”</blockquote>
            <p className="cs-remembered__date">you said, {formatMonthDay(fact.said_on)}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}
