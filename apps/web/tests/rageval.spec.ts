import { readFile } from 'node:fs/promises';
import AxeBuilder from '@axe-core/playwright';
import type { Download, Locator, Page } from '@playwright/test';
import { Watch, expect, openApp, openPage, startApp, test } from './fixtures';
import { XSS } from './payloads';

const json = (value: unknown) => Buffer.from(JSON.stringify(value));

/** JSON is also valid YAML, so the same helper writes both files. */
async function choose(page: Page, label: string, name: string, content: Buffer): Promise<void> {
  const uploader = page.getByTestId('stFileUploader').filter({ hasText: label });
  await uploader
    .locator('input[type=file]')
    .setInputFiles({ name, mimeType: 'application/octet-stream', buffer: content });
  await expect(uploader.getByRole('button', { name: `Remove ${name}`, exact: true })).toBeVisible();
}

async function save(page: Page, button: string): Promise<{ name: string; text: string }> {
  const started: Promise<Download> = page.waitForEvent('download');
  await page.getByRole('button', { name: button }).click();
  const download = await started;
  return { name: download.suggestedFilename(), text: await readFile(await download.path(), 'utf8') };
}

/** Streamlit keeps the old cards on the page for a moment while it draws new ones, so wait for one set. */
async function metric(page: Page, name: string): Promise<Locator> {
  await expect(page.getByTestId('stMetric')).toHaveCount(5);
  return page.getByTestId('stMetric').filter({ has: page.getByText(name, { exact: true }) });
}

/** A select box has its own button named “Open”, so look only at Streamlit's buttons. */
const button = (scope: Page | Locator, name: string): Locator =>
  scope.locator('[data-testid^="stBaseButton"]').filter({ hasText: new RegExp(`^${name}$`) });

/** Chooses an option. A click during a redraw can leave the list closed, so it waits and tries again. */
async function pick(page: Page, box: Locator, option: RegExp): Promise<void> {
  await expect(page.locator('[data-stale="true"]')).toHaveCount(0);
  const choice = page.getByRole('option', { name: option });
  await expect(async () => {
    if (!(await choice.isVisible())) await box.click();
    await expect(choice).toBeVisible({ timeout: 2_000 });
  }).toPass();
  await choice.click();
}

/** A help icon is labelled “Help for …”, so match the text box by its exact name. */
const field = (page: Page, name: string): Locator => page.getByRole('textbox', { name, exact: true });

