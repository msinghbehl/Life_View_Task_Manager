// Shared by the train-* journeys: the gym precondition, built through core,
// and the handles every one of them drives.
import { expect } from './expect.mjs';

export const pacific = (daysAgo) =>
  new Date(Date.now() - daysAgo * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' });

// Gym Habit -> exercise library -> the seeded "Full Body" Program (Cards A, B, C).
// Safe to call twice on one instance: a second Program is never created.
export function seedGym(seed, db) {
  if (db('SELECT count(*) AS n FROM program')[0].n > 0) return;
  seed('habits.py', 'add', 'Gym', '--area', 'Fitness', '--weekdays', 'mon,wed,fri');
  seed('exercises.py', 'import', 'data/exercises.json');
  seed('seed_program.py');
}

// A journey that counts sessions or reads "the last session" needs a gym with none.
export function requireNoSessions(db) {
  const n = db('SELECT count(*) AS n FROM session')[0].n;
  if (n > 0) throw new Error(`this journey needs a gym with no sessions, found ${n}: run lv-verify down, then up`);
}

// Finished Sessions dated in the past, so the ring has gone round and today
// previews Card A again. The newest by date is Card A, the one a "Last session"
// link opens; B and C are older and empty. `sets` are [exercise, reps, load, rir?]
// lifted in Card A on `aDaysAgo`.
export function seedFinishedRound(seed, db, { aDaysAgo, sets }) {
  const when = (n) => ['--date', pacific(n)];
  const id = () => db('SELECT max(id) AS id FROM session')[0].id;
  seed('training.py', ...when(aDaysAgo), 'open');
  const a = id();
  for (const [name, reps, load, rir] of sets) {
    seed('training.py', 'log', String(a), name, String(reps), String(load), ...(rir == null ? [] : ['--rir', String(rir)]));
  }
  seed('training.py', ...when(aDaysAgo), 'finish', String(a));
  for (const n of [aDaysAgo + 2, aDaysAgo + 1]) {
    seed('training.py', ...when(n), 'open');
    seed('training.py', ...when(n), 'finish', String(id()));
  }
  return a;
}

export const dialogOf = (page) => page.getByRole('dialog');
export const field = (page, name) => dialogOf(page).getByRole('button', { name, exact: true });
export const blockOf = (page, name) =>
  page.locator('.training-exercise', { has: page.locator('.training-exercise__name', { hasText: name }) });
export const stepOnChip = (block, n) => block.getByRole('button', { name: String(n), exact: true });

export async function type(page, keys) {
  for (const k of keys) await dialogOf(page).getByRole('button', { name: k, exact: true }).click();
}

export const posted = (page, suffix, method) =>
  page.waitForResponse((r) => r.url().includes(suffix) && r.request().method() === method && r.ok());

// Preview -> "Start session" when there is no open Session yet, else the open one.
export async function openSession(page, programId = 1) {
  await page.goto(`/train?program_id=${programId}`);
  const start = page.getByRole('button', { name: 'Start session' });
  const first = page.locator('.training-exercise').first();
  await expect(start.or(first)).toBeVisible();
  if (await start.isVisible()) {
    await Promise.all([posted(page, '/sessions', 'POST'), start.click()]);
  }
  await expect(first).toBeVisible();
}
