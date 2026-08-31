import { useEffect, useState } from 'react';

export type Theme = 'light' | 'dark';
const STORAGE_KEY = 'lvtm-theme';

/** Light is primary (LVTM-0028); this only lets a user (or a Playwright
 * test) force a theme via `data-theme` on `<html>`. With nothing forced,
 * `styles/tokens.css`'s own `prefers-color-scheme` block decides. */
export function useTheme(): [Theme | null, (t: Theme | null) => void] {
  const [theme, setThemeState] = useState<Theme | null>(
    () => (localStorage.getItem(STORAGE_KEY) as Theme | null) ?? null,
  );

  useEffect(() => {
    if (theme) {
      document.documentElement.setAttribute('data-theme', theme);
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
  }, [theme]);

  const setTheme = (t: Theme | null) => {
    setThemeState(t);
    if (t) localStorage.setItem(STORAGE_KEY, t);
    else localStorage.removeItem(STORAGE_KEY);
  };

  return [theme, setTheme];
}
