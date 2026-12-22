import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './fixtures';

const pages = [
  { path: '', title: 'qa-workbench: testing tools that show their evidence' },
  { path: 'rageval/', title: 'rageval: test AI answers before you release them' },
  { path: 'privacy/', title: 'Privacy | qa-workbench' },
];
const widths = [320, 375, 768, 1440];

for (const { path, title } of pages) {
  test(
    `/${path} loads cleanly and contacts no other site`,
    { tag: ['@security', '@smoke'] },
    async ({ page, watch }) => {
      const response = await page.goto(path);
      expect(response?.status()).toBe(200);
      await expect(page).toHaveTitle(title);
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
      await watch.expectClean();
    },
  );

  for (const theme of ['light', 'dark'] as const) {
    test(`/${path} is accessible and fits every width in the ${theme} theme`, async ({ page }, testInfo) => {
      await page.emulateMedia({ colorScheme: theme });
      await page.goto(path);
      for (const width of widths) {
        await page.setViewportSize({ width, height: 900 });
        await page.screenshot({ path: testInfo.outputPath(`${theme}-${width}.png`), fullPage: true });
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
        expect(overflow, `overflow at ${width}px`).toBeLessThanOrEqual(0);
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(violations.map((v) => `${width}px ${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
      }
    });
  }
}

test('internal links and assets all exist', async ({ page, request }) => {
  for (const { path } of pages) {
    await page.goto(path);
    const urls = await page.evaluate(() =>
      [...document.querySelectorAll('a[href], link[href], script[src], img[src]')]
        .map((element) => (element as HTMLAnchorElement).href || (element as HTMLScriptElement).src)
        .filter((url) => new URL(url).origin === location.origin),
    );
    const shared = await page.locator('meta[property="og:image"]').getAttribute('content');
    urls.push(new URL(new URL(shared ?? '').pathname, page.url()).href);
    for (const url of new Set(urls)) expect((await request.get(url)).status(), url).toBe(200);
  }
});

test('the sitemap lists every page, and each page has its own sharing image', async ({ page, request }) => {
  const sitemap = await (await request.get('sitemap.xml')).text();
  const listed = [...sitemap.matchAll(/<loc>(.*?)<\/loc>/g)].map((match) => new URL(match[1] ?? '').pathname);
  expect(listed).toEqual(['', 'app/', 'rageval/', 'privacy/'].map((path) => `/qa-workbench/${path}`));
  const images = new Set<string | null>();
  for (const path of listed) {
    await page.goto(path);
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute('href', new RegExp(`${path}$`));
    const image = await page.locator('meta[property="og:image"]').getAttribute('content');
    expect((await request.get(new URL(image ?? '').pathname)).status(), `${image}`).toBe(200);
    images.add(image);
  }
  expect(images.size).toBe(listed.length);
});

test('an unknown address shows the 404 page', async ({ page }) => {
  const response = await page.goto('no/such/page/');
  expect(response?.status()).toBe(404);
  await page.getByRole('link', { name: 'Go to the start page' }).click();
  await expect(page).toHaveTitle(pages[0]?.title ?? '');
});

test('the theme follows the system, then the visitor', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('');
  const root = page.locator('html');
  const toggle = page.getByRole('button', { name: 'Dark theme' });
  await expect(root).toHaveAttribute('data-theme', 'dark');
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await toggle.click();
  await expect(root).toHaveAttribute('data-theme', 'light');
  await page.goto('privacy/');
  await expect(root).toHaveAttribute('data-theme', 'light');
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual(['qa-workbench-theme']);
});

test('the keyboard reaches the skip link first', async ({ page, browserName }) => {
  await page.goto('');
  const skip = page.getByRole('link', { name: 'Skip to content' });
  // In Safari a user setting decides whether Tab reaches links, so there the link is focused directly.
  if (browserName === 'webkit') await skip.focus();
  else await page.keyboard.press('Tab');
  await expect(skip).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('main')).toBeFocused();
});
