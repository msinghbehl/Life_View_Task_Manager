const BURST = Array.from({ length: 8 }, (_, i) => {
  const a = (i / 8) * Math.PI * 2;
  return { dx: Math.round(Math.cos(a) * 24), dy: Math.round(Math.sin(a) * 24) };
});

/** The check that draws itself, plus the burst while `burst` is set.
 * `onSettled` fires when the burst finishes, so the caller can clear its
 * flag. Reduced motion shortens both animations to 0.001ms rather than
 * removing them, so `animationend` still fires and the flag still clears. */
export function TickGlyph({ burst, onSettled }: { burst: boolean; onSettled: () => void }) {
  return (
    <>
      <svg className="task-check__mark" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M5 12.5l4.5 4.5L19 7.5" />
      </svg>
      {burst && (
        <span
          className="task-check__burst"
          aria-hidden="true"
          onAnimationEnd={(e) => {
            if (e.animationName === 'task-check-fly') onSettled();
          }}
        >
          {BURST.map((d, i) => (
            <i key={i} style={{ '--dx': `${d.dx}px`, '--dy': `${d.dy}px` } as React.CSSProperties} />
          ))}
        </span>
      )}
    </>
  );
}
