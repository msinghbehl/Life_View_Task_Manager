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

  useEffect(() => {
    if (!open) return;
    previouslyFocused.current = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    ref.current?.querySelector<HTMLElement>('input, button, select, textarea')?.focus();
    return () => {
      document.removeEventListener('keydown', onKey);
      previouslyFocused.current?.focus();
    };
  }, [open, onClose]);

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
