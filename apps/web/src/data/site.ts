export const REPO = 'https://github.com/Ayushkumar1-2/qa-workbench';
export const AUTHOR = {
  name: 'Ayush Kumar',
  portfolio: 'https://ayushkumar1-2.github.io/',
  linkedin: 'https://www.linkedin.com/in/ayush-kumar-qa',
};

/** Turns a path inside the site into a URL path that includes the Pages base. */
export const href = (path: string): string => import.meta.env.BASE_URL + path;

/** Every page that search engines may list. The sitemap is made from it. */
export const pages = ['', 'app/', 'rageval/', 'privacy/'];

export interface Module {
  name: string;
  area: string;
  summary: string;
  checks: [string, string, string, string];
  /** Its page on this site, once it is released. */
  page?: string;
  /** The released version, or null while the module is still being built. */
  version: string | null;
}

export const modules: Module[] = [
  {
    name: 'rageval',
    area: 'AI answers',
    summary:
      'Grade an AI assistant the way you test software: golden cases, explicit checks, severity and a release gate.',
    checks: ['sources', 'grounding', 'refusals', 'PII leaks'],
    page: 'rageval/',
    version: 'v0.1.0',
  },
  {
    name: 'relcert',
    area: 'Releases',
    summary:
      'Show that every fix was merged before it was deployed, see what the code changes put at risk, and get a test plan.',
    checks: ['merged', 'deployed', 'CI status', 'diff risk'],
    version: null,
  },
  {
    name: 'playwright-e2e',
    area: 'Web apps',
    summary: 'A Playwright framework to copy into your project, proven against a demo shop with bugs planted in it.',
    checks: ['roles', 'checkout', 'XSS', 'keyboard'],
    version: null,
  },
  {
    name: 'api-tests',
    area: 'APIs',
    summary: 'A pytest framework to copy for REST and SOAP services, with contract, concurrency and security tests.',
    checks: ['contracts', 'auth', 'ETags', 'XXE'],
    version: null,
  },
];
