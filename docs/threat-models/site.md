# Threat model: site and browser app

Covers the static site, the Python runtime in the browser, saved data, and the pipeline that builds and publishes them.
Each tool has its own threat model.

## What needs protecting

1. Files that people open and work that they save. They may be confidential.
2. The integrity of the site. A changed page could read those files.
3. Data of the other sites on the same origin. GitHub Pages serves every site of this account from one origin.

## Data flow

![Files stay between the page, the Python worker and IndexedDB. Only site files come from GitHub Pages.](site-data-flow.svg)

Trust boundaries: between the browser and GitHub Pages, between the page and any file a user opens, between this site and
the others on the origin, and between the build and the package registries.

## Policy exceptions

Static pages have no exceptions. The page that runs Python needs these:

| Exception | Why it is needed | Why it is acceptable |
| --- | --- | --- |
| `'wasm-unsafe-eval'` | Python is a WebAssembly module | It allows WebAssembly only, not JavaScript `eval` |
| `worker-src blob:` | A worker started from a `blob:` URL inherits this page's policy. A worker started from a file would not, and Python could then contact any site | Only scripts from this site can create the URL |
| Three style hashes | Fixed styles from stlite: an empty element, its notifications, and one touch rule for forms | A hash allows one exact text and nothing else |

## Threats

| ID | Type | Threat | Mitigation | Test |
| --- | --- | --- | --- | --- |
| S-1 | Tampering | Hostile text in an imported file runs as code or HTML | Drawn with `st.text`, which never creates links, images or HTML; strict policy | `data.spec.ts`: hostile names are shown as plain text |
| S-2 | Tampering | An injected inline script runs | `script-src 'self'` and Trusted Types on static pages | `csp.spec.ts`: has the strict policy, and it blocks inline scripts |
| S-3 | Information disclosure | Python or a dependency sends data to another site | `connect-src 'self'`, inherited by the worker. The test checks that the policy refuses each attempt and that no request is sent | `csp.spec.ts`: Python cannot reach another site |
| S-4 | Information disclosure | A page loads something from a third party | Everything is self-hosted | `site.spec.ts`: loads cleanly and contacts no other site |
| S-5 | Denial of service | A huge or deeply nested import freezes the app | Limits on size, item count, field length and nesting depth | `test_items.py`: `test_wrong_files_are_refused_with_a_reason`; `data.spec.ts`: a wrong file is refused with a reason, and nothing changes |
| S-6 | Tampering | A wrong import damages saved work | The whole file is checked before anything is saved. All items are saved together or not at all, and changed versions are replaced only after a question. A damaged item is left out instead of blocking the page | `data.spec.ts`: a wrong file is refused with a reason, and nothing changes; an import never replaces saved work without asking; a damaged saved item does not block the page |
| S-7 | Information disclosure | "Delete all my data" leaves something behind, or deletes another site's data | The app stops first, so it cannot save anything again. One list of our names decides what is removed, checked against the real storage | `data.spec.ts`: removes all of our storage and nothing else |
| S-8 | Tampering | A runtime download is replaced | Every file is pinned and checked against its SHA-256; the build stops on a mismatch | `runtime-lib.test.mjs`, and every CI build |
| S-9 | Tampering | A stlite update changes the code that we patch | A patch must match exactly once | `runtime-lib.test.mjs`: patchOnce replaces exactly one match |
| S-10 | Elevation of privilege | An exception stays in the policy after it stops being needed | Each exception is removed in a test, and the browser must then refuse something | `csp.spec.ts`: the exception is needed |
| S-11 | Elevation of privilege | A pull request or a compromised action abuses the pipeline | Actions pinned to commits, read-only permissions, no `pull_request_target`, a protected `main` | CI: CodeQL for Actions, Semgrep, Scorecard |
| S-12 | Information disclosure | A secret or internal data is committed | Scans of the tree and full history, before a push and in CI | `test_confidentiality_scan.py`, gitleaks |

## Remaining risks

- **Shared origin.** The browser does not separate this site from the portfolio on the same origin. A script on that site
  could read data saved here. Both sites have the same owner and load no third-party scripts.
- **No response headers.** GitHub Pages cannot set them, so the policy is in a `<meta>` tag. That tag cannot set
  `frame-ancestors`, so another site can show these pages in a frame. No action on these pages works across that frame
  without the user clicking inside it, a single deleted item can be restored, and deleting everything needs a second confirmation.
- **One known advisory in the Python runtime.** PyArrow is compiled into Pyodide, which has no fixed version yet. The app
  opens no Arrow files, so the affected code is not reached.
  [accepted-advisories.txt](../../scripts/accepted-advisories.txt) explains it, and CI fails on any other advisory.
  Pillow, which had many, is replaced by an empty package because nothing here opens images.
- **Trust in GitHub.** GitHub hosts the site and runs the build.
