// Checks the Python packages that ship in the browser against known vulnerabilities, with pip-audit.
// Run with: node scripts/audit-runtime.mjs (needs `pip install -r requirements-dev.txt`)
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { selectPackages, verify } from './runtime-lib.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const read = (name) => readFileSync(join(here, name), 'utf8');
const lock = JSON.parse(read('runtime.lock.json'));

const url = `${lock.pyodide.url}pyodide-lock.json`;
const pyodideLock = Buffer.from(await (await fetch(url)).arrayBuffer());
verify(url, pyodideLock, lock.pyodide.lockSha256);
const { trimmed } = selectPackages(JSON.parse(pyodideLock.toString('utf8')), lock.pyodide.packages, lock.pypi);
const packages = Object.values(trimmed.packages).map(({ name, version }) => `${name}==${version}`);
const cache = join(here, '../.cache');
mkdirSync(cache, { recursive: true });
const requirements = join(cache, 'runtime-requirements.txt');
writeFileSync(requirements, [...packages, `streamlit==${lock.stlite.streamlit}`].join('\n'));

const accepted = read('accepted-advisories.txt')
  .split('\n')
  .filter((line) => /^[A-Z]/.test(line))
  .flatMap((id) => ['--ignore-vuln', id.trim()]);
const args = ['-m', 'pip_audit', '--no-deps', '--disable-pip', '-r', requirements, ...accepted];
const { status } = spawnSync(process.env.PYTHON ?? 'python', args, { stdio: 'inherit' });
process.exit(status ?? 1);
