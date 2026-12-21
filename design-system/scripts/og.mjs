// Draws the 1280x640 sharing images with a real browser, so they use the site's own fonts and tokens.
// Run with: npm run og -w design-system -- <output folder>
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { chromium } from '@playwright/test';

const here = dirname(fileURLToPath(import.meta.url));
const out = resolve(process.argv[2] ?? '.');
const images = JSON.parse(readFileSync(join(here, 'og.json'), 'utf8'));
const escape = (text) => text.replace(/[&<>"]/g, (char) => `&#${char.charCodeAt(0)};`);

const page = ({ title, rows }) => `<!doctype html><html data-theme="light"><meta charset="utf-8">
<link rel="stylesheet" href="${pathToFileURL(join(here, '../css/tokens.css')).href}">
<style>
  * { box-sizing: border-box; margin: 0; }
  body { width: 1280px; height: 640px; display: grid; grid-template-columns: 1fr 560px; gap: 56px; align-items: center;
    padding: 64px; background: var(--field); color: var(--on-field); font-family: var(--sans); }
  p { font: 700 28px var(--mono); margin-bottom: 28px; }
  h1 { font-size: 76px; font-weight: 800; line-height: 1; letter-spacing: -.045em; }
  .panel { display: grid; gap: 12px; padding: 28px; border-radius: 18px; background: var(--panel); }
  .row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
  span { display: flex; align-items: flex-end; height: 92px; padding: 12px; border-radius: 8px; background: var(--pass);
    color: var(--on-pass); font: 650 18px/1.15 var(--mono); letter-spacing: -.04em; }
</style>
<div><p>qa-workbench</p><h1>${escape(title)}</h1></div>
<div class="panel">${rows.map((row) => `<div class="row">${row.map((text) => `<span>${escape(text)}</span>`).join('')}</div>`).join('')}</div>`;

mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
const tab = await browser.newPage({ viewport: { width: 1280, height: 640 } });
const source = join(here, '.og.html');
for (const [name, image] of Object.entries(images)) {
  writeFileSync(source, page(image));
  await tab.goto(pathToFileURL(source).href);
  await tab.waitForLoadState('networkidle');
  await tab.screenshot({ path: join(out, `${name}.png`) });
}
rmSync(source);
await browser.close();
console.log(`Drew ${Object.keys(images).length} sharing image(s) in ${out}`);
