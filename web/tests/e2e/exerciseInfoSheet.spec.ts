import { test, expect, type Page } from '@playwright/test';
import exerciseBase from './fixtures/training/exercise-detail.json' with { type: 'json' };
import sessionBase from './fixtures/training/session-detail.json' with { type: 'json' };

/**
 * The `ⓘ form` Sheet (ticket 111) -- cues, the two-frame diagram, the
 * mechanical facts, and the `demo_url` link, exercised against the real
 * `GET /exercises/{id}` shape (`api_routes/training_exercises.py`).
 *
 * ⚠️ Deliberately self-contained rather than extending
 * `trainingFixtures.ts`'s shared `mockTraining` -- that file is shared by
 * every other `/train` spec, and this ticket only needs one open Session
 * with exactly one exercise whose detail varies per test. Routes are
 * registered directly here so this file never touches a fixture another
 * ticket's tests also rely on. The payloads still spread the server-shaped
 * bases in `fixtures/training/*.json` (ticket 142 D4): a hand-typed copy is how
 * `muscles` shipped as an array while the route returned an object.
 */

const PROGRAM = { id: 1, area_id: 1, habit_id: 1, name: 'Push day', active: true, deleted: false };
const PRESCRIBED_SET = { ...sessionBase.exercises[0].prescribed_set, id: 9001 };

interface ExerciseOverrides {
  force?: string | null;
  mechanic?: string | null;
  equipment?: string | null;
  level?: string | null;
  cues?: string[];
  images?: string[];
  demo_url?: string | null;
  muscles?: { primary: string[]; secondary: string[] };
}

function exerciseDetail(overrides: ExerciseOverrides = {}) {
  return {
    ...exerciseBase,
    force: overrides.force !== undefined ? overrides.force : 'push',
    mechanic: overrides.mechanic !== undefined ? overrides.mechanic : 'compound',
    equipment: overrides.equipment !== undefined ? overrides.equipment : 'barbell',
    level: overrides.level !== undefined ? overrides.level : 'intermediate',
    cues: overrides.cues ?? ['Brace your core.', 'Keep a neutral spine.'],
    images: overrides.images ?? ['Bench_Press/0.jpg', 'Bench_Press/1.jpg'],
    demo_url: overrides.demo_url !== undefined ? overrides.demo_url : null,
    muscles: overrides.muscles ?? exerciseBase.muscles,
  };
}

async function mockOneExerciseSession(page: Page, overrides: ExerciseOverrides = {}) {
  await page.route('**/programs', (route) => route.fulfill({ json: [PROGRAM] }));
  await page.route('**/sessions/today*', (route) =>
    route.fulfill({
      json: {
        status: 'open',
        session: {
          session: sessionBase.session,
          exercises: [{ prescribed_set: PRESCRIBED_SET, logged_sets: [], warmups: [] }],
          prescribed_sets: PRESCRIBED_SET.target_sets,
          logged_sets: 0,
          bouts: [],
        },
      },
    }),
  );
  await page.route('**/exercises/101', (route) => route.fulfill({ json: exerciseDetail(overrides) }));
  await page.route(/\/bouts\?since=/, (route) => route.fulfill({ json: [] }));
}

/** A 1x1 transparent PNG -- stands in for the real upstream image so
 * tests never depend on live network access to raw.githubusercontent.com
 * (non-deterministic, slow, and an unwanted live call from a test suite). */
const ONE_PIXEL_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
  'base64',
);

async function mockImageHost(page: Page) {
  await page.route('https://raw.githubusercontent.com/**', (route) =>
    route.fulfill({ status: 200, contentType: 'image/png', body: ONE_PIXEL_PNG }),
  );
}

async function openInfoSheet(page: Page) {
  await page.goto('/train?program_id=1');
  await page.getByRole('button', { name: 'Form cues for Bench Press' }).click();
  return page.getByRole('dialog');
}

test('renders cues, both frames, facts and a demo link for a complete row', async ({ page }) => {
  await mockOneExerciseSession(page, { demo_url: 'https://example.com/bench-demo' });
  await mockImageHost(page);
  const dialog = await openInfoSheet(page);

  await expect(dialog.getByText('Brace your core.')).toBeVisible();
  await expect(dialog.getByText('Keep a neutral spine.')).toBeVisible();
  await expect(dialog.locator('.training-info__frame-img')).toHaveCount(2);
  await expect(dialog.getByText('chest')).toBeVisible();
  await expect(dialog.getByText('push')).toBeVisible();
  await expect(dialog.getByRole('link', { name: 'Watch a trusted demo ↗' })).toHaveAttribute(
    'href',
    'https://example.com/bench-demo',
  );
});

