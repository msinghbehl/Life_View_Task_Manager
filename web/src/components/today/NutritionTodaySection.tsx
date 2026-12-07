import '../ui/layout.css';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { entriesApi } from '../../lib/entriesApi';
import { todayIso } from '../../lib/dates';

/**
 * What was eaten today, one row per food (ticket 62).
 *
 * ⚠️ **Nutrition only.** The first version listed every Entry, which
 * meant fluids, coffee counts and toothbrushings sat between the foods
 * and made the list too noisy to check against what you remember eating
 * — which is the only reason it exists. A gauge answers "how much is
 * left"; this answers "what did I eat", and a wrong food (a chicken
 * breast logged at 110 cal instead of 190, twice) is only findable here.
 *
 * ⚠️ The same food eaten twice is ONE row with a quantity and summed
 * totals, not two rows to add up by eye. Grouping happens server-side in
 * `core.entries.nutrition_logged_on`, because the food's name lives only
 * in the Entry's note — ticket 34 D1 deliberately refused a `food_id`
 * column — and that note should be parsed in one testable place, not in
 * the browser.
 */
interface NutritionTodaySectionProps {
  /** Report on a past day instead of today (ticket 104). The endpoint
   * was already day-scoped (`/entries/nutrition?on=`), so this needed
   * no server change at all. */
  day?: string;
}

export function NutritionTodaySection({ day }: NutritionTodaySectionProps = {}) {
  const [open, setOpen] = useState(false);
  const today = day ?? todayIso();
  const { data } = useQuery({
    queryKey: ['widget', 'nutrition', today],
    queryFn: () => entriesApi.nutritionOn(today),
  });

  if (!data || data.length === 0) return null;

  const calories = data.reduce((sum, r) => sum + r.calories, 0);
  const protein = data.reduce((sum, r) => sum + r.protein_g, 0);

  return (
    <section className="section panel" aria-labelledby="nutrition-today-heading">
      <h2 className="eyebrow" id="nutrition-today-heading">
        <button
          type="button"
          className="eyebrow__toggle"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <span className="eyebrow__caret" aria-hidden="true">
            {open ? '▾' : '▸'}
          </span>
          Nutrition logged today
        </button>
        <span className="n num">
          {calories.toLocaleString('en-US')} cal · {protein} g
        </span>
      </h2>
      {open && (
        <ul className="rows">
          {data.map((row) => (
            <li key={row.food}>
              <span className="row-name">{row.food}</span>
              <span className="row-badge num">{formatQuantity(row.quantity)}×</span>
              <span className="row-age num">
                {row.calories.toLocaleString('en-US')} cal · {row.protein_g} g
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** `2` not `2.0`, but `0.5` kept — half portions are real. */
function formatQuantity(quantity: number): string {
  return Number.isInteger(quantity) ? String(quantity) : String(quantity);
}
