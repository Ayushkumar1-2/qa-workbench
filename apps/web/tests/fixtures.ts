import { test as base, expect, type Page } from '@playwright/test';

interface Violation {
  directive: string;
  blocked: string;
}
declare global {
  interface Window {
    cspViolations: Violation[];
  }
}

/** Records everything a page does that a visitor would never see. Create it before opening the page. */
export class Watch {
  readonly errors: string[] = [];
  readonly outside: string[] = [];

  private constructor(readonly page: Page) {}

  static async start(page: Page, baseURL = ''): Promise<Watch> {
    const watch = new Watch(page);
    await page.addInitScript(() => {
      window.cspViolations = [];
      document.addEventListener('securitypolicyviolation', (event) => {
        window.cspViolations.push({ directive: event.effectiveDirective, blocked: event.blockedURI });
      });
    });
    watch.listen(new URL(baseURL).origin);
    return watch;
  }

  private listen(origin: string): void {
    this.page.context().on('request', (request) => {
      const url = new URL(request.url());
      if (/^(?:https?|wss?):$/.test(url.protocol) && url.origin !== origin) this.outside.push(url.href);
    });
    this.page.on('console', (message) => {
      if (message.type() === 'error') this.errors.push(message.text());
    });
    this.page.on('pageerror', (error) => this.errors.push(String(error)));
  }

  violations(): Promise<Violation[]> {
    return this.page.evaluate(() => window.cspViolations);
  }

  async expectClean(): Promise<void> {
    expect(this.errors, 'console errors').toEqual([]);
    expect(this.outside, 'requests to other sites').toEqual([]);
    expect(await this.violations(), 'CSP violations').toEqual([]);
  }
}

export const test = base.extend<{ watch: Watch }>({
  watch: async ({ page, baseURL }, use) => {
    await use(await Watch.start(page, baseURL));
  },
});

/** Opens the browser app and waits until Python has drawn the page. */
export async function openApp(page: Page, path = 'app/'): Promise<void> {
  await page.goto(path);
  await expect(page.locator('#loading')).toHaveCount(0, { timeout: 90_000 });
}

export async function openYourData(page: Page): Promise<void> {
  await page.getByRole('link', { name: 'Your data', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Your data', exact: true })).toBeVisible();
}

export { expect };