test('no demo_url renders no dead link, only a disabled control', async ({ page }) => {
  await mockOneExerciseSession(page, { demo_url: null });
  await mockImageHost(page);
  const dialog = await openInfoSheet(page);

  // No `<a>` at all -- not an empty href, not a link with no destination.
  await expect(dialog.locator('a')).toHaveCount(0);
  const disabledDemo = dialog.getByRole('button', { name: 'No demo linked' });
  await expect(disabledDemo).toBeVisible();
  await expect(disabledDemo).toBeDisabled();
});

test('empty images renders cues alone, no broken image box', async ({ page }) => {
  await mockOneExerciseSession(page, { images: [] });
  const dialog = await openInfoSheet(page);

  await expect(dialog.getByText('Brace your core.')).toBeVisible();
  await expect(dialog.locator('img')).toHaveCount(0);
  await expect(dialog.locator('.training-info__frame-unreachable')).toHaveCount(0);
});

test('empty instructions renders the facts alone', async ({ page }) => {
  await mockOneExerciseSession(page, { cues: [] });
  await mockImageHost(page);
  const dialog = await openInfoSheet(page);

  await expect(dialog.locator('.training-info__cues')).toHaveCount(0);
  await expect(dialog.getByText('chest')).toBeVisible();
  await expect(dialog.getByText('push')).toBeVisible();
});

test('a null force/mechanic/equipment/level omits its row rather than an empty label', async ({
  page,
}) => {
  await mockOneExerciseSession(page, { force: null, mechanic: null, equipment: null, level: null });
  await mockImageHost(page);
  const dialog = await openInfoSheet(page);

  // Only the muscle facts remain -- two `<dt>` rows (primary + secondary).
  await expect(dialog.locator('.training-info__fact')).toHaveCount(2);
  await expect(dialog.getByText('Primary muscles')).toBeVisible();
  await expect(dialog.getByText('Secondary muscles')).toBeVisible();
});

test('a failed image load shows the neutral unreachable state, not a broken image', async ({ page }) => {
  await mockOneExerciseSession(page);
  // Simulate "no network for images" (ticket 21: images are not in the
  // offline cache) without actually going offline for the whole page --
  // only the upstream image host is made to fail.
  await page.route('https://raw.githubusercontent.com/**', (route) => route.abort('failed'));
  const dialog = await openInfoSheet(page);

  await expect(dialog.locator('.training-info__frame-unreachable')).toHaveCount(2);
  await expect(dialog.locator('.training-info__frame-img')).toHaveCount(0);
});

test('cues are rendered as text, never HTML -- an injected <script> is escaped', async ({ page }) => {
  const payload = '<script>window.__xss = true;</script>';
  await mockOneExerciseSession(page, { cues: [payload] });
  await mockImageHost(page);
  const dialog = await openInfoSheet(page);

  // The literal text is visible as a cue...
  await expect(dialog.locator('.training-info__cues li')).toHaveText(payload);
  // ...and it was never parsed as markup: no script tag exists in the
  // DOM, and the page-level flag the payload would have set never got
  // set.
  await expect(page.locator('script', { hasText: '__xss' })).toHaveCount(0);
  const flagged = await page.evaluate(() => (window as unknown as { __xss?: boolean }).__xss);
  expect(flagged).toBeUndefined();
});

test('no network write of any kind fires while the form Sheet is open (no LLM, no mutation)', async ({
  page,
}) => {
  await mockOneExerciseSession(page);
  await mockImageHost(page);
  const nonGetRequests: string[] = [];
  page.on('request', (req) => {
    if (req.method() !== 'GET') nonGetRequests.push(`${req.method()} ${req.url()}`);
  });

  const dialog = await openInfoSheet(page);
  await expect(dialog).toBeVisible();
  await page.waitForTimeout(200);

  expect(nonGetRequests).toEqual([]);
});

