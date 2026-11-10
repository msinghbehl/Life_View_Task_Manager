// Shared harness for journey scripts: opens Chromium against the verify
// instance, records every step's screenshot, console errors and failed
// requests into one evidence folder, and refuses to run against the live
// app on :8000.
//
//   import { journey } from '../scripts/pw.mjs';
//   await journey('create-habit', async ({ page, step, db, seed }) => { ... });
//
// Every `step()` also probes the page: a visible input, textarea, select or
// button laid out under 24x24 CSS px is recorded as a problem (see probe.mjs).
//
// `@playwright/test` is resolved from web/node_modules, so journeys need
// no install of their own.
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { controlSizeProblems } from './probe.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '../../../..');
const require = createRequire(path.join(repo, 'web/package.json'));
const { chromium, devices } = require('@playwright/test');

const baseURL = process.env.LV_VERIFY_URL;
const dbPath = process.env.LV_VERIFY_DB;

if (!baseURL || !dbPath) {
  throw new Error('LV_VERIFY_URL / LV_VERIFY_DB unset -- run: eval "$(.claude/skills/verify-lifeview/scripts/lv-verify env)"');
}
if (new URL(baseURL).port === '8000' || dbPath.endsWith('/lifeview.db')) {
  throw new Error('refusing to drive the live app (:8000 / lifeview.db)');
}

// SQL against the verify DB, for side-effect proof. SELECT only: a write
// here would prove nothing about the app. (Not `-readonly`: a reader of a
// live WAL database must be able to touch its -shm file.) The timeout rides out
// the server's write that this very read follows.
function db(sql) {
  if (!/^\s*select\b/i.test(sql)) throw new Error(`db() is SELECT-only: ${sql}`);
  const out = execFileSync('sqlite3', ['-json', '-cmd', '.timeout 5000', dbPath, sql], { encoding: 'utf8' });
  return out.trim() ? JSON.parse(out) : [];
}

// Precondition setup through the repo's own terminal tools (scripts/*.py),
// which write through the same `core` functions the bot and API use --
// never through raw SQL. Always against the verify DB.
//   seed('habits.py', 'add', 'Read', '--area', 'Personal', '--per-week', '3')
function seed(script, ...args) {
  return execFileSync(path.join(repo, '.venv/bin/python'), [path.join(repo, 'scripts', script), '--db', dbPath, ...args], {
    encoding: 'utf8',
  });
}

export async function journey(name, fn, { device = 'iPhone 13', colorScheme = 'light' } = {}) {
  const stamp = new Date().toISOString().replace(/[:.]/g, '-');
  const dir = path.join(repo, '.verify-runs/evidence', `${stamp}-${name}`);
  mkdirSync(dir, { recursive: true });

  const browser = await chromium.launch();
  const context = await browser.newContext({ ...devices[device], baseURL, colorScheme });
  const page = await context.newPage();
  const problems = [];
  page.on('console', (m) => m.type() === 'error' && problems.push(`console: ${m.text()}`));
  page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`));
  page.on('response', (r) => r.status() >= 500 && problems.push(`HTTP ${r.status()} ${r.url()}`));
  // net::ERR_ABORTED is the browser cancelling an in-flight fetch on reload,
  // navigation or close -- noted, not failed. Writes are proven by db().
  const notes = [];
  page.on('requestfailed', (r) => {
    const msg = `requestfailed: ${r.method()} ${r.url()} ${r.failure()?.errorText}`;
    (r.failure()?.errorText === 'net::ERR_ABORTED' ? notes : problems).push(msg);
  });

  const log = [];
  let n = 0;
  async function step(label) {
    n += 1;
    const file = `${String(n).padStart(2, '0')}-${label}.png`;
    await page.screenshot({ path: path.join(dir, file), fullPage: true });
    log.push(`${file}  ${page.url()}`);
    for (const p of await controlSizeProblems(page, label)) if (!problems.includes(p)) problems.push(p);
  }

  let result = 'PASS';
  let error = null;
  try {
    await fn({ page, step, db, seed });
    if (problems.length) result = 'FAIL';
  } catch (e) {
    result = 'FAIL';
    error = e;
    await step('failure').catch(() => {});
  } finally {
    await browser.close();
  }

  const report = [
    `journey: ${name}`,
    `result: ${result}`,
    `base: ${baseURL}  device: ${device}  scheme: ${colorScheme}`,
    '',
    'steps:',
    ...log.map((l) => `  ${l}`),
    '',
    'problems (console errors, page errors, 5xx, failed requests):',
    ...(problems.length ? problems.map((p) => `  ${p}`) : ['  none']),
    ...(notes.length ? ['', 'notes (not failures):', ...notes.map((p) => `  ${p}`)] : []),
    ...(error ? ['', `error: ${error.stack ?? error}`] : []),
  ].join('\n');
  writeFileSync(path.join(dir, 'report.txt'), report + '\n');
  process.stdout.write(`${report}\n\nevidence: ${dir}\n`);
  if (result !== 'PASS') process.exitCode = 1;
}
