import { Component, type ReactNode } from 'react';
import { useLocation } from 'react-router-dom';

interface BoundaryProps {
  children: ReactNode;
}

interface BoundaryState {
  failed: boolean;
}

/** A render that throws (ticket 137: a response shape the client misread)
 * must cost one screen, never the whole app. Without this, React unmounts
 * the root and the phone shows only the ambient ground, with no way back. */
class Boundary extends Component<BoundaryProps, BoundaryState> {
  state: BoundaryState = { failed: false };

  static getDerivedStateFromError(): BoundaryState {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="page standalone-page" role="alert">
        <div className="page__scroll">
          <h1>Something broke on this screen</h1>
          <p className="section-hint">Nothing you logged was lost.</p>
          <button type="button" className="btn btn--secondary btn--inline" onClick={() => window.history.back()}>
            Go back
          </button>
        </div>
      </main>
    );
  }
}

/** Keyed on the path, so navigating away resets a failed screen. */
export function ScreenErrorBoundary({ children }: BoundaryProps) {
  const { pathname } = useLocation();
  return <Boundary key={pathname}>{children}</Boundary>;
}
