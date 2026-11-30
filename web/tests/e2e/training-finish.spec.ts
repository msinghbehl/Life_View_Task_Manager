import { test, expect, type Page } from '@playwright/test';
import { mockTraining, psIdForSlot, type TrainingScenario } from './trainingFixtures';

/**
 * Ticket 148 -- Finish is not next to the rest timer. The count and the
 * timer live in a sticky bar under the header; Finish closes the list and,
 * with sets unlogged, takes two taps.
 */

const BENCH = psIdForSlot(11);
const ROW = psIdForSlot(12);
const SET = { reps: 10, load: 1350 };
const ONE_LOGGED: TrainingScenario = { openSessionId: 501, initialLogged: { [BENCH]: [SET] } };
const ALL_LOGGED: TrainingScenario = {
  openSessionId: 501,
  initialLogged: { [BENCH]: [SET, SET, SET], [ROW]: [SET, SET, SET] },
};

const finishButton = (page: Page) => page.getByRole('button', { name: /^Finish/ });
const bar = (page: Page) => page.locator('.training-bar');

/** Counts `POST /sessions/{id}/finish` as the page sends it. */
function countFinishes(page: Page) {
  const seen = { n: 0 };
  page.on('request', (req) => {
    if (req.method() === 'POST' && /\/sessions\/\d+\/finish$/.test(new URL(req.url()).pathname)) seen.n += 1;
  });
  return seen;
}

async function open(page: Page, scenario: TrainingScenario) {
  await mockTraining(page, scenario);
  await page.goto('/train?program_id=1');
  await expect(page.locator('.training-exercise')).toHaveCount(2);
}

async function logSet(page: Page, position: number) {
  await page.locator('.training-exercise', { hasText: 'Bench Press' }).getByRole('button', { name: String(position), exact: true }).click();
  await page.getByRole('button', { name: 'Log set' }).click();
}

test('the count and the rest timer sit in the top bar once a set is logged', async ({ page }) => {
  await open(page, { openSessionId: 501 });
  await expect(bar(page).getByText('0 of 6 sets')).toBeVisible();
  await expect(bar(page).getByRole('timer')).toHaveCount(0);

  await logSet(page, 1);
  await expect(bar(page).getByText('1 of 6 sets')).toBeVisible();
  await expect(bar(page).getByRole('timer')).toHaveText('Rest 1:30');
  await expect(bar(page).getByRole('button', { name: '+30 s' })).toBeVisible();
  await expect(bar(page).getByRole('button', { name: 'Skip rest' })).toBeVisible();
});

test('nothing in the top bar finishes the session', async ({ page }) => {
  await open(page, ONE_LOGGED);
  await logSet(page, 2);
  await expect(bar(page).getByRole('timer')).toBeVisible();

  await expect(bar(page).getByRole('button', { name: /finish/i })).toHaveCount(0);

  const finishes = countFinishes(page);
  await bar(page).getByRole('button', { name: '+30 s' }).click();
  await bar(page).getByRole('button', { name: 'Skip rest' }).click();
  await expect(bar(page).getByRole('timer')).toHaveCount(0);
  await page.waitForTimeout(200);
  expect(finishes.n).toBe(0);
  await expect(page.getByText('Session logged')).toHaveCount(0);
});

test('the bar sticks to the top while the page scrolls, and Finish does not', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 420 });
  await open(page, ONE_LOGGED);
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect(finishButton(page)).toBeInViewport();
  await expect(bar(page)).toBeInViewport({ ratio: 1 });
  expect((await bar(page).boundingBox())!.y).toBe(0);

  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(finishButton(page)).not.toBeInViewport();
});

test('Finish comes after the last exercise', async ({ page }) => {
  await open(page, ONE_LOGGED);
  const lastExercise = (await page.locator('.training-exercise').last().boundingBox())!;
  const finish = (await finishButton(page).boundingBox())!;
  expect(finish.y).toBeGreaterThanOrEqual(lastExercise.y + lastExercise.height);
});

test('Finish with sets unlogged needs two taps', async ({ page }) => {
  await open(page, ONE_LOGGED);
  const finishes = countFinishes(page);

  await finishButton(page).click();
  await expect(page.getByRole('button', { name: 'Finish with 5 sets not logged? Tap again' })).toBeVisible();
  await page.waitForTimeout(200);
  expect(finishes.n).toBe(0);
  await expect(page.getByText('Session logged')).toHaveCount(0);

  await finishButton(page).click();
  await expect(page.getByText('Session logged')).toBeVisible();
  expect(finishes.n).toBe(1);
});

test('logging a set after the first tap disarms Finish', async ({ page }) => {
  await open(page, ONE_LOGGED);
  const finishes = countFinishes(page);

  await finishButton(page).click();
  await expect(page.getByRole('button', { name: 'Finish with 5 sets not logged? Tap again' })).toBeVisible();

  await logSet(page, 2);
  await expect(page.getByText('2 of 6 sets')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Finish', exact: true })).toBeVisible();

  await finishButton(page).click();
  await expect(page.getByRole('button', { name: 'Finish with 4 sets not logged? Tap again' })).toBeVisible();
  expect(finishes.n).toBe(0);
});

test('a count that returns to where Finish was armed does not re-arm it', async ({ page }) => {
  await open(page, ONE_LOGGED);
  await finishButton(page).click();
  await expect(page.getByRole('button', { name: 'Finish with 5 sets not logged? Tap again' })).toBeVisible();

  await logSet(page, 2);
  await expect(page.getByText('2 of 6 sets')).toBeVisible();
  await page.getByRole('button', { name: /^Edit set 2/ }).click();
  await page.getByRole('button', { name: 'Remove set' }).click();
  await page.getByRole('button', { name: 'Tap again to remove' }).click();
  await expect(page.getByText('1 of 6 sets')).toBeVisible();

  await expect(page.getByRole('button', { name: 'Finish', exact: true })).toBeVisible();
});

test('Finish with every set logged takes one tap', async ({ page }) => {
  await open(page, ALL_LOGGED);
  const finishes = countFinishes(page);

  await expect(page.getByText('6 of 6 sets')).toBeVisible();
  await finishButton(page).click();
  await expect(page.getByText('Session logged')).toBeVisible();
  expect(finishes.n).toBe(1);
});

test('the finish receipt shows each Gain from the finish response, and none for gains: []', async ({ page }) => {
  await open(page, {
    ...ALL_LOGGED,
    finishGains: [
      { exercise_id: 1, name: 'Bench Press', load: 1350, reps: 6, timed: false },
      { exercise_id: 2, name: 'Pull-Up', load: 0, reps: 12, timed: false },
      { exercise_id: 3, name: 'Plank', load: 0, reps: 45, timed: true },
    ],
  });
  await finishButton(page).click();
  await expect(page.getByText('Session logged')).toBeVisible();
  const lines = page.locator('.session-gain');
  await expect(lines).toHaveCount(3);
  await expect(lines.nth(0)).toHaveText('Gain: Bench Press 135 lb × 6');
  await expect(lines.nth(1)).toHaveText('Gain: Pull-Up × 12');
  await expect(lines.nth(2)).toHaveText('Gain: Plank 45 s');
});

test('a finish with no Gain renders no Gain line', async ({ page }) => {
  await open(page, ALL_LOGGED);
  await finishButton(page).click();
  await expect(page.getByText('Session logged')).toBeVisible();
  await expect(page.locator('.session-gain')).toHaveCount(0);
});
