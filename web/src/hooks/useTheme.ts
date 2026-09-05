import { useEffect, useState } from 'react';

export type Theme = 'light' | 'dark';
const STORAGE_KEY = 'lvtm-theme';

/** Light is primary (LVTM-0028); this only lets a user (or a Playwright
 * test) force a theme via `data-theme` on `<html>`. With nothing forced,
 * `styles/tokens.css`'s own `prefers-color-scheme` block decides. */
export function useTheme(): [Theme | null, (t: Theme | null) => void] {
  const [theme, setThemeState] = useState<Theme | null>(() => {
    /* Wrap localStorage in try/catch: in some environments (private windows,
       or browsers configured to block site data), localStorage throws outright
       rather than returning null. See index.html's pre-paint script for the
       same pattern applied before React mounts. */
    try {
      return (localStorage.getItem(STORAGE_KEY) as Theme | null) ?? null;
    } catch {
      return null;
    }
  });

  useEffect(() => {
    if (theme) {
      document.documentElement.setAttribute('data-theme', theme);
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
  }, [theme]);

  const setTheme = (t: Theme | null) => {
    setThemeState(t);
    /* localStorage can throw in private windows or browsers configured to
       block site data. On failure, degrade silently and skip persisting. */
    try {
      if (t) localStorage.setItem(STORAGE_KEY, t);
      else localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Swallow the error; the theme still updates in the DOM and the hook
      // returned the expected [theme, setTheme] tuple as if persist worked.
    }
  };

  return [theme, setTheme];
}
