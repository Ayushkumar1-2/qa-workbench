// Serves the built site the way GitHub Pages does: under /qa-workbench/, compressed, with 404.html.
// The Python runtime comes from apps/web/runtime if that exists, so local builds do not copy 60 MB each time.
// In CI it is already part of the built site.
// Run with: node scripts/serve.mjs [port]
import { createReadStream, existsSync, statSync } from 'node:fs';
import { createServer } from 'node:http';
import { dirname, extname, join, normalize, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createGzip } from 'node:zlib';

const web = join(dirname(fileURLToPath(import.meta.url)), '../apps/web');
const BASE = '/qa-workbench/';
const RUNTIME = 'app/runtime/';
const separateRuntime = existsSync(join(web, 'runtime'));
const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.mjs': 'text/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
  '.wasm': 'application/wasm',
  '.xml': 'application/xml',
  '.txt': 'text/plain',
};
const COMPRESSED = new Set(['.html', '.js', '.mjs', '.css', '.json', '.svg', '.xml', '.txt']);

const isFile = (path) => statSync(path, { throwIfNoEntry: false })?.isFile() ?? false;

/** Finds the file for a URL path, and refuses anything outside the site's folders. */
function locate(urlPath) {
  const path = decodeURIComponent(urlPath.slice(BASE.length));
  const [folder, rest] =
    separateRuntime && path.startsWith(RUNTIME)
      ? [join(web, 'runtime'), path.slice(RUNTIME.length)]
      : [join(web, 'dist'), path];
  const file = normalize(join(folder, rest.endsWith('/') || rest === '' ? `${rest}index.html` : rest));
  return file.startsWith(folder + sep) && isFile(file) ? file : null;
}

const server = createServer((request, response) => {
  let found = null;
  try {
    const { pathname } = new URL(request.url ?? '/', 'http://127.0.0.1');
    found = pathname.startsWith(BASE) ? locate(pathname) : null;
  } catch {
    // A malformed address is simply not found.
  }
  const file = found ?? join(web, 'dist/404.html');
  const extension = extname(file);
  const zip = COMPRESSED.has(extension) && /\bgzip\b/.test(String(request.headers['accept-encoding']));
  response.writeHead(found ? 200 : 404, {
    'content-type': TYPES[extension] ?? 'application/octet-stream',
    'cache-control': 'max-age=600',
    ...(zip && { 'content-encoding': 'gzip' }),
  });
  const stream = createReadStream(file);
  (zip ? stream.pipe(createGzip({ level: 1 })) : stream).pipe(response);
});

const port = Number(process.argv[2] ?? 4321);
server.listen(port, '127.0.0.1', () => console.log(`http://127.0.0.1:${port}${BASE}`));
