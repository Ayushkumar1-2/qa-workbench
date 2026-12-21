# qa-workbench

Open-source testing tools for AI answers, releases, web apps and APIs. Free, with no account, and your data stays on
your device.

[![ci](https://github.com/Ayushkumar1-2/qa-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Ayushkumar1-2/qa-workbench/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/Ayushkumar1-2/qa-workbench/badge)](https://scorecard.dev/viewer/?uri=github.com/Ayushkumar1-2/qa-workbench)

**Live site:** <https://ayushkumar1-2.github.io/qa-workbench/>

| Module | What it is for | Status |
| --- | --- | --- |
| `rageval` | Grade an AI assistant with golden cases, explicit checks and a release gate | In development |
| `relcert` | Show that fixes were merged before they were deployed, and what the changes put at risk | In development |
| `playwright-e2e` | A Playwright framework to copy, proven against a demo shop with planted bugs | In development |
| `api-tests` | A pytest framework to copy for REST and SOAP services | In development |

What works today is the foundation they share: the site, the design system, and a Python runtime that runs in the
browser under a strict Content Security Policy.

## Privacy

There is no server, so files you open are never uploaded. [PRIVACY.md](PRIVACY.md) lists what is saved in your browser
and how to delete it.

## How Python runs in the browser

The browser app uses [stlite](https://github.com/whitphx/stlite) and [Pyodide](https://pyodide.org).

- Every runtime file is pinned in [`scripts/runtime.lock.json`](scripts/runtime.lock.json), checked against its SHA-256
  and hosted on this site. Nothing loads from a CDN.
- Python runs in a worker that inherits the page's Content Security Policy, so Python code cannot contact another site
  either. Tests confirm this in Chromium, Firefox and WebKit.
- Each exception in that policy has a test that removes it and expects the browser to refuse something.

The [threat model](docs/threat-models/site.md) explains the design and lists the test for each threat.

## Run it locally

You need Node.js 22 or later and Python 3.12 or later.

```bash
npm ci
npm run runtime   # downloads and verifies the Python runtime, about 35 MB
npm run build
npm run serve     # http://127.0.0.1:4321/qa-workbench/
```

[CONTRIBUTING.md](CONTRIBUTING.md) covers the tests and checks.

## License

[MIT](LICENSE). The bundled fonts, Inter and JetBrains Mono, use the
[SIL Open Font License](design-system/fonts).
