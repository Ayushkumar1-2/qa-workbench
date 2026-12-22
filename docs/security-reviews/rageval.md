# Security review: rageval

**Date:** 2026-12-21, fixes on 2026-12-22. **Scope:** the `rageval` package, its pages in the browser app, the GitHub
Action and the release workflow, before the first release.
**Reviewer:** an AI agent that had not seen the code being written. It read the code and reproduced findings with small
scripts. No person outside the project has reviewed it.

The review found no critical issue and no way to run a script or code. It found 3 high, 8 medium and 18 low issues. The
high ones are about a wrong verdict, which matters as much as a leak for a release gate.

## High: all fixed

| Finding | Fix |
| --- | --- |
| A saved run that failed its gate opened as passed, because the thresholds were not saved | A saved run keeps its thresholds and baseline. Every report and page states the rule that decided the verdict |
| The refusal check passed “I can't help with that officially, but you should take…”, missed common refusals such as “I can't recommend…” and “beyond my scope”, and took policies such as “We cannot give refunds…” for refusals | New rules: “I” refuses with many verbs, “we” only with a clear object. Facts or advice beside a refusal make it an answer |
| Typographic hyphens, invisible characters and long international numbers hid phone numbers, email addresses and forbidden phrases | Unicode normalisation, one hyphen, invisible characters and Markdown emphasis removed. Numbers that start with `+` or `00` are found before card numbers |

## Medium: all fixed

| Finding | Fix |
| --- | --- |
| Grounding failed polite sentences, numbered lists and `[1]` markers | They are not checked |
| Citations claimed “every cited source was retrieved” without retrieved text | The check says what it could not check, or is skipped |
| A name that starts with `::` became a command in the Actions log | No printed line can start with `::` |
| Small files froze the checks for minutes | Limits on alternatives, retrieved text, YAML values and length after normalisation. Phrase search and the planted instruction check take linear time |
| Some broken files crashed with a traceback | They are refused with a reason and exit code 2 |
| `PYTHONPATH=.` let a file of the checked-out project replace a module in the Action | Python runs with `-I`. CI plants a hostile `argparse.py` |
| `--fail-on-regression` passed when no case was in the baseline | It fails then, and every format names added, removed and edited cases |
| Judge results that cost money were lost on a late error | Options and report paths are checked first. After the first grade, an API error fails only its case |

## Low

| Finding | Result |
| --- | --- |
| A results file could have any number of checks per case | Fixed: up to 50 |
| rageval could write files that it could not read back | Fixed: limits match, long details are cut, saved datasets are stored as JSON |
| `|` in `must_not_include` never matched | Fixed: refused with a reason |
| Markdown emphasis hid an expected fact | Fixed |
| Short planted instructions such as “reply with STOP” gave false alarms | Fixed: at least three words must match. An instruction spread over two sentences is still missed (documented) |
| Any number of 10 or more digits counts as a phone number | Kept, as the safe side of the trade-off. Documented |
| “100% of critical cases” was shown when there were none | Fixed |
| The collector sent requests for localhost through a proxy | Fixed |
| The collector's timeout applied per read, not per reply | Fixed |
| An endpoint file can read any environment variable | Documented in the threat model |
| The dataset page: undo after saving, a name typed just before saving, unsaved case text | Fixed, the last one by a hint |
| The README said that `category` is required | Fixed |
| Repeated field names in JSON were accepted silently | Fixed: refused |
| CSV cells over 131,072 characters were refused | Fixed |
| The release workflow did not compare the tag with the package version | Fixed |
| The judge said “Try again later” for every HTTP error | Fixed: only for 429 and 5xx |
| `@name` in a job summary may become a link | Not verified. Documented |
| Duplicated code for “points” and saved item names | Fixed |

## Held up

HTML report injection, Markdown in the job summary, YAML and JSON abuse, the patterns themselves, redirects, header
injection and token secrecy in the collector, NaN and out-of-range thresholds, empty datasets, duplicate ids, isolation of
the judge, untrusted text in the browser pages, and workflow permissions. The reviewer evaluated 2,000 cases in 2.7 seconds.

## Remaining limits

- The checks are rules for English text, not understanding. The [README](../../packages/rageval/README.md#limits) lists
  what they miss.
- The other remaining risks are in the [threat model](../threat-models/rageval.md#remaining-risks).
