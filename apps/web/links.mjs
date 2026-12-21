// Checks every link on the built site and in the Markdown files. Run with: npm run links
import { spawn, spawnSync } from 'node:child_process';
import { once } from 'node:events';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { check } from 'linkinator';

const PORT = 4323;
const root = join(fileURLToPath(import.meta.url), '../../..');
const options = {
  checkFragments: true,
  directoryListing: true, // GitHub shows a folder as a page
  retry: true,
  retryErrors: true,
  retryErrorsCount: 2,
  timeout: 30_000,
  // Links to our own published pages are skipped, because a change may add the page that it links to.
  linksToSkip: ['^https://(?:ayushkumar1-2\\.github\\.io|github\\.com/Ayushkumar1-2)/qa-workbench', '^mailto:'],
};
const markdown = spawnSync('git', ['ls-files', '*.md'], { cwd: root, encoding: 'utf8' }).stdout.trim().split('\n');

const server = spawn(process.execPath, [join(root, 'scripts/serve.mjs'), String(PORT)], {
  stdio: ['ignore', 'pipe', 'inherit'],
});
try {
  await once(server.stdout, 'data');
  const results = [
    await check({ ...options, path: `http://127.0.0.1:${PORT}/qa-workbench/`, recurse: true }),
    await check({ ...options, path: markdown, serverRoot: root, markdown: true }),
  ];
  const links = results.flatMap((result) => result.links);
  const broken = links.filter((link) => link.state === 'BROKEN');
  for (const link of broken) console.error(`${link.status} ${link.url} in ${link.parent}`);
  console.log(`${links.filter((link) => link.state === 'OK').length} links work, ${broken.length} are broken.`);
  process.exitCode = broken.length ? 1 : 0;
} finally {
  server.kill();
}
