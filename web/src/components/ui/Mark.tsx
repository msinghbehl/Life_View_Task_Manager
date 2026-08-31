import './mark.css';
import type { MarkState } from '../../lib/types';

const LABEL: Record<MarkState, string> = {
  none: 'nothing was due',
  miss: 'required, none met',
  part: 'partly satisfied',
  met: 'all satisfied',
  shield: 'shielded',
  pause: 'paused',
};

interface MarkProps {
  state: MarkState;
  /** `strip` = a Habit/Allowance streak row's narrow capsule segment;
   * `cell` = a square heatmap grid cell (LVTM-0022: 7 cols, width-capped). */
  size?: 'strip' | 'cell';
  today?: boolean;
  onClick?: () => void;
  label?: string;
}

/**
 * The six-state Mark, encoded entirely by **shape**, never by hue alone
 * (LVTM-0022/LVTM-0028) — verified independently by the Playwright
 * greyscale test. Reused for both the streak strip and the heatmap grid,
 * which is the single source of truth for the shape vocabulary.
 *
 * ⚠️ `aria-label` is only a valid accessible-name source on an element
 * with a real (non-generic) role -- a bare `<span>` has none, which
 * axe-core's `aria-prohibited-attr` correctly flags. The non-interactive
 * case therefore renders `role="img"` (a Mark is a small pictorial status
 * glyph, exactly what that role is for); the interactive case keeps its
 * native, implicit `button` role untouched.
 */
export function Mark({ state, size = 'strip', today, onClick, label }: MarkProps) {
  const Tag = onClick ? 'button' : 'span';
  return (
    <Tag
      type={onClick ? 'button' : undefined}
      role={onClick ? undefined : 'img'}
      className={`mk mk--${size}${today ? ' mk--today' : ''}`}
      data-s={state}
      onClick={onClick}
      aria-label={label ?? LABEL[state]}
      title={LABEL[state]}
    />
  );
}
