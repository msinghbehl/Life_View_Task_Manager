import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { setTheme } from './fixtures';
import { mockTraining } from './trainingFixtures';
import { mockCardEditor, type CardEditorScenario } from './cardEditorFixtures';

/**
 * Ticket 153: `/train/program` edits a Card any time. Rows read where the next
 * Session opens; the sheet prefills from there and sends all four figures
 * back (D3); a new exercise starts over; reorder sends the whole order;
 * Remove says what it does before it does it.
 */

const panel = (page: Page, card: string) => page.getByRole('region', { name: new RegExp(`^${card}`) });
const rows = (page: Page, card: string) => panel(page, card).getByRole('button', { name: /^Edit / });

async function open(page: Page, scenario: CardEditorScenario = {}) {
  const calls = await mockCardEditor(page, scenario);
  await page.goto('/train/program?program_id=1');
  await expect(panel(page, 'Full Body A')).toBeVisible();
  return calls;
}

async function editRow(page: Page, name: string) {
  await page.getByRole('button', { name: `Edit ${name}` }).click();
  return page.getByRole('dialog', { name: `Edit ${name}` });
}

test('/train links to the editor quietly', async ({ page }) => {
  await mockTraining(page, {});
  await mockCardEditor(page);
  await page.goto('/train?program_id=1');
  await page.getByRole('link', { name: 'Edit cards' }).click();
  await expect(page).toHaveURL(/\/train\/program\?program_id=1$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Edit cards' })).toBeVisible();
});

test('renders every Card and its Slots in order, figures as the next Session opens', async ({ page }) => {
  await open(page);
  await expect(page.getByRole('heading', { level: 2 })).toHaveText(['Full Body A2', 'Full Body B4', 'Full Body C1']);
  await expect(rows(page, 'Full Body B')).toHaveText([
    'Leg Press3 × 8-10 · opens at 220.0 lb',
    'Dumbbell Bicep Curl2 × 12-15 · opens at 25.0 lb',
    'Pullups2 × 6-10 · bodyweight',
    'Cable Crunch3 × 12-15 — weight TBD',
  ]);
  await expect(rows(page, 'Full Body A').nth(1)).toHaveText('Plank3 × 30-60 s · bodyweight');
  await expect(page.getByRole('note')).toHaveCount(0);
});

test('an open session is named, and the page still edits', async ({ page }) => {
  await open(page, { sessionOpen: true });
  await expect(page.getByRole('note')).toHaveText('A session is open. Changes start with the next one.');
  await expect(rows(page, 'Full Body B').first()).toBeEnabled();
});

test.describe('the edit sheet', () => {
  test('prefills every figure from the next prescription', async ({ page }) => {
    await open(page);
    const d = await editRow(page, 'Dumbbell Bicep Curl');
    await expect(d.getByLabel('Sets')).toHaveValue('2');
    await expect(d.getByLabel('Rep low')).toHaveValue('12');
    await expect(d.getByLabel('Rep high')).toHaveValue('15');
    await expect(d.getByLabel('Opens at (lb)')).toHaveValue('25.0');
    await expect(d.getByRole('button', { name: 'Save' })).toBeDisabled();
  });

  test('a rep-range edit sends all four, the weight as shown', async ({ page }) => {
    const calls = await open(page);
    const d = await editRow(page, 'Dumbbell Bicep Curl');
    await d.getByLabel('Rep low').fill('10');
    await d.getByLabel('Rep high').fill('12');
    await d.getByRole('button', { name: 'Save' }).click();
    await expect(d).toHaveCount(0);
    expect(calls.edits).toEqual([{ slotId: 22, body: { target_sets: 2, rep_lo: 10, rep_hi: 12, load: 250 } }]);
    await expect(rows(page, 'Full Body B').nth(1)).toHaveText('Dumbbell Bicep Curl2 × 10-12 · opens at 25.0 lb');
  });

  test('a weight edit sends the typed pounds as a scaled integer', async ({ page }) => {
    const calls = await open(page);
    const d = await editRow(page, 'Leg Press');
    await d.getByLabel('Opens at (lb)').fill('232.5');
    await d.getByRole('button', { name: 'Save' }).click();
    await expect(d).toHaveCount(0);
    expect(calls.edits[0].body).toEqual({ target_sets: 3, rep_lo: 8, rep_hi: 10, load: 2325 });
  });

  test('an exercise change starts over: load 0, increment null', async ({ page }) => {
    const calls = await open(page);
    const d = await editRow(page, 'Dumbbell Bicep Curl');
    await d.getByRole('button', { name: 'Change exercise (Dumbbell Bicep Curl)' }).click();
    await d.getByLabel('Search exercises').fill('curl');
    await expect(d.getByRole('list', { name: 'Exercises' }).getByRole('button')).toHaveText([/^Hammer Curl/]);
    await d.getByRole('button', { name: /^Hammer Curl/ }).click();
    await expect(d.getByLabel('Opens at (lb)')).toHaveValue('');
    await expect(d.getByTestId('slot-starts-over')).toHaveText('Hammer Curl starts over at what you lift.');
    await d.getByRole('button', { name: 'Save' }).click();
    await expect(d).toHaveCount(0);
    expect(calls.edits).toEqual([
      { slotId: 22, body: { exercise_id: 231, target_sets: 2, rep_lo: 12, rep_hi: 15, load: 0, increment: null } },
    ]);
    await expect(rows(page, 'Full Body B').nth(1)).toHaveText('Hammer Curl2 × 12-15 — weight TBD');
  });

  test('a hold counts seconds', async ({ page }) => {
    await open(page);
    const d = await editRow(page, 'Plank');
    await expect(d.getByLabel('Seconds low')).toHaveValue('30');
    await expect(d.getByLabel('Seconds high')).toHaveValue('60');
  });

  test('a range upside down is refused before it is sent', async ({ page }) => {
    const calls = await open(page);
    const d = await editRow(page, 'Leg Press');
    await d.getByLabel('Rep low').fill('12');
    await expect(d.getByText('The top of the range is below its bottom.')).toBeVisible();
    await expect(d.getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(calls.edits).toEqual([]);
  });

  test("the server's refusal is shown", async ({ page }) => {
    await open(page, { refuse: { status: 409, detail: 'card 2 already has a live slot (22) for exercise 212' } });
    const d = await editRow(page, 'Leg Press');
    await d.getByLabel('Sets').fill('4');
    await d.getByRole('button', { name: 'Save' }).click();
    await expect(d.getByText('card 2 already has a live slot (22) for exercise 212')).toBeVisible();
  });
});

test.describe('reorder', () => {
  test('Up and Down send the whole order', async ({ page }) => {
    const calls = await open(page);
    const b = panel(page, 'Full Body B');
    await expect(b.getByRole('button', { name: 'Move Leg Press up' })).toBeDisabled();
    await expect(b.getByRole('button', { name: 'Move Cable Crunch down' })).toBeDisabled();
    await b.getByRole('button', { name: 'Move Leg Press down' }).click();
    await expect(rows(page, 'Full Body B').first()).toHaveText(/^Dumbbell Bicep Curl/);
    await b.getByRole('button', { name: 'Move Cable Crunch up' }).click();
    await expect(rows(page, 'Full Body B').nth(2)).toHaveText(/^Cable Crunch/);
    expect(calls.orders).toEqual([
      { cardId: 2, body: { slot_ids: [22, 21, 23, 24] } },
      { cardId: 2, body: { slot_ids: [22, 21, 24, 23] } },
    ]);
  });
});

test.describe('remove', () => {
  test('says what it does, then soft-deletes', async ({ page }) => {
    const calls = await open(page);
    const d = await editRow(page, 'Leg Press');
    await d.getByRole('button', { name: 'Remove Leg Press' }).click();
    await expect(d.getByTestId('remove-effect')).toHaveText('Full Body B stops doing Leg Press. Past sessions keep it.');
    expect(calls.removes).toEqual([]);
    await d.getByRole('button', { name: 'Remove Leg Press' }).click();
    await expect(d).toHaveCount(0);
    expect(calls.removes).toEqual([21]);
    await expect(rows(page, 'Full Body B')).toHaveCount(3);
  });

  test("a Card's last exercise has no Remove", async ({ page }) => {
    await open(page);
    const d = await editRow(page, 'Hack Squat');
    await expect(d.getByRole('button', { name: /^Remove/ })).toHaveCount(0);
    await expect(d.getByText('Full Body C needs at least one exercise, so this one stays.')).toBeVisible();
  });
});

test.describe('add', () => {
  test('picks from what the Card does not already do, then sends the figures', async ({ page }) => {
    const calls = await open(page);
    await page.getByRole('button', { name: 'Add exercise to Full Body B' }).click();
    const d = page.getByRole('dialog', { name: 'Add to Full Body B' });
    await d.getByLabel('Search exercises').fill('c');
    const results = d.getByRole('list', { name: 'Exercises' }).getByRole('button');
    await expect(results).toHaveText([/^Hammer Curl/, /^Chin-Up/]);
    await d.getByRole('button', { name: /^Chin-Up/ }).click();
    await expect(d.getByLabel('Sets')).toHaveValue('3');
    await d.getByRole('button', { name: 'Add Chin-Up' }).click();
    await expect(d).toHaveCount(0);
    expect(calls.adds).toEqual([
      { cardId: 2, body: { exercise_id: 233, target_sets: 3, rep_lo: 8, rep_hi: 10, load: 0 } },
    ]);
    await expect(rows(page, 'Full Body B').last()).toHaveText('Chin-Up3 × 8-10 — weight TBD');
  });

  test('a hold starts at seconds', async ({ page }) => {
    await open(page);
    await page.getByRole('button', { name: 'Add exercise to Full Body A' }).click();
    const d = page.getByRole('dialog', { name: 'Add to Full Body A' });
    await d.getByLabel('Search exercises').fill('side');
    await d.getByRole('button', { name: /^Side Bridge/ }).click();
    await expect(d.getByLabel('Seconds low')).toHaveValue('30');
    await expect(d.getByLabel('Seconds high')).toHaveValue('60');
  });
});

for (const theme of ['light', 'dark'] as const) {
  test(`no axe violations, ${theme}`, async ({ page }) => {
    await open(page, { sessionOpen: true });
    await setTheme(page, theme);
    await page.reload();
    await expect(panel(page, 'Full Body B')).toBeVisible();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    const d = await editRow(page, 'Dumbbell Bicep Curl');
    await expect(d.getByLabel('Sets')).toBeVisible();
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  });
}
