import { MONTHLY_TODAY } from './fixtures';

interface Row { month: string; net: number; lost: number; forgone: number }

/** A fixture month: two Areas whose cells sum exactly to the month, as the
 * server apportions them. `lost` is positive here and stored non-positive. */
function monthRow({ month, net, lost, forgone }: Row, partial: boolean, since: string, until: string) {
  const split = (x: number) => { const a = Math.round(x * 0.6); return [a, x - a]; };
  const [n1, n2] = split(net);
  const [l1, l2] = split(lost);
  const [f1, f2] = split(forgone);
  return {
    month, since, until, partial,
    growth_xp: net, lost_xp: -lost, forgone_xp: forgone,
    areas: [
      { area_id: 1, label: 'Fitness', growth_xp: n1, lost_xp: -l1, forgone_xp: f1 },
      { area_id: 2, label: 'Career', growth_xp: n2, lost_xp: -l2, forgone_xp: f2 },
    ],
  };
}

const full = (r: Row) => monthRow(r, false, `${r.month}-01`, lastDay(r.month));
const lastDay = (m: string) => {
  const [y, mo] = m.split('-').map(Number);
  return `${m}-${String(new Date(y, mo, 0).getDate()).padStart(2, '0')}`;
};

/** Twelve months over two years. Feb 2026 loses more (150) than it earns
 * (120), the case a stacked bar misreports. Oct 2026 is the month to date. */
export const HISTORY = {
  since: '2025-11-10',
  until: MONTHLY_TODAY,
  months: [
    monthRow({ month: '2025-11', net: 180, lost: 20, forgone: 35 }, true, '2025-11-10', '2025-11-30'),
    full({ month: '2025-12', net: 310, lost: 0, forgone: 40 }),
    full({ month: '2026-01', net: 420, lost: 55, forgone: 90 }),
    full({ month: '2026-02', net: -30, lost: 150, forgone: 61 }),
    full({ month: '2026-03', net: 460, lost: 30, forgone: 70 }),
    full({ month: '2026-04', net: 510, lost: 0, forgone: 35 }),
    full({ month: '2026-05', net: 160, lost: 140, forgone: 121 }),
    full({ month: '2026-06', net: 495, lost: 25, forgone: 50 }),
    full({ month: '2026-07', net: 530, lost: 60, forgone: 83 }),
    full({ month: '2026-08', net: 570, lost: 10, forgone: 41 }),
    full({ month: '2026-09', net: 605, lost: 35, forgone: 33 }),
    monthRow({ month: '2026-10', net: 498, lost: 43, forgone: 142 }, true, '2026-10-01', MONTHLY_TODAY),
  ],
};
