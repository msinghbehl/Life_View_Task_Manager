import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

test('app renders and does not crash when localStorage.getItem throws (simulates private window)', async ({ page }) => {
  // Simulate an environment where localStorage access throws (private window, blocked site data).
  // Inject a script BEFORE navigation to make localStorage throw when accessed.
  await page.addInitScript(() => {
    const throwingStorage = {
      getItem: () => {
        throw new Error('localStorage is disabled');
      },
      setItem: () => {
        throw new Error('localStorage is disabled');
      },
      removeItem: () => {
        throw new Error('localStorage is disabled');
      },
      clear: () => {
        throw new Error('localStorage is disabled');
      },
      key: () => null,
      length: 0,
    };
    Object.defineProperty(window, 'localStorage', {
      value: throwingStorage,
      writable: false,
    });
  });

  await mockApi(page);
  await page.goto('/');

  // App should render successfully even though localStorage throws on access.
  // The useTheme hook's try/catch should swallow the error and degrade to
  // no stored preference, falling back to prefers-color-scheme.
  await expect(page.locator('main')).toBeVisible();

  // The main heading should exist and be visible
  await expect(page.locator('h1')).toBeVisible();
});

test('theme persists across reload when localStorage works normally', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');

  // Get initial theme attribute
  const htmlElement = page.locator('html');
  const initialTheme = await htmlElement.evaluate((el) => el.getAttribute('data-theme'));

  // Call the theme setter via JavaScript to simulate toggling theme
  // (accessing the hook's setTheme function directly)
  const newTheme = initialTheme === 'light' || initialTheme === null ? 'dark' : 'light';
  await page.evaluate((theme) => {
    localStorage.setItem('lvtm-theme', theme);
    document.documentElement.setAttribute('data-theme', theme);
  }, newTheme);

  // Reload page
  await page.reload();

  // Theme attribute should be restored from localStorage before first paint
  // (thanks to the pre-paint script in index.html)
  const reloadedTheme = await htmlElement.evaluate((el) => el.getAttribute('data-theme'));
  expect(reloadedTheme).toBe(newTheme);
});
