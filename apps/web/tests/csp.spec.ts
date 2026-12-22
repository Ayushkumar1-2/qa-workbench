import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import type { Page } from '@playwright/test';
import { FORM_STYLE_HASH, STLITE_STYLE_HASHES, csp } from '../src/data/csp';
import { expect, openApp, openPage, test } from './fixtures';

const policyOf = (page: Page) => page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');

test.describe('Content Security Policy', { tag: '@security' }, () => {
  for (const path of ['', 'privacy/', 'no-such-page/']) {
    test(`/${path} has the strict policy, and it blocks inline scripts`, async ({ page, watch }) => {
      await page.goto(path);
      expect(await policyOf(page)).toBe(csp.page);
      await page.evaluate(() => {
        const script = document.createElement('script');
        try {
          script.textContent = 'window.pwned = 1';
        } catch {
          // Trusted Types refuse the assignment before the CSP is even asked.
          script.append('window.pwned = 1');
        }
        document.body.append(script);
      });
      await expect.poll(async () => (await watch.violations()).length).toBeGreaterThan(0);
      expect(await page.evaluate(() => 'pwned' in window)).toBe(false);
    });
  }

  test('no policy allows unsafe scripts or styles', () => {
    for (const policy of Object.values(csp)) {
      expect(policy).toContain("default-src 'none'");
      expect(policy).not.toMatch(/'unsafe-inline'|'unsafe-eval'|\bdata:|\*|https?:/);
    }
    expect(csp.page).not.toMatch(/wasm|blob:|sha256/);
  });

  test('the app works with its policy, and Python cannot reach another site', async ({ page, watch, request }) => {
    await openApp(page);
    expect(await policyOf(page)).toBe(csp.python);
    await watch.expectClean();

    const [worker] = page.workers();
    if (!worker) throw new Error('The Python worker is not running');
    await worker.evaluate(() => {
      const seen: string[] = [];
      Object.assign(globalThis, { refused: seen });
      addEventListener('securitypolicyviolation', (event) => {
        seen.push((event as unknown as SecurityPolicyViolationEvent).blockedURI);
      });
    });
    // A real server on another origin that would accept everything, so a refusal can only come from the policy.
    let connections = 0;
    const server = createServer((_request, response) => {
      response.writeHead(200, { 'access-control-allow-origin': '*', 'content-type': 'text/javascript' }).end();
    });
    server.on('connection', () => connections++);
    await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
    const host = `127.0.0.1:${(server.address() as AddressInfo).port}`;

    // One at a time, because Firefox crashes when Playwright runs several at once.
    await worker.evaluate((url) => fetch(url).catch(() => null), `http://${host}/fetch`);
    await worker.evaluate(() => fetch('https://api.github.com/').catch(() => null));
    await worker.evaluate(
      (url) =>
        new Promise((resolve) => {
          const call = new XMLHttpRequest();
          call.onloadend = resolve;
          call.open('GET', url);
          call.send();
        }),
      `http://${host}/xhr`,
    );
    await worker.evaluate((url) => {
      try {
        new WebSocket(url);
      } catch {
        // Some browsers refuse at once, others report it later.
      }
    }, `ws://${host}/socket`);
    await expect
      .poll(() =>
        worker.evaluate(() => (globalThis as unknown as { refused: string[] }).refused.map((url) => new URL(url).host)),
      )
      .toEqual([host, 'api.github.com', host, host]);

    // Started from a blob: URL like the app's own worker. Calling import() through Playwright crashes Firefox.
    const imported = await page.evaluate(
      (address) =>
        new Promise((resolve) => {
          const script = `
            const refused = new Promise((done) => addEventListener('securitypolicyviolation', (e) => done(e.blockedURI)));
            import('${address}').catch(() => refused).then((url) => postMessage(url));`;
          const url = URL.createObjectURL(new Blob([script], { type: 'text/javascript' }));
          new Worker(url, { type: 'module' }).onmessage = (event) => resolve(event.data);
        }),
      `http://${host}/leak.js`,
    );
    expect(imported).toContain(host);
    expect(connections, 'connections that were made').toBe(0);
    await request.get(`http://${host}/`);
    expect(connections, 'the server does accept connections').toBe(1);
    server.close();
  });

  // Each exception is removed in turn. If the browser then refuses nothing, the exception is no longer needed.
  for (const value of ["'wasm-unsafe-eval'", 'blob:', ...STLITE_STYLE_HASHES]) {
    test(`the exception ${value} is needed`, async ({ page }) => {
      await page.route('**/app/', async (route) => {
        const response = await route.fetch();
        const body = await response.text();
        expect(body).toContain(value);
        await route.fulfill({ response, body: body.replace(` ${value}`, '') });
      });
      const refusal = () =>
        page.waitForEvent('console', {
          predicate: (message) => /Content.Security.Policy/i.test(message.text()),
          timeout: 90_000,
        });
      if (value === FORM_STYLE_HASH) {
        await openApp(page);
        await Promise.all([refusal(), openPage(page, 'Build a dataset')]);
      } else {
        await Promise.all([refusal(), page.goto('app/')]);
      }
    });
  }
});
