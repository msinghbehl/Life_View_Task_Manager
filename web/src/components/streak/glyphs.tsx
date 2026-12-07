import './streak.css';

/** Shared row glyphs. Neutral ink via `currentColor`, shape-encoded: a
 * Shield and a Freeze are never told apart by hue (LVTM-0036). */
const base = { viewBox: '0 0 24 24', 'aria-hidden': true, focusable: false } as const;

export function FlameGlyph({ className = '' }: { className?: string }) {
  return (
    <svg {...base} className={`glyph glyph--flame ${className}`}>
      <path d="M12 2c1 4 6 6 6 12a6 6 0 0 1-12 0c0-3 2-5 3-6 0 2 1 3 2 3 0-3-1-6 1-9z" fill="currentColor" />
    </svg>
  );
}

export function ShieldGlyph({ className = '' }: { className?: string }) {
  return (
    <svg {...base} className={`glyph glyph--shield ${className}`}>
      <path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z" fill="currentColor" />
    </svg>
  );
}

export function SnowGlyph({ className = '' }: { className?: string }) {
  return (
    <svg {...base} className={`glyph glyph--snow ${className}`}>
      <path
        d="M12 2v20M4 7l16 10M20 7L4 17M9 4l3 2 3-2M9 20l3-2 3 2"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function LinkGlyph({ className = '' }: { className?: string }) {
  return (
    <svg {...base} className={`glyph ${className}`}>
      <path
        d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function MoreGlyph() {
  return (
    <svg {...base} className="glyph">
      <circle cx="5" cy="12" r="1.8" fill="currentColor" />
      <circle cx="12" cy="12" r="1.8" fill="currentColor" />
      <circle cx="19" cy="12" r="1.8" fill="currentColor" />
    </svg>
  );
}
