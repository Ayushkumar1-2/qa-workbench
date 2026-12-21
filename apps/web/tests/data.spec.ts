import { readFile } from 'node:fs/promises';
import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { Watch, expect, openApp, openYourData, test } from './fixtures';
import { XSS } from './payloads';

const item = (id: string, name: string, changes = {}) => ({
  id,
  tool: 'rageval',
  name,
  updated: '2026-01-02T03:04:05+00:00',
  data: '{}',
  ...changes,
});
const exportFile = (items: unknown[]) => JSON.stringify({ format: 'qa-workbench-export', version: 1, items });

async function importFile(page: Page, content: string): Promise<void> {
  // Through the button, like a person. Setting the same file name directly does nothing in Firefox the second time.
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: 'upload Upload' }).click();
  await (
    await chooser
  ).setFiles({
    name: 'export.json',
    mimeType: 'application/json',
    buffer: Buffer.from(content),
  });
  await expect(page.getByText('export.json')).toBeVisible();
  await page.getByRole('button', { name: 'Import', exact: true }).click();
}

const storageNames = (page: Page) =>
  page.evaluate(async () => ({
    local: Object.keys(localStorage).sort(),
    session: Object.keys(sessionStorage),
    databases: (await indexedDB.databases()).map((database) => database.name).sort(),
  }));

test(
  'saved work survives a reload and can be exported, deleted and restored',
  { tag: '@smoke' },
  async ({ page, watch }) => {
    await openApp(page);
    await expect(page.getByText('Nothing saved in this browser', { exact: true })).toBeVisible();
    await openYourData(page);
    expect((await storageNames(page)).databases, 'looking around saves nothing').toEqual([]);
    await importFile(page, exportFile([item('one', 'First run'), item('two', 'Second run')]));
    await expect(page.getByText('Saved 2 items.')).toBeVisible();
    await expect(page.getByText('2 items saved in this browser')).toBeVisible();

    await openApp(page);
    await openYourData(page);
    await expect(page.getByText('First run')).toBeVisible();
    await page.getByRole('button', { name: 'Delete', exact: true }).first().click();
    await expect(page.getByText('1 item saved in this browser')).toBeVisible();
    await page.getByRole('button', { name: 'Undo' }).click();
    await expect(page.getByText('2 items saved in this browser')).toBeVisible();

    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export everything' }).click();
    const exported = JSON.parse(await readFile(await (await download).path(), 'utf8'));
    expect(exported.items).toEqual([item('one', 'First run'), item('two', 'Second run')]);
    await watch.expectClean();
  },
);

for (const file of ['stlite.js', 'worker.js']) {
  test(`a failed download of ${file} explains what to do`, async ({ page }) => {
    await page.route(`**/runtime/stlite/${file}`, (route) => route.abort());
    await page.goto('app/');
    await expect(page.getByText('Python did not start.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Reload' })).toBeVisible();
  });
}

