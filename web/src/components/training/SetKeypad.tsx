const KEY_ROWS = [
  ['7', '8', '9'],
  ['4', '5', '6'],
  ['1', '2', '3'],
  ['.', '0', '⌫'],
];

interface SetKeypadProps {
  /** `.` is meaningless for whole reps. */
  dotDisabled: boolean;
  onKey: (key: string) => void;
  onBackspace: () => void;
}

/** One on-screen keypad for both fields. It exists so the iOS keyboard never
 * opens over the sheet (ticket 141): there is no `<input>` anywhere in it. */
export function SetKeypad({ dotDisabled, onKey, onBackspace }: SetKeypadProps) {
  return (
    <div className="training-numpad__grid" role="group" aria-label="Keypad">
      {KEY_ROWS.map((row) => (
        <div className="training-numpad__row" key={row.join()}>
          {row.map((key) =>
            key === '⌫' ? (
              <button
                type="button"
                key={key}
                className="training-numpad__key"
                aria-label="Backspace"
                onClick={onBackspace}
              >
                {key}
              </button>
            ) : (
              <button
                type="button"
                key={key}
                className="training-numpad__key num"
                disabled={key === '.' && dotDisabled}
                onClick={() => onKey(key)}
              >
                {key}
              </button>
            ),
          )}
        </div>
      ))}
    </div>
  );
}
