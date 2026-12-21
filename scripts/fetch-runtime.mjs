// Builds the self-hosted Python runtime (stlite + Pyodide) for the /app/ page.
// Every download is pinned in runtime.lock.json and checked against its SHA-256.
// Nothing here is committed: CI and local builds recreate it. Run with: npm run runtime
import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { extractWorker, patchOnce, selectPackages, stubWheel, verify } from './runtime-lib.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const lock = JSON.parse(readFileSync(join(root, 'scripts/runtime.lock.json'), 'utf8'));
const cache = join(root, '.cache/runtime');
const out = join(root, 'apps/web/runtime');
const PARALLEL = 6;

/** Returns the verified bytes of a pinned file, from the cache when possible. */
async function download(url, expected) {
  const cached = join(cache, expected);
  if (existsSync(cached)) return verify(cached, readFileSync(cached), expected);
  const response = await fetch(url, { signal: AbortSignal.timeout(90_000) });
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  const data = verify(url, Buffer.from(await response.arrayBuffer()), expected);
  writeFileSync(`${cached}.part`, data);
  renameSync(`${cached}.part`, cached);
  return data;
}

async function downloadAll(files) {
  const queue = [...files];
  const worker = async () => {
    for (let file = queue.shift(); file; file = queue.shift()) {
      writeFileSync(join(out, 'pyodide', file.name), await download(file.url, file.sha256));
    }
  };
  await Promise.all(Array.from({ length: PARALLEL }, worker));
}

mkdirSync(cache, { recursive: true });
rmSync(out, { recursive: true, force: true });
mkdirSync(join(out, 'pyodide'), { recursive: true });

// 1. stlite: unpack without source maps, apply the documented patches, move the embedded worker to its own file.
const unpack = join(cache, 'stlite');
rmSync(unpack, { recursive: true, force: true });
mkdirSync(unpack, { recursive: true });
writeFileSync(join(unpack, 'stlite.tgz'), await download(lock.stlite.url, lock.stlite.sha256));
const tar = spawnSync('tar', ['-xzf', 'stlite.tgz'], { cwd: unpack, stdio: 'inherit' });
if (tar.status !== 0) throw new Error('Could not unpack stlite');
const build = join(unpack, 'package/build');
cpSync(build, join(out, 'stlite'), {
  recursive: true,
  filter: (source) => !/\.(map|d\.ts)$/.test(source),
});
for (const { file, find, replace } of lock.stlite.patches) {
  const path = join(out, 'stlite', file);
  writeFileSync(path, patchOnce(readFileSync(path, 'utf8'), find, replace));
}
const bundle = readFileSync(join(out, 'stlite', lock.stlite.bundle), 'utf8');
writeFileSync(join(out, 'stlite/worker.js'), extractWorker(bundle));

// 2. Pyodide: the core files, then only the packages Streamlit and our tools need.
const stubs = lock.stubs.map(stubWheel);
const base = lock.pyodide.url;
const core = await download(`${base}pyodide-lock.json`, lock.pyodide.lockSha256);
const { trimmed, files } = selectPackages(JSON.parse(core.toString('utf8')), lock.pyodide.packages, [
  ...lock.pypi,
  ...stubs.map((stub) => stub.entry),
]);
writeFileSync(join(out, 'pyodide/pyodide-lock.json'), JSON.stringify(trimmed));
await downloadAll([
  ...lock.pyodide.core.map((file) => ({ ...file, url: base + file.name })),
  ...files
    .filter((file) => !stubs.some((stub) => stub.entry.sha256 === file.sha256))
    .map((file) => ({ ...file, url: file.url ?? base + file.name })),
]);
for (const { data, entry } of stubs) writeFileSync(join(out, 'pyodide', entry.url), data);

console.log(`Runtime ready: stlite ${lock.stlite.version}, Pyodide ${lock.pyodide.version}, ${files.length} packages.`);
