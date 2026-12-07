import './shell.css';
import { NavLink, useLocation } from 'react-router-dom';
import { ThemeToggle } from './ThemeToggle';

const ICON = {
  today: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </>
  ),
  growth: (
    <>
      <path d="M3 17l6-6 4 4 8-8" />
      <path d="M15 7h6v6" />
    </>
  ),
  areas: (
    <>
      <rect x="3" y="3" width="7.5" height="7.5" rx="2" />
      <rect x="13.5" y="3" width="7.5" height="7.5" rx="2" />
      <rect x="3" y="13.5" width="7.5" height="7.5" rx="2" />
      <rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2" />
    </>
  ),
};

const SLOTS = [
  { to: '/', label: 'Today', icon: ICON.today, end: true },
  { to: '/growth', label: 'Growth', icon: ICON.growth, end: false },
  { to: '/areas', label: 'Areas', icon: ICON.areas, end: false },
] as const;

/** The slot a path belongs to. `/growth/day/:date` is Growth and
 * `/areas/:id` is Areas, exactly as `NavLink`'s prefix match reads them. */
function activeIndex(pathname: string): number {
  if (pathname.startsWith('/growth')) return 1;
  if (pathname.startsWith('/areas')) return 2;
  return 0;
}

/**
 * Exactly three slots — `Today · Growth · Areas` (LVTM-0020) — and this
 * bar structurally cannot grow: there is no per-Area slot, and `/inbox`
 * gets none at all (reached only from Today's inbox row).
 *
 * ⚠️ One `<nav>`, restyled by width (LVTM-0036): a floating glass pill on
 * a phone, a left sidebar on the Mac. A second nav for desktop would be a
 * duplicate landmark and a second place for the slot list to drift.
 */
export function BottomNav() {
  const { pathname } = useLocation();
  return (
    <nav className="tabbar" aria-label="Primary" style={{ '--i': activeIndex(pathname) } as React.CSSProperties}>
      <span className="tabbar__brand" aria-hidden="true">
        <i />
        Life View
      </span>
      <span className="tabbar__thumb" aria-hidden="true" />
      {SLOTS.map((s) => (
        <NavLink key={s.to} to={s.to} end={s.end} className={({ isActive }) => (isActive ? 'on' : '')}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            {s.icon}
          </svg>
          <span>{s.label}</span>
        </NavLink>
      ))}
      <ThemeToggle variant="sidebar" />
    </nav>
  );
}
