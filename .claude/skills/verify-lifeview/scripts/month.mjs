// Dates a journey seeds that must stay inside today's Pacific month (ticket 157 D8).

const pad = (n) => String(n).padStart(2, '0');

// Four frozen days in today's month, none of them today, as inclusive
// [from, until] ranges. Two behind and two ahead when the month has room on
// both sides; on its first two days all four come after today, and on its
// last two all four come before.
export function frozenRanges(today) {
  const [y, m, d] = today.split('-').map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const day = (n) => `${y}-${pad(m)}-${pad(n)}`;
  if (d < 3) return [[day(d + 1), day(d + 4)]];
  if (d > last - 2) return [[day(d - 4), day(d - 1)]];
  return [[day(d - 2), day(d - 1)], [day(d + 1), day(d + 2)]];
}
