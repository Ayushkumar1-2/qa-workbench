import storeUrl from './store.worker.ts?worker&url';
import { isOurs } from './storage';

interface Kernel extends EventTarget {
  loaded: Promise<void>;
}
interface Stlite {
  mount(options: Record<string, unknown>, container: HTMLElement): { _kernel: Kernel; unmount(): void };
}

const TITLE = '[data-testid="stMain"] h1';
const SLOW_AFTER_MS = 45_000;
const FONT = 'Inter, sans-serif';

const find = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;
const loading = find('loading');
const root = find('python');
const step = find('loading-step');
const base = new URL('.', location.href);
const runtime = new URL('runtime/', base).href;

const pages = import.meta.glob<string>(['../../app/**/*.py', '!**/tests/**'], {
  query: '?raw',
  import: 'default',
  eager: true,
});
// The command line parts stay out. They are the only ones that use the network or an API key.
const rageval = import.meta.glob<string>(
  ['../../../../packages/rageval/src/**/*.{py,yaml,html,css}', '!**/{cli,collect,judge}.py'],
  { query: '?raw', import: 'default', eager: true },
);
const files = Object.fromEntries(
  Object.entries({ ...pages, ...rageval }).map(([path, source]) => [
    path.replace(/^.*?\/(?:app|packages\/\w+\/src)\//, ''),
    source,
  ]),
);

const isDark = () => document.documentElement.dataset['theme'] === 'dark';
const colours = (dark: boolean) =>
  dark
    ? {
        primaryColor: '#37c983',
        backgroundColor: '#0b1b2b',
        secondaryBackgroundColor: '#14304a',
        textColor: '#e9f0f5',
        borderColor: '#45617c',
        linkColor: '#37c983',
        greenTextColor: '#7fe3b3',
        redTextColor: '#ffb3ab',
        blueTextColor: '#a9d1ff',
        yellowTextColor: '#f5c36b',
      }
    : {
        primaryColor: '#0a7547',
        backgroundColor: '#fbfbf8',
        secondaryBackgroundColor: '#f5f8f5',
        textColor: '#0b1b2b',
        borderColor: '#8796a5',
        linkColor: '#0a7547',
        greenTextColor: '#0a5a37',
        redTextColor: '#8f1d16',
        blueTextColor: '#0b4a80',
        yellowTextColor: '#6b4100',
      };
const theme = () => ({
  headingFontSizes: ['2.25rem', '1.5rem', '1.25rem'],
  codeFont: '"JetBrains Mono", monospace',
  headingFontWeights: [800, 700, 700],
  baseRadius: '6px',
  showWidgetBorder: true,
  ...colours(isDark()),
});

/**
 * Starts stlite's worker from a small blob: script. A worker created this way inherits this page's
 * Content Security Policy, so Python cannot reach any host that the page itself cannot reach.
 */
async function startWorker(): Promise<Worker> {
  const urls = [new URL(storeUrl, location.href).href, `${runtime}stlite/worker.js`];
  // Firefox does not always report a worker file that fails to load, so the page checks first.
  for (const response of await Promise.all(urls.map((url) => fetch(url)))) {
    if (!response.ok) throw new Error(`${response.url}: HTTP ${response.status}`);
    await response.arrayBuffer();
  }
  const script = urls.map((url) => `import ${JSON.stringify(url)};`).join('\n');
  const url = URL.createObjectURL(new Blob([script], { type: 'text/javascript' }));
  const worker = new Worker(url, { type: 'module' });
  worker.addEventListener('error', fail);
  // Stopping Python before the page goes away keeps Firefox from reporting the interrupted work as an error.
  addEventListener('pagehide', (event) => {
    if (!event.persisted) worker.terminate();
  });
  return worker;
}

function fail(reason: unknown): void {
  console.error(reason);
  if (!loading.isConnected) return; // the app is already running and shows its own errors
  loading.dataset['state'] = 'error';
  find('loading-error').hidden = false;
  step.textContent = 'Python did not start.';
}

/** Streamlit accepts a new theme as a message, which here can only come from this same page. */
function sendTheme(): void {
  const themeInfo = { ...theme(), base: isDark() ? 1 : 0, bodyFont: FONT, headingFont: FONT };
  postMessage({ stCommVersion: 1, type: 'SET_CUSTOM_THEME_CONFIG', themeInfo }, location.origin);
}

/** Hides the loading screen once the first Python page is on screen. */
function revealWhenReady(): void {
  const observer = new MutationObserver(() => {
    if (!root.querySelector(TITLE)) return;
    observer.disconnect();
    loading.remove();
    root.removeAttribute('aria-busy');
    root.classList.add('ready');
  });
  observer.observe(root, { childList: true, subtree: true });
}

/**
 * Finishes "Delete all my data". Streamlit keeps saving layout settings while it runs, so the app
 * stops first. Otherwise something would be left behind.
 */
function finishDeletion(app: { unmount(): void }): void {
  app.unmount();
  for (const storage of [localStorage, sessionStorage]) {
    Object.keys(storage)
      .filter(isOurs)
      .forEach((key) => storage.removeItem(key));
  }
  dispatchEvent(new Event('qa-workbench-data-deleted'));
  root.hidden = true;
  const done = find('deleted');
  done.hidden = false;
  done.querySelector('h1')?.focus();
}

async function start(): Promise<void> {
  // Streamlit would prefer the colours it cached on the last visit over the current choice.
  localStorage.removeItem(`stActiveTheme-${location.pathname}-v2`);
  new MutationObserver(sendTheme).observe(document.documentElement, { attributeFilter: ['data-theme'] });
  setTimeout(() => {
    const slow = document.getElementById('loading-slow');
    if (slow) slow.hidden = false;
  }, SLOW_AFTER_MS);

  const { mount } = (await import(/* @vite-ignore */ `${runtime}stlite/stlite.js`)) as Stlite;
  const worker = await startWorker();
  revealWhenReady();
  const app = mount(
    {
      entrypoint: 'main.py',
      files,
      requirements: ['pyyaml'],
      pyodideUrl: `${runtime}pyodide/pyodide.mjs`,
      worker,
      disableDocumentStyles: true,
      disableProgressToasts: true,
      disableErrorToasts: true,
      hostConfig: { allowedOrigins: [location.origin], useExternalAuthToken: false },
      streamlitConfig: {
        'browser.gatherUsageStats': false,
        'client.toolbarMode': 'minimal',
        'client.showErrorDetails': 'none',
        'server.maxUploadSize': 10,
        'theme.base': isDark() ? 'dark' : 'light',
        'theme.font': FONT,
        ...Object.fromEntries(Object.entries(theme()).map(([key, value]) => [`theme.${key}`, value])),
      },
    },
    root,
  );
  new BroadcastChannel('qa-workbench').addEventListener('message', (event) => {
    if (event.data === 'data-deleted') finishDeletion(app);
  });
  app._kernel.addEventListener('loadProgress', (event) => {
    step.textContent = String((event as CustomEvent<string>).detail);
  });
  app._kernel.addEventListener('loadError', (event) => fail((event as CustomEvent<unknown>).detail));
}

/** Opens the list of shortcuts with "?", unless the visitor is typing. */
function listenForHelp(): void {
  const help = find<HTMLDialogElement>('shortcuts');
  addEventListener('keydown', (event) => {
    const typing = event.target instanceof Element && event.target.closest('input, textarea, [contenteditable="true"]');
    if (event.key === '?' && !typing && !help.open) help.showModal();
  });
}

/** On a phone the menu covers the page, and Streamlit leaves it open after a choice. */
function closeMenuAfterChoice(): void {
  root.addEventListener('click', (event) => {
    const chosen = event.target instanceof Element && event.target.closest('[data-testid="stSidebarNav"] a');
    if (!chosen || !matchMedia('(max-width: 768px)').matches) return;
    root.querySelector<HTMLElement>('[data-testid="stSidebarCollapseButton"] button')?.click();
  });
}

listenForHelp();
closeMenuAfterChoice();
start().catch(fail);
