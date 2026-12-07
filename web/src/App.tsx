import { Route, Routes } from 'react-router-dom';
import { ShellLayout } from './components/shell/ShellLayout';
import { TodayPage } from './components/today/TodayPage';
import { GrowthPage } from './components/growth/GrowthPage';
import { DayPage } from './components/growth/DayPage';
import { AreasHub } from './components/areas/AreasHub';
import { AreaPage } from './components/area/AreaPage';
import { InboxPage } from './components/inbox/InboxPage';
import { ChangeSetReview } from './components/changes/ChangeSetReview';
import { TrainPage } from './components/training/TrainPage';
import { FinishedSessionPage } from './components/training/FinishedSessionPage';
import { BlockReviewPage } from './components/training/BlockReviewPage';
import { CardEditorPage } from './components/training/CardEditorPage';
import { CreateEntityForm } from './components/forms/CreateEntityForm';
import { SweepPreview } from './components/curation/SweepPreview';
import { MotivationLibrary } from './components/curation/MotivationLibrary';
import { OfflineAreaGate, OfflineGrowthGate } from './components/shell/OfflineGate';
import { ScreenErrorBoundary } from './components/ui/ScreenErrorBoundary';

/**
 * The full route table (ticket 28). Three surfaces share `ShellLayout`
 * and its three-slot bottom bar (`Today · Growth · Areas`, LVTM-0020);
 * `/inbox`, `/train`, `/create`, and the curation surfaces are
 * deliberately outside it -- `/inbox` has no nav slot by design,
 * `/create` arrives cold from a chat link with no navigation chrome to
 * share, and `/train` (ticket 107d) is neither Today's act surface nor
 * Growth's review surface, so it gets no fourth slot either.
 */
function App() {
  return (
    <ScreenErrorBoundary>
    <Routes>
      <Route element={<ShellLayout />}>
        <Route path="/" element={<TodayPage />} />
        <Route
          path="/growth"
          element={
            <OfflineGrowthGate>
              <GrowthPage />
            </OfflineGrowthGate>
          }
        />
        {/* ⚠️ Under /growth, not a sibling of /. A past day is a review
          * surface (LVTM-0020), and the URL says so. */}
        <Route
          path="/growth/day/:date"
          element={
            <OfflineGrowthGate>
              <DayPage />
            </OfflineGrowthGate>
          }
        />
        <Route path="/areas" element={<AreasHub />} />
        <Route
          path="/areas/:id"
          element={
            <OfflineAreaGate>
              <AreaPage />
            </OfflineAreaGate>
          }
        />
      </Route>
      <Route path="/inbox" element={<InboxPage />} />
      {/* Ticket 167: reached from the Inbox; reviews only, never approves (LVTM-0042). */}
      <Route path="/changes" element={<ChangeSetReview />} />
      {/* Ticket 107d: the grid tapped through at the gym. Outside
        * ShellLayout exactly like /inbox -- a live set logger is neither
        * Today's act surface nor Growth's review surface (LVTM-0017/
        * LVTM-0020), so the three-slot bottom bar gets no fourth slot. */}
      <Route path="/train" element={<TrainPage />} />
      <Route path="/train/sessions/:sessionId" element={<FinishedSessionPage />} />
      {/* Ticket 153: configuration, so a page of its own; /train links here. */}
      <Route path="/train/program" element={<CardEditorPage />} />
      <Route path="/block-review" element={<BlockReviewPage />} />
      <Route path="/create" element={<CreateEntityForm />} />
      <Route path="/curate/sweep" element={<SweepPreview />} />
      <Route path="/curate/motivation" element={<MotivationLibrary />} />
    </Routes>
    </ScreenErrorBoundary>
  );
}

export default App;
