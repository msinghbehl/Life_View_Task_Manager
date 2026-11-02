import { useQuery } from '@tanstack/react-query';
import { pauseApi } from '../../lib/freezeApi';

interface FreezeTrendProps {
  kind: 'habit' | 'allowance';
  entityId: number;
  thisMonth: number;
}

/**
 * How often this commitment has been frozen, by month (ticket 117).
 *
 * > *"Have a view on how many times I froze that habit, or allowance that
 * > month so that I can see a trend."*
 *
 * ⚠️ **This is what pays for the monthly reset.** The old count was a
 * trailing 30 days, which never cleared — it only dropped days off the
 * back, so "when does this reset?" had no answer. A calendar month
 * answers it and hands you a clean slate on the 1st: eight freezes on 30
 * September read as zero on 1 October, which is precisely the
 * save-from-slip-up softening ticket 98 refused to build.
 *
 * Showing the previous months beside the current one removes that, and
 * does it at the moment of the decision rather than in a report you
 * would have to go and find. A rising bar is a fact about you that the
 * 1st of the month cannot erase.
 *
 * ⚠️ Rendered only inside the confirm step, never on the resting row.
 * On the row it would be a permanent scoreboard of your worst habit —
 * ticket 98's count is meant to inform a choice, not to sit there
 * accusing.
 */
export function FreezeTrend({ kind, entityId, thisMonth }: FreezeTrendProps) {
  const { data } = useQuery({
    queryKey: ['pause-history', kind, entityId],
    queryFn: () => pauseApi.history(kind, entityId, 30),
  });

  const months = data?.months ?? [];
  // ⚠️ Nothing at all until there is something to say. A trend of six
  // zeroes is not a trend, and rendering it would train you to ignore
  // the strip before it ever carries information.
  if (thisMonth === 0 && months.every((m) => m.days === 0)) return null;

  const peak = Math.max(1, ...months.map((m) => m.days));
  return (
    <span className="freeze-trend" aria-label={`Frozen ${thisMonth} times this month`}>
      <span className="freeze-trend__count">{thisMonth} this month</span>
      <span className="freeze-trend__bars">
        {months.map((m) => (
          <span
            key={m.month}
            className="freeze-trend__bar"
            style={{ ['--h' as string]: `${Math.round((m.days / peak) * 100)}%` }}
            title={`${m.month}: ${m.days} frozen`}
          >
            <i />
          </span>
        ))}
      </span>
    </span>
  );
}
