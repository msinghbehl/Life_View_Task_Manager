import { useTheme, type Theme } from '../../hooks/useTheme';

const NEXT: Record<string, Theme | null> = { auto: 'light', light: 'dark', dark: null };

/** Auto, then Light, then Dark, then Auto again. Two instances exist (the
 * Mac sidebar and the phone's Areas hub) and CSS shows exactly one at any
 * width, so a `getByTestId` never meets two visible controls.
 *
 * ⚠️ `display: none` removes the hidden one from the accessibility tree
 * and the tab order as well. */
export function ThemeToggle({ variant }: { variant: 'sidebar' | 'hub' }) {
  const [theme, setTheme] = useTheme();
  const current = theme ?? 'auto';
  const label = current === 'auto' ? 'Auto' : current === 'light' ? 'Light' : 'Dark';
  return (
    <button
      type="button"
      className={`theme-toggle theme-toggle--${variant}`}
      data-testid="theme-toggle"
      onClick={() => setTheme(NEXT[current])}
      aria-label="Toggle color theme"
    >
      <span className="theme-toggle__k">Appearance</span>
      <span className="theme-toggle__v">{label}</span>
    </button>
  );
}
