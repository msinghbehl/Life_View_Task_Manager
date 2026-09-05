import { EmptyStateFromServer } from '../ui/EmptyState';
import { useStreakPanel } from '../../hooks/useWidgets';

/**
 * `StreakPanel` at `window=today` returns a compact current-state
 * snapshot (`current_streak`/`shields_held`/`best_streak`), not a
 * period-outcomes strip — that richer view is `window=30d`, rendered on
 * the Area page instead (LVTM-0018: a widget never multiplies for a
 * time horizon). Today therefore shows the snapshot line, not the
 * mark strip the throwaway prototype mocked for illustration.
 */
export function HabitsSection() {
  const { data, isLoading } = useStreakPanel({ all_areas: true }, 'habit', 'today');
  if (isLoading || !data) return null;

  return (
    <section className="section" aria-labelledby="habits-heading">
      <h2 className="eyebrow" id="habits-heading">
        <span>Habits</span>
        <span className="n">{data.items.length}</span>
      </h2>
      {data.empty ? (
        <EmptyStateFromServer
          reason={data.empty.reason}
          message={data.empty.message}
          fixAction={data.empty.fix_action}
        />
      ) : (
        <ul className="rows">
          {data.items.map((h) => (
            <li key={h.entity_id}>
              <span className="row-name">{h.name}</span>
              {(h.shields_held ?? 0) > 0 && (
                <span className="row-badge" title="Shields held">
                  🛡 <span className="num">{h.shields_held}</span>
                </span>
              )}
              <span className="row-age num">{h.current_streak ?? 0}d</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
