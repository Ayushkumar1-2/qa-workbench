# Security review: site and browser app

**Date:** 2026-12-21. **Scope:** everything in the repository before its first release.
**Reviewer:** an AI agent that had not seen the code being written. It read the code and reproduced findings in Python
and in a browser. No person outside the project has reviewed it.

The review found no critical issue and no way to run a script. It found 2 high, 7 medium and 7 low issues.

## High: both fixed

| Finding | Fix |
| --- | --- |
| One broken Unicode character in an imported item made "Your data" fail for good, including its export and delete buttons | Such text is refused in every field |
| Two imports of 6 MB each produced an export above the 10 MB limit, which could not be imported again | All saved work together must fit in one export file |

## Medium: all fixed

| Finding | Fix |
| --- | --- |
| One damaged saved item blocked every page | It is counted, reported and left out. Items are also checked before saving |
| A deeply nested file crashed Python in the browser | Nesting deeper than 100 levels is refused before parsing. Tested in the browser |
| An import replaced saved work without asking, and could stop halfway | The app asks first, and saves all items or none |
| Imported names could become links or icons | Names are drawn as plain text, not Markdown |
| The test for data leaving the device could pass while requests were sent, and it crashed Firefox | It now checks that the policy refuses each attempt and that a real server receives no connection |
| The confidentiality scan rejected Dependabot and outside contributors | GitHub's own addresses are accepted |
| The scan missed ticket IDs in paths, UTF-16 files, tag messages, branch names, merges and files hidden from diffs | All of these are scanned now |

## Low

| Finding | Result |
| --- | --- |
| Formatting problems outside a module could pass a pull request and then block `main` | Fixed: lint always runs |
| The documentation said that removing a policy exception breaks the app, but the test checks only that the browser refuses something | Fixed: the wording now matches the test |
| A malformed address stopped the local test server | Fixed |
| The vulnerability audit did not verify the package list that it downloads | Fixed |
| Some texts described things that do not exist yet | Fixed |
| Unused code and packages | Removed, except PyYAML, which the next module needs |
| A Python worker that failed to load was reported only after 45 seconds | Fixed: the page checks the worker files first and shows the error |

## Remaining limits

- The confidentiality scan cannot recognise a plain company name, an ordinary company web address, or a lowercase ticket
  ID outside a link.
- The review covered only the parts of the stlite bundle that this project changes or relies on.
- The other remaining risks are in the [threat model](../threat-models/site.md#remaining-risks).
