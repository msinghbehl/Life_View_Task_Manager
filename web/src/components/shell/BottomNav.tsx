import './shell.css';
import { NavLink } from 'react-router-dom';

/**
 * Exactly three slots — `Today · Growth · Areas` (LVTM-0020) — and this
 * bar structurally cannot grow: there is no per-Area slot, and `/inbox`
 * gets none at all (reached only from Today's inbox row).
 */
export function BottomNav() {
  return (
    <nav className="tabbar" aria-label="Primary">
      <NavLink to="/" end className={({ isActive }) => (isActive ? 'on' : '')}>
        Today
      </NavLink>
      <NavLink to="/growth" className={({ isActive }) => (isActive ? 'on' : '')}>
        Growth
      </NavLink>
      <NavLink to="/areas" className={({ isActive }) => (isActive ? 'on' : '')}>
        Areas
      </NavLink>
    </nav>
  );
}
