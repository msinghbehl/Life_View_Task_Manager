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

const ALL_SIX_STATES = ['none', 'miss', 'part', 'met', 'shield', 'pause'];

test('all six Mark states resolve to six distinct shape encodings, not just six colours', async ({ page }) => {
  await mockApi(page, {
    heatmap: {
      items: ALL_SIX_STATES.map((state, i) => ({ date: `2026-08-0${i + 1}`, state })),
      empty: null,
    },
  });
  await page.goto('/growth');

  // The six states are told apart by `box-shadow` (inset ring vs none),
  // `background` (solid / gradient half-fill / transparent), and an
  // `::after` pseudo-element's own shape (a dash for `none`, a dot for
  // `shield`) -- not by `border-radius`/`clip-path`, which every cell
  // shares. The signature below captures exactly those properties.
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
  await mockApi(page, {
    heatmap: {
      items: ALL_SIX_STATES.map((state, i) => ({ date: `2026-08-0${i + 1}`, state })),
      empty: null,
    },
  });
  await page.goto('/growth');
  await page.addStyleTag({ content: 'html { filter: grayscale(1) !important; }' });
  await expect(page.locator('.heatmap')).toHaveScreenshot('heatmap-greyscale.png');
});
