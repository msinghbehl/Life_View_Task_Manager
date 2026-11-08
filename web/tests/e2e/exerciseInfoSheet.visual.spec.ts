import { test, expect, type Page } from '@playwright/test';
import { setTheme } from './fixtures';

/**
 * Visual regression for the `ⓘ form` Sheet (ticket 111) -- mirrors
 * `training.visual.spec.ts`'s own iPhone-width-first sizing rather than
 * the page-wide `BREAKPOINTS` in `fixtures.ts` (`/train` targets the
 * phone specifically), plus the ticket's required 1024px check.
 */

const SIZES = [
  { name: '390', width: 390, height: 844 },
  { name: '1024', width: 1024, height: 900 },
];

const PROGRAM = { id: 1, area_id: 1, habit_id: 1, name: 'Push day', active: true, deleted: false };
const PRESCRIBED_SET = {
  id: 9001,
  session_id: 501,
  exercise_id: 101,
  position: 0,
  target_sets: 3,
  rep_lo: 8,
  rep_hi: 10,
  load: 1350,
};

const ONE_PIXEL_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
  'base64',
);

async function mockOpenInfoSheet(page: Page) {
  await page.route('**/programs', (route) => route.fulfill({ json: [PROGRAM] }));
  await page.route('**/sessions/today*', (route) =>
    route.fulfill({
      json: {
        status: 'open',
        session: {
          session: {
            id: 501,
            program_id: 1,
            card_id: 1,
            occurred_on: '2026-09-30',
            opened_at: '2026-09-30T18:00:00.000Z',
            finished_at: null,
            source: 'web',
            deleted_at: null,
          },
          exercises: [{ prescribed_set: PRESCRIBED_SET, logged_sets: [], rir: null, warmups: [] }],
          prescribed_sets: PRESCRIBED_SET.target_sets,
          logged_sets: 0,
        },
      },
    }),
  );
  await page.route('**/exercises/101', (route) =>
    route.fulfill({
      json: {
        id: 101,
        slug: 'bench-press',
        name: 'Bench Press',
        force: 'push',
        mechanic: 'compound',
        equipment: 'barbell',
        level: 'intermediate',
        cues: ['Brace your core before unracking.', 'Keep a neutral spine throughout.', 'Drive the bar in a straight line.'],
        images: ['Bench_Press/0.jpg', 'Bench_Press/1.jpg'],
        demo_url: 'https://example.com/bench-demo',
        muscles: [
          { muscle: 'chest', role: 'primary' },
          { muscle: 'shoulders', role: 'primary' },
          { muscle: 'triceps', role: 'secondary' },
        ],
        deleted: false,
      },
    }),
  );
  await page.route('https://raw.githubusercontent.com/**', (route) =>
    route.fulfill({ status: 200, contentType: 'image/png', body: ONE_PIXEL_PNG }),
  );
}

for (const theme of ['light', 'dark'] as const) {
  for (const size of SIZES) {
    test(`Exercise info Sheet, ${theme}, ${size.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockOpenInfoSheet(page);
      await page.goto('/train?program_id=1');
      await setTheme(page, theme);
      await page.reload();

      await page.getByRole('button', { name: 'Form cues for Bench Press' }).click();
      const dialog = page.getByRole('dialog');
      await expect(dialog).toBeVisible();
      await expect(dialog.locator('.training-info__frame-img')).toHaveCount(2);

      await expect(page).toHaveScreenshot(`exercise-info-sheet-${theme}-${size.name}.png`);
    });
  }
}
