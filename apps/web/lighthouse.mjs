// Runs Lighthouse (mobile) on the built site and fails below the thresholds. Run with: npm run lighthouse
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdirSync, writeFileSync } from 'node:fs';
import { chromium } from '@playwright/test';
import { launch } from 'chrome-launcher';
import lighthouse from 'lighthouse';

const PORT = 4322;
const site = `http://127.0.0.1:${PORT}/qa-workbench/`;
const all = { performance: 0.95, accessibility: 0.95, 'best-practices': 0.95, seo: 0.95 };
const targets = [
  { path: '', thresholds: all },
  { path: 'rageval/', thresholds: all },
  { path: 'privacy/', thresholds: all },
  // The Python app downloads a whole runtime, so its performance score is not meaningful.
  { path: 'app/', thresholds: { accessibility: 0.95, 'best-practices': 0.95 } },
];

const server = spawn(process.execPath, ['../../scripts/serve.mjs', String(PORT)], {
  stdio: ['ignore', 'pipe', 'inherit'],
});
await once(server.stdout, 'data');
const chrome = await launch({ chromePath: chromium.executablePath(), chromeFlags: ['--headless=new', '--no-sandbox'] });
mkdirSync('.lighthouse', { recursive: true });
let failed = false;
try {
  for (const { path, thresholds } of targets) {
    const result = await lighthouse(site + path, {
      port: chrome.port,
      output: 'html',
      logLevel: 'error',
      onlyCategories: Object.keys(thresholds),
    });
    if (!result) throw new Error(`Lighthouse returned nothing for /${path}`);
    writeFileSync(`.lighthouse/${path.replace('/', '') || 'home'}.html`, String(result.report));
    for (const [category, minimum] of Object.entries(thresholds)) {
      const score = result.lhr.categories[category]?.score ?? 0;
      const ok = score >= minimum;
      failed ||= !ok;
      console.log(`${ok ? 'ok  ' : 'FAIL'} /${path} ${category}: ${Math.round(score * 100)}`);
      if (ok) continue;
      for (const ref of result.lhr.categories[category]?.auditRefs ?? []) {
        const audit = result.lhr.audits[ref.id];
        if (audit?.score !== null && (audit?.score ?? 1) < 0.9)
          console.log(`       ${audit?.title}: ${audit?.displayValue ?? ''}`);
      }
    }
  }
} finally {
  chrome.kill();
  server.kill();
}
process.exit(failed ? 1 : 0);
