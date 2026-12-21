import assert from 'node:assert/strict';
import { test } from 'node:test';
import { extractWorker, patchOnce, selectPackages, stubWheel, verify } from './runtime-lib.mjs';

test('verify returns the data, or refuses it', () => {
  const empty = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855';
  assert.equal(verify('x', '', empty), '');
  assert.throws(() => verify('x', 'changed', empty), /x: SHA-256 is .*, expected e3b0/);
});

test('patchOnce replaces exactly one match and keeps $ signs', () => {
  assert.equal(patchOnce('a b c', 'b', '$&x'), 'a $&x c');
  assert.throws(() => patchOnce('a', 'b', 'x'), /found it 0 times/);
  assert.throws(() => patchOnce('b b', 'b', 'x'), /found it 2 times/);
});

const embed = (source) => `new URL(\`data:text/javascript;base64,${Buffer.from(source).toString('base64')}\`,x)`;

test('extractWorker decodes the one embedded worker', () => {
  assert.equal(extractWorker(`before ${embed('self.onmessage = 1;')} after`), 'self.onmessage = 1;');
  assert.throws(() => extractWorker('nothing here'), /found 0/);
  assert.throws(() => extractWorker(embed('self.onmessage') + embed('self.onmessage')), /found 2/);
  assert.throws(() => extractWorker(embed('something else')), /does not look like/);
});

const entry = (name, depends = []) => ({ name, depends, file_name: `${name}.whl`, sha256: name });
const pyodide = {
  info: { python: '3.14.0' },
  packages: { app: entry('app', ['Dep_One']), 'dep-one': entry('dep-one'), unused: entry('unused') },
};
const pypi = [{ name: 'extra', version: '1.0', url: 'https://example.com/extra-1.0.whl', sha256: 'abc', imports: [] }];

test('selectPackages keeps the wanted packages, their dependencies and the PyPI wheels', () => {
  const { trimmed, files } = selectPackages(pyodide, ['app'], pypi);
  assert.deepEqual(Object.keys(trimmed.packages), ['app', 'dep-one', 'extra']);
  assert.equal(trimmed.info.python, '3.14.0');
  assert.deepEqual(files.at(-1), { name: 'extra-1.0.whl', sha256: 'abc', url: 'https://example.com/extra-1.0.whl' });
});

test('selectPackages refuses unknown packages, including inherited object keys', () => {
  assert.throws(() => selectPackages(pyodide, ['missing'], []), /not in the Pyodide lock file/);
  assert.throws(() => selectPackages(pyodide, ['constructor'], []), /not in the Pyodide lock file/);
});

test('stubWheel builds the same small zip every time', () => {
  const stub = { name: 'demo', version: '1.0', module: 'demo' };
  const { data, entry: wheel } = stubWheel(stub);
  assert.equal(data.subarray(0, 4).toString('latin1'), 'PK\x03\x04');
  assert.ok(data.length < 1500);
  assert.equal(wheel.url, 'demo-1.0-py3-none-any.whl');
  assert.equal(stubWheel(stub).entry.sha256, wheel.sha256);
});
