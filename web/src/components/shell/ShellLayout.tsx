import './shell.css';
import { Outlet } from 'react-router-dom';
import { BottomNav } from './BottomNav';
import { useTheme } from '../../hooks/useTheme';

/** The three-slot-nav'd surfaces (Today, Growth, Areas) share this shell.
 * `/inbox`, the create form and the version-history/curation surfaces are
 * deliberately outside it — the create form in particular "arrives cold
 * from chat with no surrounding navigation" (ticket 28). */
export function ShellLayout() {
  const [theme, setTheme] = useTheme();
  return (
    <div className="app-shell">
      <button
        type="button"
        className="theme-toggle"
        data-testid="theme-toggle"
        onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
        aria-label="Toggle color theme"
      >
        {theme === 'dark' ? 'Dark' : theme === 'light' ? 'Light' : 'Auto'}
      </button>
      <Outlet />
      <BottomNav />
    </div>
  );
}
