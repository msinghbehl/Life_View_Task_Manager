import { expect, test } from '@playwright/test';
import { setTheme } from './fixtures';
import { mockCountdown } from './countdownFixtures';

// Ticket 147c: the Countdown block at the two phone widths the app is used
// at, in both themes. `missed` carries every line: a missed lift, a due lift,
// the gym week, the weight line and yesterday's breach.

for (const theme of ['light', 'dark'] as const) {
  for (const width of [320, 390]) {
    test(`countdown block, ${theme}, ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await mockCountdown(page, 'missed');
      await page.goto('/');
      await setTheme(page, theme);
      await page.reload();
      await page.addStyleTag({ content: 'nav[aria-label="Primary"] { visibility: hidden; }' });
      const block = page.getByTestId('countdown');
      await expect(block.getByRole('button', { name: 'Mark "Gym" done' })).toBeVisible();
      await expect(block.locator('.gauge-row')).toBeVisible();
      await expect(block).toHaveScreenshot(`countdown-${theme}-${width}.png`);
    });
  }
}
