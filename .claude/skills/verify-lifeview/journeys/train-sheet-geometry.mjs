// An open Session -> the set sheet for Goblet Squat, never lifted, so its ramp-in cue
// makes it the tallest sheet -> measure it, at the three phone sizes in both themes.
// Proves ticket 144 D5: every control, the four effort buttons (151) included, sits above the
// action bar with the sheet unscrolled, the bar stays on screen, and no key is under 40px.
// The viewport is set and read back, because Playwright's "iPhone SE" is 320 x 568, not
// 375 x 667, and its "iPhone 13" viewport is 390 x 664 (the 844 includes browser chrome).
//
//   node .claude/skills/verify-lifeview/journeys/train-sheet-geometry.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, openSession, seedGym, stepOnChip } from '../scripts/train.mjs';

const SIZES = [
  { device: 'iPhone SE', width: 320, height: 568 },
  { device: 'iPhone 8', width: 375, height: 667 },
  { device: 'iPhone 13', width: 390, height: 844 },
  { device: 'iPhone 13', width: 390, height: 664 },
];

for (const { device, width, height } of SIZES) {
  for (const scheme of ['light', 'dark']) {
    await journey(`train-sheet-geometry-${width}x${height}-${scheme}`, async ({ page, step, db, seed }) => {
      seedGym(seed, db);
      await page.setViewportSize({ width, height });
      await openSession(page);
      const vp = page.viewportSize();
      if (vp.width !== width || vp.height !== height) throw new Error(`the viewport is ${vp.width}x${vp.height}, want ${width}x${height}`);
      await stepOnChip(blockOf(page, 'Goblet Squat'), 1).click();
      const d = dialogOf(page);
      await expect(d).toBeVisible();
      await expect(d.getByText('Enter 0 for bodyweight.')).toBeVisible();
      await page.waitForTimeout(700);
      const bar = await d.locator('.training-numpad__footer').boundingBox();
      const efforts = await d.locator('.training-numpad__effort-option').evaluateAll((els) =>
        els.map((e) => ({ text: e.textContent, top: e.getBoundingClientRect().top, bottom: e.getBoundingClientRect().bottom })),
      );
      const scroll = await d.locator('.training-numpad').evaluate((el) => ({ top: el.scrollTop, overflow: el.scrollHeight - el.clientHeight }));
      const keys = await d.locator('.training-numpad__key').evaluateAll((els) => els.map((e) => e.getBoundingClientRect().height));
      console.log(JSON.stringify({ size: `${width}x${height}`, scheme, barTop: bar.y, barBottom: bar.y + bar.height, efforts, scroll, minKey: Math.min(...keys) }));
      await step('set-sheet');
      if (efforts.length !== 4) throw new Error(`want 4 effort buttons, found ${efforts.length}`);
      for (const e of efforts) {
        if (e.bottom > bar.y) throw new Error(`effort "${e.text}" ends at ${e.bottom}, under the action bar that starts at ${bar.y}`);
      }
      if (bar.y + bar.height > height) throw new Error(`the action bar ends at ${bar.y + bar.height}, past the ${height}px screen`);
      if (scroll.top !== 0 || scroll.overflow > 0) throw new Error(`the sheet scrolls: ${JSON.stringify(scroll)}`);
      if (Math.min(...keys) < 40) throw new Error(`a key is ${Math.min(...keys)}px tall, want at least 40`);
    }, { device, colorScheme: scheme });
  }
}
