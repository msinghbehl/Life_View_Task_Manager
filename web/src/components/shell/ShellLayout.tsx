import './shell.css';
import { Outlet } from 'react-router-dom';
import { BottomNav } from './BottomNav';

/** The three-slot-nav'd surfaces (Today, Growth, Areas) share this shell.
 * `/inbox`, the create form and the version-history/curation surfaces are
 * deliberately outside it — the create form in particular "arrives cold
 * from chat with no surrounding navigation" (ticket 28). */
export function ShellLayout() {
  return (
    <div className="app-shell">
      <BottomNav />
      <Outlet />
    </div>
  );
}
