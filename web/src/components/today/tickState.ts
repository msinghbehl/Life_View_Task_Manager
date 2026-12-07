import { useState } from 'react';

/**
 * Drives a tick's feedback: the pop and the burst play only when the user
 * has just ticked it, never for a row that arrives already done.
 *
 * ⚠️ Keyed on a flag set by the click that succeeded, not on `done`.
 * `done` is also true for every finished row on page load, and a page
 * that bursts nine times on open is noise, not feedback (LVTM-0036).
 */
export function useJustDone() {
  const [justDone, setJustDone] = useState(false);
  return {
    justDone,
    markDone: () => setJustDone(true),
    reset: () => setJustDone(false),
  };
}

/** The tick class set shared by Habit and Task checks. */
export function tickClass(done: boolean, justDone: boolean): string {
  return `task-check${done ? ' task-check--done' : ''}${done && justDone ? ' task-check--pop' : ''}`;
}
