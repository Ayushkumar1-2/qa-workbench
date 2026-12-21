# qa-workbench

Open-source testing tools for AI answers, releases, web apps and APIs. Free, with no account, and your data stays on
your device.

[![ci](https://github.com/Ayushkumar1-2/qa-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/Ayushkumar1-2/qa-workbench/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/Ayushkumar1-2/qa-workbench/badge)](https://scorecard.dev/viewer/?uri=github.com/Ayushkumar1-2/qa-workbench)

**Live site:** <https://ayushkumar1-2.github.io/qa-workbench/>

| Module | What it is for | Status |
| --- | --- | --- |
| [`rageval`](packages/rageval) | Grade an AI assistant with golden cases, explicit checks and a release gate | [v0.1.0](https://github.com/Ayushkumar1-2/qa-workbench/releases/tag/v0.1.0) |
| `relcert` | Show that fixes were merged before they were deployed, and what the changes put at risk | In development |
| `playwright-e2e` | A Playwright framework to copy, proven against a demo shop with planted bugs | In development |
| `api-tests` | A pytest framework to copy for REST and SOAP services | In development |

## rageval: is your AI assistant ready to release?

![Opening the example data, reading the failed cases, and comparing with the guarded assistant](docs/images/rageval.gif)

Give your assistant the questions of a golden dataset, and rageval checks the answers for missing facts, wrong refusals,
invented sources, leaked personal data and obeyed instructions. Two toy assistants show why that matters. The unguarded one
passes 76% of all cases and only 37.5% of the critical ones, so the release gate fails. The guarded one passes them all.

Use it [in your browser](https://ayushkumar1-2.github.io/qa-workbench/app/),
[on the command line](packages/rageval#on-the-command-line) or [in GitHub Actions](packages/rageval#in-github-actions).

## Privacy

The browser app has no server, so files you open are never uploaded. [PRIVACY.md](PRIVACY.md) lists what is saved in your browser
and how to delete it.

## How Python runs in the browser

The browser app uses [stlite](https://github.com/whitphx/stlite) and [Pyodide](https://pyodide.org).

- Every runtime file is pinned in [`scripts/runtime.lock.json`](scripts/runtime.lock.json), checked against its SHA-256
  and hosted on this site. Nothing loads from a CDN.
- Python runs in a worker that inherits the page's Content Security Policy, so Python code cannot contact another site
  either. Tests confirm this in Chromium, Firefox and WebKit.
- Each exception in that policy has a test that removes it and expects the browser to refuse something.

The [threat models](docs/threat-models) explain the design and list the test for each threat. An independent review looks at
each module before its release, and [docs/security-reviews](docs/security-reviews) has the findings.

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