test('the form Sheet traps focus with a disabled control present, and Escape returns focus to the trigger', async ({
  page,
  browserName,
}) => {
  test.skip(browserName === 'webkit', 'WebKit-only focus-restore timing gap, see accessibility.spec.ts');
  // No demo_url -> the disabled "No demo linked" button sits right next
  // to the always-present "Close" button, which is exactly the frozen-Tab
  // regression shape: a disabled control among the focusable set that
  // must be skipped, never landed on, never freezing Tab.
  await mockOneExerciseSession(page, { demo_url: null });
  await mockImageHost(page);
  await page.goto('/train?program_id=1');
  const trigger = page.getByRole('button', { name: 'Form cues for Bench Press' });
  await trigger.click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();

  const closeButton = dialog.getByRole('button', { name: 'Close' });
  const disabledDemo = dialog.getByRole('button', { name: 'No demo linked' });
  await expect(closeButton).toBeFocused();

  // Tab must never land on the disabled control, and must never freeze --
  // with only one real focusable control, it wraps back to itself.
  await page.keyboard.press('Tab');
  await expect(closeButton).toBeFocused();
  await expect(disabledDemo).not.toBeFocused();

  await page.keyboard.press('Shift+Tab');
  await expect(closeButton).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
});

test('the Close button also closes the Sheet', async ({ page }) => {
  await mockOneExerciseSession(page);
  await mockImageHost(page);
  const dialog = await openInfoSheet(page);
  await dialog.getByRole('button', { name: 'Close' }).click();
  await expect(dialog).toHaveCount(0);
});

/**
 * Ticket 141 D8. A long exercise (three long cues, four secondary muscles)
 * overflowed the sheet's panel, so the exercise cards behind showed through
 * the cue text. The panel is opaque; its content must scroll inside it.
 */
test.describe('a tall info sheet', () => {
  const LONG_CUES = Array.from(
    { length: 6 },
    (_, i) =>
      `Step ${i + 1}. Stand holding a light kettlebell by the horns close to your chest and squat down between your legs until your hamstrings are on your calves.`,
  );

  for (const theme of ['light', 'dark'] as const) {
    test(`scrolls inside an opaque panel (${theme})`, async ({ page }) => {
      await page.setViewportSize({ width: 390, height: 700 });
      // The sheet slides in; measure it where it settles.
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await mockOneExerciseSession(page, {
        cues: LONG_CUES,
        muscles: { primary: ['quadriceps'], secondary: ['calves', 'glutes', 'hamstrings', 'shoulders'] },
      });
      await mockImageHost(page);
      await page.goto('/train?program_id=1');
      await page.evaluate((t) => document.documentElement.setAttribute('data-theme', t), theme);
      await page.getByRole('button', { name: 'Form cues for Bench Press' }).click();
      const dialog = page.getByRole('dialog');
      await expect(dialog.getByText('Step 6.')).toBeAttached();

      const { sheet, body } = await dialog.evaluate((el) => {
        const info = el.querySelector('.training-info') as HTMLElement;
        const box = el.getBoundingClientRect();
        const bg = getComputedStyle(el).backgroundColor;
        return {
          sheet: { top: box.top, bottom: box.bottom, bg },
          body: { scrollTop: info.scrollTop, scrollHeight: info.scrollHeight, clientHeight: info.clientHeight, bottom: info.getBoundingClientRect().bottom },
        };
      });
      // The panel stays inside the viewport and its content scrolls within it.
      expect(sheet.top).toBeGreaterThanOrEqual(0);
      expect(sheet.bottom).toBeLessThanOrEqual(700);
      expect(body.scrollHeight).toBeGreaterThan(body.clientHeight);
      // It opens at the top (the name and the diagram), not scrolled down to the Close button it focuses.
      expect(body.scrollTop).toBe(0);
      expect(body.bottom).toBeLessThanOrEqual(sheet.bottom + 0.5);
      // Opaque: no alpha channel under 1.
      expect(sheet.bg).not.toMatch(/rgba\(.*,\s*0?\.\d+\)/);

      await dialog.getByRole('button', { name: 'Close' }).scrollIntoViewIfNeeded();
      const close = await dialog.getByRole('button', { name: 'Close' }).boundingBox();
      expect(close!.y + close!.height).toBeLessThanOrEqual(sheet.bottom + 0.5);
    });
  }
});

test('the sheet is never see-through while it slides in', async ({ page }) => {
  // Ticket 141 D8: a screenshot taken in the 300ms entry animation showed the
  // page's cards through the panel, because the keyframes faded opacity.
  await mockOneExerciseSession(page);
  await mockImageHost(page);
  await page.goto('/train?program_id=1');
  await page.getByRole('button', { name: 'Form cues for Bench Press' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeAttached();
  const { opacity, background } = await dialog.evaluate((el) => {
    const style = getComputedStyle(el);
    return { opacity: style.opacity, background: style.backgroundColor };
  });
  expect(opacity).toBe('1');
  expect(background).not.toMatch(/rgba\(.*,\s*0?\.\d+\)/);
});
