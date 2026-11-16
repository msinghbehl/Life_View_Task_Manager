// Dusk shell and the review screens: Shield announced the day after, the hero progress ring,
// the whole-day "Freeze today" pill, Growth's Month by month, and the Appearance toggle on the
// Areas hub (phone) and in the sidebar (Mac).
//
//   LV_DEVICE='Desktop Chrome' node .claude/skills/verify-lifeview/journeys/dusk-shell-growth.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';
const desktop = device === 'Desktop Chrome';
const ago = (n) => new Date(Date.now() - n * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' });
const sfx = String(Date.now() % 100000);
const SHIELD = `Shield eve ${sfx}`;
const TODAY_HABIT = `Hero habit ${sfx}`;

await journey(`dusk-shell-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('habits.py', 'add', SHIELD, '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun', '--from', ago(30));
  seed('habits.py', 'add', TODAY_HABIT, '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun', '--from', ago(30));
  const shieldId = db(`SELECT id FROM habit WHERE name = '${SHIELD}'`)[0].id;
  for (let n = 1; n <= 10; n += 1) seed('habits.py', 'done', String(shieldId), '--on', ago(n));
  const row = (name) => page.locator('.rows > li', { hasText: name });

  await page.goto('/');
  await expect(row(SHIELD)).toBeVisible();
  await expect(row(SHIELD).locator('.streak-ring')).toHaveAttribute('data-new', 'yes');
  await expect(row(SHIELD).locator('.streak-ring')).toHaveAttribute('aria-label', /new Shield earned at 10/);
  await expect(row(SHIELD).getByTestId('shield-badges')).toBeVisible();
  await step('shield-announced-day-after');

  const hero = page.locator('.hero__body');
  await expect(hero.getByRole('img', { name: /\d+ of \d+ done today/ })).toBeVisible();
  const before = await hero.getByRole('img').getAttribute('aria-label');
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && r.url().includes('/completions') && r.ok()),
    row(TODAY_HABIT).getByRole('button', { name: `Mark "${TODAY_HABIT}" done` }).click(),
  ]);
  await expect(async () => {
    expect(await hero.getByRole('img').getAttribute('aria-label')).not.toBe(before);
  }).toPass();
  await step('hero-ring-moved');

  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Growth' }).click();
  await expect(page.getByRole('heading', { name: 'Growth', level: 1 })).toBeVisible();
  const mbm = page.getByRole('heading', { name: 'Month by month' });
  await expect(mbm).toBeVisible();
  const views = page.getByRole('radiogroup', { name: 'Chart view' });
  // At 320x568 Playwright's own scroll parks the radio under the tab bar or the sticky eyebrow and
  // never tries the middle. Centre it, then click at its coordinates: a cover would swallow the
  // click and the aria-checked assertion below would fail. The page is still laying out when this
  // runs (Growth's data lands after the heading), so a click at coordinates read a frame too early
  // misses the radio. Wait until its box has held still for three frames, click, and take the click
  // as made only once aria-checked says so; an unmade click is retried from the centring.
  const pick = async (v) => {
    const radio = views.getByRole('radio', { name: v, exact: true });
    await expect(async () => {
      await radio.evaluate((el) => new Promise((resolve) => {
        el.scrollIntoView({ block: 'center' });
        let last = '';
        let still = 0;
        const frame = () => {
          const r = el.getBoundingClientRect();
          const now = `${r.top},${r.left},${r.width},${scrollY}`;
          still = now === last ? still + 1 : 0;
          last = now;
          if (still >= 3) resolve();
          else requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
      }));
      await radio.click({ force: true });
      await expect(radio).toHaveAttribute('aria-checked', 'true', { timeout: 1000 });
    }).toPass({ timeout: 15_000 });
    return radio;
  };
  for (const v of ['Growth', 'Earned & lost', 'Lost']) {
    await expect(await pick(v)).toHaveAttribute('aria-checked', 'true');
  }
  await pick('Growth');
  const slots = page.getByTestId('month-plot').locator('.mbm-slot');
  await expect(slots.last()).toHaveAttribute('aria-pressed', 'true');
  if ((await slots.count()) > 1) {
    await slots.first().click();
    await expect(slots.first()).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('month-detail')).toContainText('Net');
  }
  await expect(page.getByTestId('month-table')).toContainText('XP by month');
  await step('month-by-month');

  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Areas' }).click();
  await expect(page.getByRole('heading', { name: 'Areas', level: 1 })).toBeVisible();
  await expect(page.locator('.area-item').first()).toContainText(/habit|goal|allowance|Nothing tracked yet/);
  const toggle = page.getByTestId('theme-toggle').locator('visible=true');
  await expect(toggle).toHaveCount(1);
  await expect(toggle).toContainText('Auto');
  await toggle.click();
  await expect(toggle).toContainText('Light');
  await toggle.click();
  await expect(toggle).toContainText('Dark');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await step('appearance-dark');
  await toggle.click();
  await expect(page.locator('html')).not.toHaveAttribute('data-theme', /.+/);
  if (desktop) {
    await expect(page.locator('nav.tabbar .theme-toggle--sidebar')).toBeVisible();
    await expect(page.locator('.areas-appearance')).toBeHidden();
  } else {
    await expect(page.locator('.areas-appearance')).toBeVisible();
  }

  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Today' }).click();
  const pill = page.getByRole('button', { name: 'Freeze today' });
  await expect(pill).toBeVisible();
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && /\/days\/[\d-]+\/freeze$/.test(r.url()) && r.ok()),
    pill.click(),
  ]);
  await expect(page.getByRole('status').filter({ hasText: 'Today is frozen.' })).toBeVisible();
  await expect(pill).toHaveCount(0);
  await step('day-frozen');
  const f = db(`SELECT id, day FROM day_freeze WHERE voided_at IS NULL`);
  if (f.length !== 1) throw new Error(`one live day_freeze expected: ${JSON.stringify(f)}`);
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'DELETE' && /\/days\/[\d-]+\/freeze$/.test(r.url())),
    page.getByRole('button', { name: 'Unfreeze' }).click(),
  ]);
  await expect(page.getByRole('button', { name: 'Freeze today' })).toBeVisible();
  const g = db(`SELECT voided_at FROM day_freeze WHERE id = ${f[0].id}`);
  if (g.length !== 1 || g[0].voided_at === null) throw new Error(`unfreeze should void row ${f[0].id}: ${JSON.stringify(g)}`);
  await step('day-unfrozen');
}, { device, colorScheme: scheme });
