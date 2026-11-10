import './sheet.css';
import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';

interface SheetProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  children: React.ReactNode;
}

/** A bottom sheet — the LogEntry form and the target-reached prompt both
 * raise this. Traps focus loosely (returns focus on close) and closes on
 * Escape/backdrop tap for keyboard/pointer parity. */
export function Sheet({ open, onClose, title, children }: SheetProps) {
  const ref = useRef<HTMLDivElement>(null);
  // ⚠️ Review-fix note: the docstring below always claimed "returns
  // focus on close," but nothing here ever captured or restored it --
  // closing any Sheet (Escape, backdrop tap, a successful save) left
  // `document.activeElement` on `<body>`, forcing a keyboard user to
  // re-tab from the top of the page. Captured on open, restored in this
  // effect's cleanup (which fires on both `open -> false` and unmount).
  const previouslyFocused = useRef<HTMLElement | null>(null);

  // ⚠️ `onClose` is held in a ref, and the effect below depends on `open`
  // ALONE. Every call site passes an inline arrow (`onClose={() =>
  // setLogSheetOpen(false)}`), so `onClose` has a new identity on every
  // parent render. With it in the dependency array, an unrelated parent
  // re-render -- a React Query refetch landing, which `staleTime: 10_000`
  // makes routine -- tore the effect down and set it back up: cleanup
  // restored focus to the trigger, setup re-focused the sheet's FIRST
  // control. The visible symptom was focus jumping out of the field you
  // were typing in, mid-sentence. Reading the latest `onClose` through a
  // ref keeps Escape/backdrop current without making identity churn a
  // focus event.
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) return;
    previouslyFocused.current = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseRef.current();
        return;
      }
      if (e.key === 'Tab' && ref.current) {
        // ⚠️ `:not(:disabled)` and the `tabindex="-1"` exclusion are
        // load-bearing, not tidiness. A disabled control is not
        // focusable, so `.focus()` on one silently does nothing --
        // and since this handler calls `preventDefault()` to take over
        // from the browser, landing on one would freeze Tab entirely
        // rather than move past it. `LogEntrySheet`'s submit button is
        // disabled for as long as no Allowance is chosen, which is the
        // sheet's own opening state, so this is the default path
        // through the most-used sheet in the app -- not an edge case.
        const focusableElements = Array.from(
          ref.current.querySelectorAll<HTMLElement>(
            'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
          ),
        );
        if (focusableElements.length === 0) return;
        const currentIndex = focusableElements.indexOf(document.activeElement as HTMLElement);
        if (e.shiftKey) {
          // Shift+Tab: cycle to previous, wrapping to last
          const nextIndex = currentIndex <= 0 ? focusableElements.length - 1 : currentIndex - 1;
          focusableElements[nextIndex].focus();
          e.preventDefault();
        } else {
          // Tab: cycle to next, wrapping to first
          const nextIndex = currentIndex === focusableElements.length - 1 ? 0 : currentIndex + 1;
          focusableElements[nextIndex].focus();
          e.preventDefault();
        }
      }
    };
    document.addEventListener('keydown', onKey);
    ref.current
      ?.querySelector<HTMLElement>(
        'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
      )
      // Not scrolled to: a tall sheet's first control can be its Close button
      // at the bottom, and focusing it scrolled the content past its own title.
      ?.focus({ preventScroll: true });
    return () => {
      document.removeEventListener('keydown', onKey);
      previouslyFocused.current?.focus();
    };
  }, [open]);

  if (!open) return null;

  return createPortal(
    <div className="sheet-backdrop" onClick={onClose}>
      <div
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        ref={ref}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sheet__grabber" aria-hidden="true" />
        {children}
      </div>
    </div>,
    document.body,
  );
}
