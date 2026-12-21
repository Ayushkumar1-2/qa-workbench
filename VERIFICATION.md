# Verification of the live site

Every deployment is tested against the live address after it is published. This file records each release, and each
deployment that changed what a visitor sees.

## 2026-12-21: first deployment

- **Address:** <https://ayushkumar1-2.github.io/qa-workbench/>
- **Commit:** [`6d57f3f`](https://github.com/Ayushkumar1-2/qa-workbench/commit/6d57f3f)
- **Run:** [50759041144](https://github.com/Ayushkumar1-2/qa-workbench/actions/runs/50759041144)

| Check | Result |
| --- | --- |
| Playwright on the live site | 87 passed: 29 tests in each of Chromium, Firefox and WebKit |
| ZAP baseline on the live site | 57 rules passed, 0 failed, 11 gave warnings |
| Lighthouse on the same build, before publishing | At least 95 in every measured category |

The ZAP job was red because of the 11 warnings. Most concern response headers, which GitHub Pages does not let a site
set. [zap-rules.tsv](.github/zap-rules.tsv) gives the reason for each one, and any new warning still fails the job.