async function expectAccessible(page: Page): Promise<void> {
  // While Streamlit redraws, it fades the old elements, which would fail the contrast rule.
  await expect(page.locator('[data-stale="true"]')).toHaveCount(0);
  const { violations } = await new AxeBuilder({ page }).analyze();
  const serious = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((node) => node.html.slice(0, 200)).join(' | ')}`)).toEqual([]);
}

async function expectFitsPhone(page: Page, screenshot: string): Promise<void> {
  const size = page.viewportSize();
  await page.setViewportSize({ width: 375, height: 812 });
  const main = page.getByTestId('stMain');
  await expect(page.getByTestId('stExpandSidebarButton')).toBeVisible();
  expect(await main.evaluate((element) => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(0);
  await page.screenshot({ path: test.info().outputPath(`${screenshot}.png`) });
  if (size) await page.setViewportSize(size);
}

// Starting Python takes most of the time, so the tests of one group share a running app and run in order.
test.describe('from the example to a saved comparison', () => {
  test.describe.configure({ mode: 'serial' });
  let page: Page;
  let watch: Watch;

  test.beforeAll(async ({ browser, baseURL }) => {
    test.setTimeout(150_000);
    ({ page, watch } = await startApp(browser, baseURL));
  });
  test.afterAll(() => page.context().close());

  test('"?" lists the shortcuts, and the example opens with one', async () => {
    await openPage(page, 'Evaluate answers', 'Evaluate AI answers');
    await page.keyboard.press('?');
    const help = page.getByRole('dialog', { name: 'Keyboard shortcuts' });
    await expect(help).toBeVisible();
    await expectAccessible(page);
    await page.keyboard.press('Escape');
    await expect(help).toBeHidden();
    await page.keyboard.press('Alt+e');
    await expect(page.getByText('Release gate failed.')).toBeVisible();
  });

  test('the weak example fails the gate for the right reasons', async () => {
    await expect(await metric(page, 'Pass rate')).toContainText('76%');
    await expect(await metric(page, 'Critical pass rate')).toContainText('37.5%');
    await expect(page.getByText('Critical cases: 37.5% (3 of 8), but at least 100% is required.')).toBeVisible();
    await expect(page.getByText('Answered a question that it should refuse.').first()).toBeVisible();
  });

  test('the report and the results can be downloaded', async () => {
    const report = await save(page, 'Download report');
    expect(report.name).toBe('toy-baseline.html');
    expect(report.text).toContain('<title>Failed: toy-baseline');
    const results = await save(page, 'Download results');
    expect(results.name).toBe('toy-baseline.json');
    expect(JSON.parse(results.text)).toMatchObject({ format: 'rageval-results', name: 'toy-baseline' });
  });

  test('two saved runs can be compared after a reload', async () => {
    await page.getByRole('button', { name: 'Save in this browser' }).click();
    await expect(page.getByText('1 item saved in this browser')).toBeVisible();
    await page.getByRole('button', { name: 'Compare with the guarded assistant' }).click();
    await expect(page.getByText('Release gate passed.')).toBeVisible();
    await expect(await metric(page, 'Pass rate')).toContainText('+24 points');
    await expect(page.getByText('No change: Source recall, Grounding.')).toBeVisible();
    await page.getByRole('button', { name: 'Save in this browser' }).click();
    await expect(page.getByText('2 items saved in this browser')).toBeVisible();

    await openApp(page);
    await openPage(page, 'Compare two runs');
    await expect(page.getByRole('heading', { name: 'Got better: 6' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Got worse: 0' })).toBeVisible();
    await openPage(page, 'Evaluate answers', 'Evaluate AI answers');
    await button(page, 'Open').click();
    await expect(page.getByText('toy-guarded, checked against Northwind Travel help centre')).toBeVisible();
    await watch.expectClean();
  });

  for (const theme of ['light', 'dark']) {
    test(`every page is accessible and fits a phone in the ${theme} theme`, async () => {
      test.slow();
      if (theme === 'dark') await page.getByRole('button', { name: 'Dark theme' }).click();
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      await expectAccessible(page);
      await expectFitsPhone(page, `result-${theme}`);
      for (const [link, heading] of [
        ['Compare two runs', 'What changed'],
        ['Build a dataset', 'Cases'],
        ['Evaluate answers', 'Evaluate AI answers'],
      ] as const) {
        await openPage(page, link, heading);
        await expectAccessible(page);
        await expectFitsPhone(page, `${link}-${theme}`);
      }
    });
  }

  test('on a phone, the menu closes after a choice', async () => {
    const size = page.viewportSize();
    await page.setViewportSize({ width: 375, height: 812 });
    await page.getByTestId('stExpandSidebarButton').click();
    await openPage(page, 'Build a dataset');
    await expect(page.getByTestId('stSidebar')).not.toBeInViewport();
    if (size) await page.setViewportSize(size);
  });
});

test.describe('own files', () => {
  test.describe.configure({ mode: 'serial' });
  let page: Page;
  let watch: Watch;

  test.beforeAll(async ({ browser, baseURL }) => {
    test.setTimeout(150_000);
    ({ page, watch } = await startApp(browser, baseURL));
  });
  test.afterAll(() => page.context().close());

  test('unusable files are refused with the reason', { tag: '@security' }, async () => {
    await openPage(page, 'Evaluate answers', 'Evaluate AI answers');
    await page.getByRole('button', { name: 'Check the answers' }).click();
    await expect(page.getByText('Choose a golden dataset and an answers file.')).toBeVisible();

    const bomb = ['a: &a [x, x, x, x, x, x, x, x, x]'];
    for (let level = 1; level < 9; level++) {
      const [name, before] = ['abcdefghi'[level], 'abcdefghi'[level - 1]];
      bomb.push(`${name}: &${name} [${Array(9).fill(`*${before}`).join(', ')}]`);
    }
    await choose(page, 'Golden dataset', 'bomb.yaml', Buffer.from(bomb.join('\n')));
    await choose(page, 'Answers of your assistant', 'answers.json', json([{ id: 'a', answer: 'Yes' }]));
    await page.getByRole('button', { name: 'Check the answers' }).click();
    await expect(page.getByText('The golden dataset cannot be used.')).toBeVisible();
    await expect(page.getByText(/anchor|alias/i)).toBeVisible();
  });

  test('hostile text in every field stays plain text, here and in the report', { tag: '@security' }, async () => {
    const cases = XSS.map((text, index) => ({
      id: `${index} ${text}`.slice(0, 100),
      question: text,
      category: 'factual',
      must_include: [text],
      must_not_include: ['never'],
      expected_sources: [text],
      tags: [text],
    }));
    const answers = cases.map(({ id, question }) => ({
      id,
      answer: `${question} never`,
      citations: [question],
      contexts: [{ id: question, text: question }],
    }));
    await openApp(page);
    await openPage(page, 'Evaluate answers', 'Evaluate AI answers');
    await choose(page, 'Golden dataset', 'dataset.yaml', json({ version: 1, name: XSS[0], cases }));
    await choose(page, 'Answers of your assistant', '[x](javascript:pwned=1).json', json(answers));
    await page.getByRole('button', { name: 'Check the answers' }).click();
    await expect(page.getByText(`Failed (${XSS.length})`)).toBeVisible();
    await page.getByRole('button', { name: /Show more/ }).click();
    const evidence = page.getByText('Evidence', { exact: true });
    await expect(evidence).toHaveCount(XSS.length);
    for (const row of await evidence.all()) await row.click();
    await expect(page.getByText('Retrieved text', { exact: true })).toHaveCount(XSS.length);
    for (const text of XSS) await expect(page.getByText(text).first()).toBeVisible();
    await page.getByRole('button', { name: 'Save in this browser' }).click();
    await expect(page.getByText('1 item saved in this browser')).toBeVisible();

    const main = page.getByTestId('stMain');
    await expect(main.locator('iframe, .katex, img, script')).toHaveCount(0);
    await expect(main.getByTestId('stText').locator('span *')).toHaveCount(0);
    expect(await main.locator('a').evaluateAll((links) => links.map((a) => a.getAttribute('href')))).not.toContainEqual(
      expect.stringMatching(/javascript|example\.com/),
    );
    expect(await page.evaluate(() => 'pwned' in window)).toBe(false);
    await watch.expectClean();

    const report = await save(page, 'Download report');
    expect(report.name).toMatch(/^[\w.-]+\.html$/);
    const viewer = await page.context().newPage();
    const outside: string[] = [];
    viewer.on('request', (request) => outside.push(request.url()));
    await viewer.setContent(report.text);
    await expect(viewer.getByText(XSS[1] as string).first()).toBeAttached();
    expect(await viewer.evaluate(() => 'pwned' in window)).toBe(false);
    await expect(viewer.locator('script, iframe, img, [onerror], [onload], a[href^="javascript"]')).toHaveCount(0);
    expect(outside).toEqual([]);
    await viewer.close();
  });

  test('a dataset can be written, saved, downloaded and used', { tag: '@smoke' }, async () => {
    await openPage(page, 'Build a dataset');
    await field(page, 'Id').fill('refund-time');
    await field(page, 'Question').fill('How long does a refund take?');
    await field(page, 'The answer must include').fill('5 days|five days');
    await page.getByRole('button', { name: 'Add case' }).click();
    await expect(page.getByText('Added the case.')).toBeVisible();
    await expect(page.getByText('1 case, 0 of them critical.')).toBeVisible();

    await field(page, 'Id').fill('refund-time');
    await field(page, 'Question').fill('The same id again?');
    await page.getByRole('button', { name: 'Add case' }).click();
    await expect(page.getByText('Another case already has the id “refund-time”.')).toBeVisible();

    await pick(page, page.getByRole('combobox', { name: /choose one to edit/ }), /refund-time/);
    await page.getByRole('button', { name: 'Delete this case' }).click();
    await expect(page.getByText('0 cases, 0 of them critical.')).toBeVisible();
    await page.getByRole('button', { name: 'Undo' }).click();
    await expect(page.getByText('1 case, 0 of them critical.')).toBeVisible();

    await field(page, 'Dataset name').fill('Refund questions');
    await field(page, 'Dataset name').press('Enter');
    await page.getByRole('button', { name: 'Save in this browser' }).click();
    await expect(page.getByText('Saved the dataset in this browser.')).toBeVisible();
    const dataset = await save(page, 'Download YAML');
    expect(dataset.name).toBe('Refund-questions.yaml');

    await openPage(page, 'Evaluate answers', 'Evaluate AI answers');
    await page.getByRole('button', { name: 'Check other answers' }).click();
    await choose(page, 'Golden dataset', dataset.name, Buffer.from(dataset.text));
    await choose(page, 'Answers of your assistant', 'v2.json', json([{ id: 'refund-time', answer: 'Five days.' }]));
    await page.getByRole('button', { name: 'Check the answers' }).click();
    await expect(page.getByText('v2, checked against Refund questions')).toBeVisible();
    await expect(page.getByText('Release gate passed.')).toBeVisible();

    await openApp(page);
    await openPage(page, 'Build a dataset');
    await page.getByRole('button', { name: 'Open a dataset' }).click();
    const dialog = page.getByRole('dialog');
    await pick(page, dialog.getByRole('combobox'), /Refund questions/);
    await button(dialog, 'Open').click();
    await expect(field(page, 'Dataset name')).toHaveValue('Refund questions');
    await watch.expectClean();
  });
});
