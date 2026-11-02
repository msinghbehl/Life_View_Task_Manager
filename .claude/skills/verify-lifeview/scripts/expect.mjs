// Playwright's web-first `expect` (auto-retrying locator assertions),
// resolved from web/node_modules like pw.mjs does.
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..');
export const { expect } = createRequire(path.join(repo, 'web/package.json'))('@playwright/test');
