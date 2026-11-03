import { test, expect } from '@playwright/test';
import { mockApi, setTheme } from './fixtures';
import { mockFitness } from './areaFixtures';

const SIZES = [
  { name: '390', width: 390, height: 844 },
  { name: '1280', width: 1280, height: 900 },
] as const;

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`Fitness Area page, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockFitness(page);
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByTestId('area-page')).toBeVisible();
      await expect(page.locator('.measure-chart__dot').first()).toBeVisible();
      await expect(page).toHaveScreenshot(`fitness-area-${theme}-${size.name}.png`, { fullPage: true });
    });

    test(`Areas hub, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockApi(page);
      await page.goto('/areas');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.locator('.area-item').first()).toBeVisible();
      await expect(page).toHaveScreenshot(`areas-hub-${theme}-${size.name}.png`, { fullPage: true });
    });
  }
}
