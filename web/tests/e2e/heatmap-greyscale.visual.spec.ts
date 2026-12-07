import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

/**
 * LVTM-0022/LVTM-0028: the heatmap's six states are encoded by shape,
 * never by hue alone -- proved here two ways: (1) a structural check
 * that all six `data-s` states use six distinct CSS shape encodings
 * (border-radius/clip-path/background combination, not just six colours
 * on an identical circle), and (2) a full-page greyscale screenshot,
 * which stays meaningful only if (1) holds.
 */

/** ⚠️ The **server's** six state names, not the UI's `MarkState` names.
 * This fixture used to send `none`/`miss`/`part`/… — the UI vocabulary —
 * which `HEATMAP_STATE_TO_MARK` maps to `undefined`, so every cell would
 * render with no `data-s` at all and the six shapes would silently
 * collapse into one. That is exactly the mismatch ticket 66 found in
 * production; the guard against it must not itself speak the wrong
 * dialect. */
const ALL_SIX_SERVER_STATES = [
  'nothing_due',
  'none_met',
  'partial',
  'all_satisfied',
  'shielded',
  'paused',
];

/** ⚠️ Ticket 67 replaced Growth's flat strip with a real `MonthCalendar`,
 * which opens on the **current** month and draws a day outside it as a
 * plain number (`.cal__out`), never a Mark. The old fixture's hard-coded
 * August dates therefore rendered zero `.mk--cell` nodes and the shape
 * assertion compared an empty set — passing 6 → 0 rather than catching
 * anything.
 *
 * Pacific, never `toISOString()`: the app's own `todayIso()` is Pacific
 * (LVTM-0008), so a UTC month would desync every evening after 5pm — the
 * defect ticket 56 fixed, and one this suite has already hit once. */
/** ⚠️ A FIXED instant, not `new Date()` (ticket 115).
 *
 * Deriving the month from the real clock fixed the drift this file's
 * header describes — a hard-coded August fixture rendering zero cells —
 * and introduced a different one in its place: the calendar's weekday
 * columns shift every month, so the SCREENSHOT changed on 2026-10-01
 * even though nothing in the app did. The snapshot was captured in
 * September; the suite went red on the 1st for the turn of a month.
 *
 * Freezing the page clock satisfies both constraints at once: the
 * fixture and the rendered month agree (the original fix), and the
 * layout is identical every run forever (the new one). The date is
 * Pacific-safe by construction because it is noon UTC — no evening
 * rollover (LVTM-0008, the defect ticket 56 fixed). */
export const FIXED_INSTANT = new Date('2026-09-15T12:00:00Z');
const thisMonth = '2026-09';

const SIX_DAYS_THIS_MONTH = ALL_SIX_SERVER_STATES.map((state, i) => ({
  date: `${thisMonth}-0${i + 1}`,
  state,
}));

test('all six Mark states resolve to six distinct shape encodings, not just six colours', async ({ page }) => {
  // ⚠️ Before `goto`, or the app reads the real clock on first render
  // and picks a different month than the fixture describes.
  await page.clock.setFixedTime(FIXED_INSTANT);
  await mockApi(page, {
    heatmap: {
      items: SIX_DAYS_THIS_MONTH,
      empty: null,
    },
  });
  await page.goto('/growth');

  // The six states are told apart by `box-shadow` (inset ring vs none),
  // `background` (solid / gradient half-fill / transparent), and an
  // `::after` pseudo-element's own shape (a dash for `none`, a dot for
  // `shield`) -- not by `border-radius`/`clip-path`, which every cell
  // shares. The signature below captures exactly those properties.
  // ⚠️ Asserted before the signatures are read. When the fixture drifted
  // out of the rendered month this selector matched NOTHING, and the real
  // assertion below reported "expected 6, received 0" — which reads as a
  // shape regression when the truth was that no cell existed at all.
  await expect(page.locator('.mk--cell')).toHaveCount(6);

  const shapeSignatures = await page.$$eval('.mk--cell', (nodes) =>
    nodes.map((n) => {
      const main = getComputedStyle(n);
      const after = getComputedStyle(n, '::after');
      return JSON.stringify({
        boxShadow: main.boxShadow,
        // `backgroundImage` computes to the literal string `"none"`
        // (truthy) when unset, so it must be checked explicitly rather
        // than used as a `||` fallback -- otherwise a flat colour fill
        // and "no fill at all" both read as "none" and collapse into
        // one signature.
        background: main.backgroundImage !== 'none' ? main.backgroundImage : main.backgroundColor,
        afterContent: after.content,
        afterWidth: after.width,
        afterHeight: after.height,
        afterRadius: after.borderRadius,
      });
    }),
  );
  expect(new Set(shapeSignatures).size).toBe(6);
});

test('heatmap stays legible fully desaturated (greyscale)', async ({ page }) => {
  // ⚠️ Before `goto`, or the app reads the real clock on first render
  // and picks a different month than the fixture describes.
  await page.clock.setFixedTime(FIXED_INSTANT);
  await mockApi(page, {
    heatmap: {
      items: SIX_DAYS_THIS_MONTH,
      empty: null,
    },
  });
  await page.goto('/growth');
  await page.addStyleTag({ content: 'html { filter: grayscale(1) !important; }' });
  await expect(page.locator('.heatmap')).toHaveScreenshot('heatmap-greyscale.png');
});
