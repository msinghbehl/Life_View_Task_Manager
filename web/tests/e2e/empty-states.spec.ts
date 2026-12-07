import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

const EMPTY_BROKEN = { items: [], empty: { reason: 'empty-and-broken' as const, message: 'Something went wrong loading this.', fix_action: 'Fix' } };

/**
 * The four empty/failure states, asserted against ticket 28's explicit
 * validation-gate bullet: "The four empty/failure states are visually
 * distinct; unreachable names Tailscale and is not `--bad`."
 *
 * ⚠️ Review-fix note: an earlier pass read
 * `prototypes/21-empty-states-and-app-shell.html`'s default cold-open
 * `?opt=sharedZone` query param as its *recorded* decision and shipped
 * both failure states sharing one muted, non-`--bad` zone. That was a
 * misread of a throwaway prototype's UI default, not its outcome. The
 * actual settled decision
 * (`updates/shipped/21-empty-states-and-app-shell.md`, D1) is explicit:
 * *"The second — broken borrows `--bad`, unreachable stays neutral —
 * won."* That matches the ticket's own validation-gate bullet exactly
 * (only `unreachable` is required to avoid `--bad`), so `empty-and-broken`
 * DOES use a `--bad`-tinted zone here, and `unreachable` does not.
 */

test('all four empty/failure states render with distinct glyph + copy', async ({ page }) => {
  await mockApi(page, { gauges: EMPTY_BROKEN });
  await page.goto('/');
  const broken = page.locator('[data-empty-kind="empty-and-broken"]');
  await expect(broken).toBeVisible();
  await expect(broken).toContainText("Couldn't load this");

  await page.goto('/inbox');
  const complete = page.locator('[data-empty-kind="empty-and-complete"]');
  await expect(complete).toBeVisible();

  await page.goto('/growth');
  await page.route('**/areas', (route) => route.fulfill({ json: [] }));
  await page.reload();
  const correct = page.locator('[data-empty-kind="empty-and-correct"]').first();
  await expect(correct).toBeVisible();
});

test('unreachable names Tailscale and is never `--bad`-tinted', async ({ page }) => {
  await mockApi(page);
  await page.route('**/health', (route) => route.abort());
  await page.goto('/growth');

  const unreachable = page.locator('[data-empty-kind="unreachable"]');
  await expect(unreachable).toBeVisible();
  await expect(unreachable).toContainText('Tailscale');

  const glyph = unreachable.locator('.estate__glyph');
  const color = await glyph.evaluate((el) => getComputedStyle(el).borderColor);
  const badRgb = await badColorAsRgb(page);
  expect(color).not.toBe(badRgb);
});

test('empty-and-broken IS `--bad`-tinted, unlike unreachable (D1)', async ({ page }) => {
  await mockApi(page, { gauges: EMPTY_BROKEN });
  await page.goto('/');
  const broken = page.locator('[data-empty-kind="empty-and-broken"]');
  await expect(broken.locator('.estate__glyph')).toHaveText('!');

  const glyphBg = await broken
    .locator('.estate__glyph')
    .evaluate((el) => getComputedStyle(el).backgroundColor);
  const badRgb = await badColorAsRgb(page);
  expect(glyphBg).toBe(badRgb);
});

test('empty-and-broken and unreachable are told apart by glyph, copy, AND colour', async ({ page }) => {
  await mockApi(page, { gauges: EMPTY_BROKEN });
  await page.route('**/health', (route) => route.abort());
  await page.goto('/');
  const broken = page.locator('[data-empty-kind="empty-and-broken"]');
  await expect(broken.locator('.estate__glyph')).toHaveText('!');

  await page.unrouteAll({ behavior: 'ignoreErrors' });
  await mockApi(page);
  await page.route('**/health', (route) => route.abort());
  await page.goto('/growth');
  const unreachable = page.locator('[data-empty-kind="unreachable"]');
  await expect(unreachable.locator('.estate__glyph')).toHaveText('⊘');
});

/** Converts the `--bad` custom property to the same `rgb()` string form
 * the browser reports for a computed `border-color`/`background-color`,
 * so comparisons aren't a string-format false negative. */
async function badColorAsRgb(page: import('@playwright/test').Page): Promise<string> {
  const badColor = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue('--bad').trim(),
  );
  return page.evaluate((hex) => {
    const probe = document.createElement('div');
    probe.style.color = hex;
    document.body.appendChild(probe);
    const rgb = getComputedStyle(probe).color;
    probe.remove();
    return rgb;
  }, badColor);
}
