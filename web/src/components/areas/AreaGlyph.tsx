/** A simple line glyph per seeded Area label. Areas are extensible data
 * (LVTM-0003), so an unknown label gets a neutral ring instead of a
 * missing icon. Decorative: the name beside it carries the meaning. */
const PATHS: Record<string, string> = {
  fitness: 'M6 7v10M18 7v10M3 10v4M21 10v4M6 12h12',
  financial: 'M3 9a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3zM3 10h18M7 15h3',
  work: 'M3 10a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3zM9 7V5h6v2',
  career: 'M4 19l6-6 4 4 6-8M15 9h5v5',
  personal: 'M8 8a4 4 0 1 0 8 0 4 4 0 0 0-8 0zM4 21c1.5-4 4.5-6 8-6s6.5 2 8 6',
  leisure: 'M3 12a9 9 0 1 0 18 0 9 9 0 0 0-18 0zM8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01',
};
const NEUTRAL = 'M4 12a8 8 0 1 0 16 0 8 8 0 0 0-16 0z';

export function AreaGlyph({ label }: { label: string }) {
  return (
    <span className="area-glyph" aria-hidden="true">
      <svg viewBox="0 0 24 24">
        <path d={PATHS[label.trim().toLowerCase()] ?? NEUTRAL} />
      </svg>
    </span>
  );
}
