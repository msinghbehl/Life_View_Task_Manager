const FIGURE = /(\d[\d.–:]*(?: (?:min|mi|bpm))?)/;

/** `text` with each figure, unit included, in the mono face (LVTM-0036), so a
 * Zone digit reads like every other number: `Zone 2 · 30–40 min`. */
export function Figures({ text }: { text: string }) {
  return (
    <>
      {text.split(FIGURE).map((part, i) =>
        i % 2 ? (
          <span className="num" key={i}>
            {part}
          </span>
        ) : (
          part
        ),
      )}
    </>
  );
}
