import '../ui/layout.css';
import '../forms/forms.css';
import './training.css';
import './training-sheets.css';
import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { EmptyState } from '../ui/EmptyState';
import { SessionPreview } from './SessionPreview';
import { OpenSession } from './OpenSession';
import { SessionFinished } from './SessionFinished';
import { StandaloneCardio } from './StandaloneCardio';
import type { CardioGain, CardioVerdict } from '../../lib/cardioApi';
import type { FinishGain } from '../../lib/trainingApi';
import { useOpenSession, useTodaySession, useTrainingPrograms } from '../../hooks/useTraining';

/**
 * `/train` — the grid tapped through at the gym (ticket 107d).
 *
 * ⚠️ Deliberately **outside** `ShellLayout` (`App.tsx`), exactly
 * `/inbox`'s precedent: a live set logger is neither `Today`'s act
 * surface nor `Growth`'s review surface (LVTM-0017/0020), and the
 * three-slot bottom bar gets no fourth slot for it.
 *
 * ⚠️ Loading this page must never *write* anything. `useTodaySession`
 * only ever calls `GET /sessions/today`, which the server itself
 * documents as a pure preview until "Start session" is tapped — see
 * `SessionPreview`'s own docstring.
 */
export function TrainPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const requestedParam = searchParams.get('program_id');
  const requestedId = requestedParam ? Number(requestedParam) : null;

  const { data: programs, isLoading: programsLoading, isError: programsError } = useTrainingPrograms();
  const liveActivePrograms = (programs ?? []).filter((p) => !p.deleted && p.active);
  // A `program_id` named in the URL (both entry points pass one) picks
  // that exact Program; with none, fall back to the first live, active
  // one -- there is normally only one in a single-user app.
  const program = requestedId
    ? liveActivePrograms.find((p) => p.id === requestedId)
    : liveActivePrograms[0];

  const {
    data: today,
    isLoading: sessionLoading,
    isError: sessionError,
  } = useTodaySession(program?.id);
  const openSession = useOpenSession(program?.id ?? -1);
  // Owned here, not inside `OpenSession` (see `SessionFinished`'s own
  // docstring): a snapshot taken at the moment Finish succeeds, so the
  // summary it shows cannot be yanked away by the background refetch
  // that same success also triggers.
  const [finishedSummary, setFinishedSummary] = useState<{
    logged: number;
    total: number;
    sessionId: number;
    gains: FinishGain[];
    cardio: CardioVerdict[];
    cardioGains: CardioGain[];
  } | null>(null);

  return (
    <main className="page standalone-page" data-testid="train-page">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate(-1)} aria-label="Back">
          ‹
        </button>
        <h1>Train</h1>
      </header>
      <div className="page__scroll">
        {finishedSummary ? (
          <SessionFinished
            logged={finishedSummary.logged}
            total={finishedSummary.total}
            sessionId={finishedSummary.sessionId}
            gains={finishedSummary.gains}
            cardio={finishedSummary.cardio}
            cardioGains={finishedSummary.cardioGains}
          />
        ) : programsLoading ? (
          <p className="section-hint">Loading…</p>
        ) : programsError ? (
          <EmptyState
            kind="empty-and-broken"
            level="h2"
            title="Couldn't load this"
            body="The training Program list couldn't be fetched."
          />
        ) : !program ? (
          <EmptyState
            kind="empty-and-correct"
            level="h2"
            title="No training Program yet"
            body="Set one up (a Program, a Card and its Slots) before training from here."
          />
        ) : sessionLoading ? (
          <p className="section-hint">Loading…</p>
        ) : sessionError || !today ? (
          <EmptyState
            kind="empty-and-broken"
            level="h2"
            title="Couldn't load this"
            body="Today's session couldn't be fetched."
          />
        ) : today.status === 'open' ? (
          <OpenSession
            programId={program.id}
            detail={today.session}
            onFinished={(response) =>
              setFinishedSummary({
                logged: today.session.logged_sets,
                total: today.session.prescribed_sets,
                sessionId: today.session.session.id,
                gains: response.gains,
                cardio: response.cardio,
                cardioGains: response.cardio_gains,
              })
            }
          />
        ) : (
          <SessionPreview
            programId={program.id}
            cardName={today.card.name}
            slots={today.slots}
            cardioSlots={today.cardio_slots}
            pending={openSession.isPending}
            error={openSession.isError}
            onStart={() => openSession.mutate()}
          />
        )}
        {program && !finishedSummary && (
          <Link className="train-edit-cards" to={`/train/program?program_id=${program.id}`}>
            Edit cards
          </Link>
        )}
        {program && !finishedSummary && <StandaloneCardio />}
      </div>
    </main>
  );
}
