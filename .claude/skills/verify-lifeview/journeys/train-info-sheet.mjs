// An open Session -> the (i) on every exercise opens its form-cues dialog.
// Proves ticket 137: the dialog shows the exercise's name and its primary muscles
// from the real GET /exercises/<id> (a misread response shape blanked the whole
// app), with no page error. And ticket 141 D8: the sheet is opaque from its first
// frame and its content scrolls inside it, in the theme and width under test.
//
//   node .claude/skills/verify-lifeview/journeys/train-info-sheet.mjs
//   LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/train-info-sheet.mjs
//   LV_DEVICE='Desktop Chrome' node .claude/skills/verify-lifeview/journeys/train-info-sheet.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { dialogOf, openSession, seedGym } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-info-sheet-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  await openSession(page);
  const names = await page.locator('.training-exercise__name').allInnerTexts();
  if (names.length !== 9) throw new Error(`Card A has nine exercises, the page shows ${names.length}`);
  const d = dialogOf(page);

  for (const [i, name] of names.entries()) {
    await page.getByRole('button', { name: `Form cues for ${name}` }).click();
    await expect(d).toContainText(name);
    await expect(d).toContainText('Primary muscles');
    if (i === 0) {
      const first = await d.evaluate((el) => {
        const s = getComputedStyle(el);
        return { opacity: s.opacity, bg: s.backgroundColor };
      });
      await page.waitForTimeout(600);
      const geo = await d.evaluate((el) => {
        const info = el.querySelector('.training-info');
        const box = el.getBoundingClientRect();
        return {
          opacity: getComputedStyle(el).opacity,
          bg: getComputedStyle(el).backgroundColor,
          bottom: box.bottom,
          vh: window.innerHeight,
          infoBottom: info.getBoundingClientRect().bottom,
        };
      });
      if (first.opacity !== '1' || geo.opacity !== '1') throw new Error(`the sheet was see-through: ${JSON.stringify({ first, geo })}`);
      if (/rgba\(.*,\s*0?\.\d+\)/.test(geo.bg)) throw new Error(`the sheet background is not opaque: ${geo.bg}`);
      if (geo.bottom > geo.vh + 0.5 || geo.infoBottom > geo.bottom + 0.5) throw new Error(`the cues overflow their panel: ${JSON.stringify(geo)}`);
      await step(`info-sheet-${name.replace(/\W+/g, '-').toLowerCase()}`);
    }
    await d.getByRole('button', { name: 'Close' }).scrollIntoViewIfNeeded();
    await d.getByRole('button', { name: 'Close' }).click();
    await expect(d).toHaveCount(0);
  }
  await step('all-nine-opened');
}, { device, colorScheme: scheme });
