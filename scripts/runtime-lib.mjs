// Pure helpers for fetch-runtime.mjs, kept separate so they can be unit-tested.
import { createHash } from 'node:crypto';
import { crc32 } from 'node:zlib';

/** Returns the data of a pinned file, and fails unless it has the expected SHA-256. */
export function verify(url, data, expected) {
  const actual = createHash('sha256').update(data).digest('hex');
  if (actual !== expected) throw new Error(`${url}: SHA-256 is ${actual}, expected ${expected}`);
  return data;
}

/** Replaces `find` with `replace`, and fails unless it occurs exactly once. */
export function patchOnce(text, find, replace) {
  const count = text.split(find).length - 1;
  if (count !== 1) throw new Error(`Expected the patch target exactly once, found it ${count} times`);
  return text.replace(find, () => replace);
}

const WORKER_START = 'new URL(`data:text/javascript;base64,';

/** Returns the source of the worker that stlite embeds as a data: URL. */
export function extractWorker(bundle) {
  const starts = bundle.split(WORKER_START).length - 1;
  if (starts !== 1) throw new Error(`Expected one embedded worker, found ${starts}`);
  const from = bundle.indexOf(WORKER_START) + WORKER_START.length;
  const source = Buffer.from(bundle.slice(from, bundle.indexOf('`', from)), 'base64').toString('utf8');
  if (!source.includes('self.onmessage')) throw new Error('The embedded worker does not look like the stlite worker');
  return source;
}

/**
 * Keeps only the wanted packages and their dependencies in the Pyodide lock file,
 * and adds pure-Python wheels that Pyodide does not ship, or ships in a version with known vulnerabilities.
 */
export function selectPackages(pyodideLock, wanted, pypi) {
  const extra = Object.fromEntries(
    pypi.map(({ name, version, url, sha256, imports, depends = [] }) => [
      name,
      {
        name,
        version,
        file_name: url.split('/').at(-1),
        install_dir: 'site',
        sha256,
        package_type: 'package',
        imports,
        depends,
        unvendored_tests: false,
      },
    ]),
  );
  const all = { ...pyodideLock.packages, ...extra };
  const keep = new Set();
  const visit = (name) => {
    const key = name.toLowerCase().replaceAll('_', '-');
    if (keep.has(key)) return;
    if (!Object.hasOwn(all, key)) throw new Error(`Package not in the Pyodide lock file: ${name}`);
    keep.add(key);
    all[key].depends.forEach(visit);
  };
  [...wanted, ...Object.keys(extra)].forEach(visit);

  const packages = Object.fromEntries([...keep].sort().map((key) => [key, all[key]]));
  const urls = new Map(pypi.map(({ name, url }) => [name, url]));
  const files = Object.entries(packages).map(([key, p]) => ({
    name: p.file_name,
    sha256: p.sha256,
    url: urls.get(key),
  }));
  return { trimmed: { ...pyodideLock, packages }, files };
}

/** Writes an uncompressed zip. The date is fixed, so the same input always gives the same bytes. */
function zip(entries) {
  const DATE = 0x21; // 1 January 1980, the zip format's first day
  const files = [];
  const directory = [];
  let offset = 0;
  for (const [name, text] of entries) {
    const path = Buffer.from(name);
    const data = Buffer.from(text);
    const common = Buffer.alloc(26);
    common.writeUInt16LE(20, 0); // version needed
    common.writeUInt16LE(DATE, 8);
    common.writeUInt32LE(crc32(data), 10);
    common.writeUInt32LE(data.length, 14);
    common.writeUInt32LE(data.length, 18);
    common.writeUInt16LE(path.length, 22);
    files.push(Buffer.from('PK\x03\x04'), common, path, data);
    const extra = Buffer.alloc(14);
    extra.writeUInt32LE(offset, 10);
    directory.push(Buffer.from('PK\x01\x02\x14\x00', 'latin1'), common, extra, path);
    offset += 4 + common.length + path.length + data.length;
  }
  const index = Buffer.concat(directory);
  const end = Buffer.alloc(18);
  end.writeUInt16LE(entries.length, 4);
  end.writeUInt16LE(entries.length, 6);
  end.writeUInt32LE(index.length, 8);
  end.writeUInt32LE(offset, 12);
  return Buffer.concat([...files, index, Buffer.from('PK\x05\x06'), end]);
}

/** Builds a wheel that satisfies a dependency without shipping its code. Importing it explains why. */
export function stubWheel({ name, version, module }) {
  const info = `${name}-${version}.dist-info`;
  const data = zip([
    [`${module}/__init__.py`, `raise ImportError("${name} is not included in the browser app")\n`],
    [`${info}/METADATA`, `Metadata-Version: 2.1\nName: ${name}\nVersion: ${version}\n`],
    [`${info}/WHEEL`, 'Wheel-Version: 1.0\nGenerator: qa-workbench\nRoot-Is-Purelib: true\nTag: py3-none-any\n'],
    [`${info}/RECORD`, `${module}/__init__.py,,\n${info}/METADATA,,\n${info}/WHEEL,,\n${info}/RECORD,,\n`],
  ]);
  const sha256 = createHash('sha256').update(data).digest('hex');
  return { data, entry: { name, version, url: `${name}-${version}-py3-none-any.whl`, sha256, imports: [module] } };
}
