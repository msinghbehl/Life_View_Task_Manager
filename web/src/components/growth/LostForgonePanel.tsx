import { useState } from 'react';
import { useForgoneDetail, useLostForgone } from '../../hooks/useGaps';
import { formatSince } from '../../lib/dates';

interface LostForgonePanelProps {
  since: string;
  until: string;
}

/**
 * Second in Growth's fixed order. ⚠️ Lost and Forgone are rendered side
 * by side in two visually distinct cards — never stacked as one figure
 * doubled (story 13). **Lost** (LVTM-0014: realized destruction of
 * accumulated state) and **Forgone** (LVTM-0013: the pre-commitment
 * counterfactual of what an un-earned action would have paid) answer
 * different questions and must never be summed into one number.
 *
 * ⚠️ **Forgone expands to say what produced it (ticket 76).** It shipped
 * as a bare integer, which could be read but not acted on — *"I woke up
 * and saw 10 in forgone XP, but I have no clue what caused this."* Of the
 * two figures it is the one that invites the question: Lost points at a
 * streak break the user watched happen, while Forgone points at
 * something that silently did not happen.
 *
 * ⚠️ Lost gets no equivalent expander, deliberately — not symmetry for
 * its own sake. A Lost figure is always a streak break on a named entity
 * the user already saw break; inventing a second panel to restate that
 * would be noise.
 */
export function LostForgonePanel({ since, until }: LostForgonePanelProps) {
  const { data } = useLostForgone(since, until);
  const [open, setOpen] = useState(false);
  const detail = useForgoneDetail(since, until, open);

  const forgoneXp = data?.forgone_xp ?? 0;

  return (
    <section className="section panel" aria-labelledby="lost-forgone-heading">
      <h2 className="eyebrow" id="lost-forgone-heading">
        <span>Lost &amp; Forgone</span>
        <span className="growth-header__since num">{formatSince(since)}</span>
      </h2>
      <div className="lost-forgone" data-testid="lost-forgone">
        <div className="lost-forgone__card lost-forgone__card--lost">
          <span className="lost-forgone__label">Lost</span>
          <span className="lost-forgone__value num">{data?.lost_xp ?? 0} XP</span>
          <span className="lost-forgone__hint">Structure already punished this — see 09/14.</span>
        </div>
        <div className="lost-forgone__card lost-forgone__card--forgone">
          <span className="lost-forgone__label">Forgone</span>
          <span className="lost-forgone__value num">{forgoneXp} XP</span>
          <span className="lost-forgone__hint">What an un-earned action would have paid.</span>
          {/* ⚠️ Offered only when there is something to explain. A
            * "What caused this?" control on a zero would promise an
            * answer and then show an empty list. */}
          {forgoneXp > 0 && (
            <button
              type="button"
              className="lost-forgone__why"
              aria-expanded={open}
              onClick={() => setOpen((o) => !o)}
            >
              {open ? 'Hide' : 'What caused this?'}
            </button>
          )}
        </div>
      </div>

      {open && (
        <div className="forgone-detail" data-testid="forgone-detail">
          {detail.isLoading && <p className="forgone-detail__state">Working it out…</p>}
          {detail.isError && (
            <p className="forgone-detail__state forgone-detail__state--bad" role="alert">
              Couldn&apos;t load the breakdown — try again shortly.
            </p>
          )}
          {detail.data && (
            <ul className="forgone-detail__rows">
              {detail.data.items.map((row) => (
                <li key={`${row.entity_kind}-${row.entity_id}-${row.on}`}>
                  <div className="forgone-detail__head">
                    <span className="forgone-detail__name">{row.name}</span>
                    <span className="forgone-detail__xp num">{row.xp} XP</span>
                  </div>
                  <p className="forgone-detail__when num">
                    {row.period_start && row.period_end
                      ? `${row.period_start} → ${row.period_end}`
                      : row.on}
                    {/* The grouping stays visible rather than hidden: one
                      * row can stand for several priced slots. */}
                    {row.units > 1 && ` · ${row.units} missed slots`}
                  </p>
                  <p className="forgone-detail__why">{row.headline}</p>
                  {row.note && <p className="forgone-detail__note">{row.note}</p>}
                </li>
              ))}
            </ul>
          )}
          {/* ⚠️ States the facts and stops. LVTM-0025 forbids inferring a
            * Correction from a Backfill — and the size of a discrepancy
            * is explicitly not evidence of which was meant — so this
            * names the two acts without choosing one, and offers no
            * button that would choose for you. */}
          <p className="forgone-detail__foot">
            If a figure above is wrong, the log behind it is what to change: void or re-log an
            Entry if it recorded the wrong thing, or Correct the bound if the period was judged
            against the wrong number.
          </p>
        </div>
      )}
    </section>
  );
}