// Starting Python takes most of the time, so these tests share one running app and run in order.
test.describe('one running app', () => {
  test.describe.configure({ mode: 'serial' });
  let page: Page;
  let watch: Watch;

  test.beforeAll(async ({ browser, baseURL }) => {
    test.setTimeout(150_000);
    const context = await browser.newContext({ baseURL: baseURL ?? '', colorScheme: 'light' });
    page = await context.newPage();
    watch = await Watch.start(page, baseURL);
    // The portfolio shares this origin. Its theme and any other database must survive the last test.
    await page.goto('privacy/');
    await page.evaluate(async () => {
      localStorage.setItem('theme', 'dark');
      await new Promise<void>((resolve) => {
        const request = indexedDB.open('another-site');
        request.onsuccess = () => {
          request.result.close();
          resolve();
        };
      });
    });
    await openApp(page);
    await openYourData(page);
  });
  test.afterAll(() => page.context().close());

  test('a wrong file is refused with a reason, and nothing changes', { tag: '@security' }, async () => {
    const wrong = [
      { content: '{"format": "something else"}', reason: 'This is not a qa-workbench export.' },
      // This depth crashes Python in the browser, although not on a desktop.
      { content: '['.repeat(20_000) + ']'.repeat(20_000), reason: 'The file is not valid JSON.' },
      { content: exportFile([item('one', 'A \ud800 character')]), reason: 'Item 1 has a broken character in “name”.' },
    ];
    for (const { content, reason } of wrong) {
      await importFile(page, content);
      await expect(page.getByText(reason)).toBeVisible();
      await expect(page.getByText('Nothing saved in this browser', { exact: true })).toBeVisible();
    }
  });

  test('an import never replaces saved work without asking', async () => {
    await importFile(page, exportFile([item('one', 'My version')]));
    await expect(page.getByText('Saved 1 item.')).toBeVisible();

    const theirs = exportFile([item('one', 'Their version'), item('two', 'New from the file')]);
    await importFile(page, theirs);
    await page.getByRole('dialog').getByRole('button', { name: 'Keep my versions' }).click();
    await expect(page.getByText('New from the file')).toBeVisible();
    await expect(page.getByText('My version')).toBeVisible();

    await importFile(page, theirs);
    await page.getByRole('dialog').getByRole('button', { name: 'Replace with the file' }).click();
    await expect(page.getByText('Their version')).toBeVisible();
    await expect(page.getByText('My version')).toHaveCount(0);
  });

  test('a damaged saved item does not block the page', async () => {
    await page.evaluate(
      () =>
        new Promise<void>((resolve) => {
          const request = indexedDB.open('qa-workbench');
          request.onsuccess = () => {
            const transaction = request.result.transaction('items', 'readwrite');
            transaction.objectStore('items').put({ id: 'damaged', name: 5 });
            transaction.oncomplete = () => {
              request.result.close();
              resolve();
            };
          };
        }),
    );
    await page.getByRole('button', { name: 'Delete', exact: true }).first().click();
    await expect(page.getByText('1 item cannot be read')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Export everything' })).toBeEnabled();
    await expect(page.getByRole('button', { name: 'Delete all my data' })).toBeVisible();
  });

  test('hostile names are shown as plain text', { tag: '@security' }, async () => {
    await importFile(page, exportFile(XSS.map((name, index) => item(`x${index}`, name))));
    await expect(page.getByText(`Saved ${XSS.length} items.`)).toBeVisible();
    for (const name of XSS) await expect(page.getByText(name)).toBeVisible();
    expect(await page.evaluate(() => 'pwned' in window)).toBe(false);
    const main = page.locator('[data-testid="stMain"]');
    await expect(main.locator('iframe, .katex')).toHaveCount(0);
    await expect(main.getByTestId('stText').locator('span *')).toHaveCount(0);
    await watch.expectClean();
  });

  for (const theme of ['light', 'dark']) {
    test(`the app is accessible and fits a phone in the ${theme} theme`, async () => {
      if (theme === 'dark') await page.getByRole('button', { name: 'Dark theme' }).click();
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      const background = theme === 'dark' ? 'rgb(11, 27, 43)' : 'rgb(251, 251, 248)';
      await expect(page.locator('[data-testid="stApp"]')).toHaveCSS('background-color', background);
      const { violations } = await new AxeBuilder({ page }).analyze();
      const serious = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
      expect(serious.map((v) => `${v.id}: ${v.nodes.map((node) => node.html.slice(0, 200)).join(' | ')}`)).toEqual([]);

      const size = page.viewportSize();
      await page.screenshot({ path: test.info().outputPath(`${theme}-desktop.png`) });
      await page.setViewportSize({ width: 375, height: 812 });
      await expect(page.getByTestId('stExpandSidebarButton')).toBeVisible();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      expect(overflow).toBeLessThanOrEqual(0);
      await page.screenshot({ path: test.info().outputPath(`${theme}-phone.png`) });
      if (size) await page.setViewportSize(size);
    });
  }

  test('"Delete all my data" removes all of our storage and nothing else', { tag: '@security' }, async () => {
    const before = await storageNames(page);
    expect(before.databases).toContain('qa-workbench');
    expect(before.local).toContain('qa-workbench-theme');
    await page.getByRole('button', { name: 'Delete all my data' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Delete everything' }).click();
    await expect(page.getByRole('heading', { name: 'All your data was deleted' })).toBeFocused();
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => v.id)).toEqual([]);
    const others = { local: ['theme'], session: [], databases: ['another-site'] };
    expect(await storageNames(page)).toEqual(others);
    await page.getByRole('link', { name: 'Go to the start page' }).click();
    await expect(page).toHaveTitle(/testing tools/);
    expect(await storageNames(page)).toEqual(others);
  });
});
