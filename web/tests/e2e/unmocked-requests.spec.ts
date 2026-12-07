import { test, expect } from '@playwright/test';

/**
 * Ticket 160 D3. The e2e preview answers an API request no spec mocked with a 502 that says so,
 * rather than proxying it to the live app on :8000. `page.request` is not routed by `page.route`,
 * so these requests reach the preview exactly as an unmocked one from the page would.
 */
for (const path of ['/health', '/widgets/remaining-gauge', '/views', '/pinning']) {
  test(`an unmocked ${path} fails and names itself`, async ({ request }) => {
    const res = await request.get(path);
    expect(res.status()).toBe(502);
    expect(await res.text()).toContain(`unmocked request to ${path}`);
  });
}

test('a path the app owns is still served, not refused', async ({ request }) => {
  const res = await request.get('/growth');
  expect(res.status()).toBe(200);
  expect(res.headers()['content-type']).toContain('text/html');
});
