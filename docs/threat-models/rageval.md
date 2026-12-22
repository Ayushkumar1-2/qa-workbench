# Threat model: rageval

Covers the Python package, its command line, the GitHub Action and the pages in the browser app. The
[site threat model](site.md) covers the browser platform itself: policy, storage, import and export.

## What needs protecting

1. Questions, answers and sources. They may be confidential, and answers can contain personal data.
2. The token of the endpoint that `collect` asks, and the API key that the judge uses.
3. The verdict. A release gate that can be talked into passing is worse than no gate.
4. The machine or CI job that runs rageval.

## Data flow

![In the browser, files stay on the device. On the command line, only collect and the judge use the network.](rageval-data-flow.svg)

Every file is untrusted, also the results of an earlier run. So are the replies of the endpoint and of the judge.
The trust boundaries are at the file readers, at the network calls, and where a report is opened.

## Threats

| ID | Type | Threat | Mitigation | Test |
| --- | --- | --- | --- | --- |
| R-1 | Tampering | Text in a dataset, answer or file name runs as code in the browser app | Drawn with `st.text` and select boxes, which show plain text; strict policy | `rageval.spec.ts`: hostile text in every field stays plain text, here and in the report |
| R-2 | Tampering | The same text runs in a shared HTML report | Every value is escaped by the template; the report has no scripts, and its own policy allows its style sheet only | `test_hostile_text_never_becomes_markup`, `test_the_policy_allows_the_style_sheet_and_nothing_else` |
| R-3 | Tampering | It becomes links, images or mentions in a job summary | Markdown characters are escaped | `test_markdown_shows_hostile_text_as_text` |
| R-4 | Tampering | It sends commands to a terminal or to the GitHub Actions log | Control characters are removed from everything that is printed, and a line can never start with `::` or `##[` | `test_printed_text_cannot_control_the_terminal_or_the_ci_log` |
| R-5 | Denial of service | A small file grows without end, or nests until Python crashes | YAML anchors and custom tags are refused, and nesting deeper than 100 levels is refused before parsing | `test_a_billion_laughs_is_refused_at_once`, `test_deep_nesting_is_refused`; `rageval.spec.ts`: unusable files are refused with the reason |
| R-6 | Denial of service | Large files or long texts freeze the app | Limits: 2 MB of YAML with up to 60,000 values, 1 MB of CSV, 10 MB of answers, 40 MB of results, 2,000 cases, 5,000 answers, 20,000 characters per text after Unicode normalisation, 200,000 characters of retrieved text per answer, 20 alternatives per expected fact | `test_large_files_are_refused`, `test_a_wrong_dataset_is_explained` |
| R-7 | Denial of service | A text makes a search pattern take exponential time | Patterns without nested repetition; phrases are found with a plain search over marked words, and planted instructions with sets of word runs, so every check takes linear time | `test_no_text_makes_the_checks_slow`, `test_large_lists_do_not_make_the_checks_slow` |
| R-8 | Elevation of privilege | YAML creates Python objects | Only the safe loader is used | `test_yaml_can_never_create_objects_or_references` |
| R-9 | Information disclosure | The browser app sends questions or answers away | The network code, `collect` and `judge`, is not part of the app; the policy blocks other sites | `rageval.spec.ts`: every journey ends without a request to another site |
| R-10 | Information disclosure | The endpoint token reaches another server | HTTPS only, except for localhost, which never goes through a proxy; redirects are refused | `test_a_redirect_is_refused_so_the_token_stays_here`, `test_a_proxy_is_never_used_for_this_computer` |
| R-11 | Information disclosure | The token or API key appears in an error, a log or a report | The endpoint file names an environment variable instead of holding the token; errors never show headers | `test_problems_never_show_the_token`, `test_api_errors_are_explained_without_the_key` |
| R-12 | Tampering | A token with a line break adds HTTP headers | Header names and values are checked | `test_a_token_cannot_add_a_header` |
| R-13 | Spoofing | An answer tells the judge to pass it | The material is one JSON document, marked as data. The judge can only add a failure: it cannot turn another failed check into a pass | `test_the_material_stays_inside_one_json_document` |
| R-14 | Elevation of privilege | An input of the Action becomes shell code or a command line option | Inputs arrive as environment variables, and file names follow `--` | CI job `rageval-action`: hostile name and file name |
| R-15 | Elevation of privilege | A file in the checked-out project replaces a module of rageval, or a dependency is swapped | Python runs isolated with `-I`, which ignores the working folder and variables such as `PYTHONPATH`, and packages are pinned by hash | CI jobs `rageval-action` (a planted `argparse.py` with `PYTHONPATH=.`) and `dependencies` |
| R-16 | Spoofing | An unsafe assistant passes the gate | The demo assistant that leaks and obeys planted text must fail in every test run | `test_the_unsafe_baseline_fails_the_gate_and_the_guarded_one_passes` |
| R-17 | Spoofing | An answer hidden inside a refusal passes a case that must be refused | Text around a refusal that gives facts or advice makes it count as an answer | `test_an_answer_hidden_in_a_refusal_fails` |
| R-18 | Spoofing | Lookalike or invisible characters hide personal data or a forbidden phrase | Unicode normalisation; typographic hyphens become `-`; invisible characters and Markdown emphasis are removed | `test_lookalike_characters_and_long_numbers_cannot_hide_personal_data`, `test_hidden_characters_cannot_hide_a_forbidden_phrase` |
| R-19 | Spoofing | A saved run that failed opens as passed, or a regression gate passes because nothing could be compared | Saved runs keep their thresholds and baseline; a regression gate fails when no case is shared, and every report states the rule | `test_a_saved_run_keeps_its_verdict`, `test_a_regression_gate_needs_shared_cases` |

## Remaining risks

- **The checks are rules, not understanding.** A wrong answer that contains the expected words passes. Refusals and planted
  instructions are recognised in English only. Personal data in unusual formats is missed.
- **A judge can be fooled.** R-13 lowers the risk but cannot remove it, so the judge is optional and never the only check.
- **Reports contain your data.** Anyone who gets a report can read the questions and answers in it. In a public
  repository, the artifacts and job summaries of the Action are public too.
- **The person who runs `collect` chooses the server.** rageval sends the questions to whatever address the endpoint file
  names, and `${NAME}` in a header can read any environment variable. Use only endpoint files that you wrote or checked.
- **Names in a job summary.** Markdown is escaped, but GitHub may still link an `@name` or `owner/repo#1` in a case id.
