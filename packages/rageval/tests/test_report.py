from __future__ import annotations

import base64
import hashlib
import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path

import pytest

from rageval.answers import Answer, Context
from rageval.checks import CheckResult
from rageval.dataset import Case, Dataset
from rageval.demo import demo_answers, demo_dataset
from rageval.evaluate import CaseResult, Run, evaluate, parse_run
from rageval.report import build_report, to_html, to_json, to_markdown
from rageval.report.markdown import escape

TOKENS = Path(__file__).parents[3] / "design-system" / "css" / "tokens.css"
REPORT_CSS = Path(__file__).parents[1] / "src" / "rageval" / "report" / "report.css"
XSS = [
    "<script>window.pwned=1</script>",
    '<img src=x onerror="window.pwned=1">',
    '"><iframe srcdoc="<script>parent.pwned=1</script>"></iframe>',
    "</style><script>window.pwned=1</script>",
    "</title><svg onload=window.pwned=1>",
    "{{ cycler.__init__.__globals__.os.popen('id').read() }}",
    "{% for x in ().__class__.__base__.__subclasses__() %}{{ x }}{% endfor %}",
    "' onmouseover='window.pwned=1",
    "[click](javascript:window.pwned=1)",
    "![x](https://example.com/leak.png)",
    "| a | b |\n| - | - |",
    "\u202egnp.exe",
]


class Page(HTMLParser):
    """Collects what a browser would act on."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.text = ""
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))

    def handle_endtag(self, tag: str) -> None:
        if tag in ("dt", "dd", "td", "th", "li"):
            self.text += " "

    def handle_data(self, data: str) -> None:
        self.text += data


def hostile_run(name: str = "Run") -> Run:
    results = []
    for number, text in enumerate(XSS):
        case = Case(text, text, "custom", "critical", (text,), (text,), (text,), tags=(text,))
        answer = Answer(text, text, (text,), (Context(text, text),), 1.0)
        results.append(CaseResult(case, answer, (CheckResult(text if number else "pii", False, 0.0, text),)))
    return Run(name, XSS[0], tuple(results), tuple(XSS))


@pytest.fixture(scope="module")
def guarded() -> str:
    before = evaluate(demo_dataset(), demo_answers("toy-baseline"), "toy-baseline")
    after = evaluate(demo_dataset(), demo_answers("toy-guarded"), "toy-guarded")
    return to_html(replace(build_report(after, baseline=before), created=datetime(2026, 1, 2, 3, 4, tzinfo=UTC)))


def test_the_page_shows_the_numbers_and_the_comparison(guarded: str) -> None:
    text = " ".join(Page(guarded).text.split())
    assert "Passed Release gate Every threshold is met." in text
    assert "At least 85% of all cases and 100% of critical cases must pass." in text
    assert "Pass rate 100% 25 of 25 cases +24 points" in text
    assert "Critical pass rate 100% 8 of 8 critical cases +62.5 points" in text
    assert "Failed before, passes now 6" in text
    assert "2 January 2026, 03:04 UTC" in text


def test_every_link_points_to_a_case_on_the_page(guarded: str) -> None:
    tags = Page(guarded).tags
    ids = {attrs["id"] for _, attrs in tags if "id" in attrs}
    links = [attrs["href"] or "" for tag, attrs in tags if tag == "a"]
    assert len(links) == 6
    assert all(link.startswith("#") and link[1:] in ids for link in links)


def test_failures_come_first_and_reasons_are_listed() -> None:
    page = to_html(build_report(evaluate(demo_dataset(), demo_answers("toy-baseline"), "toy-baseline")))
    order = re.findall(r'<details class="case (passed|failed) (\w+)', page)
    assert order == sorted(order, key=lambda item: (item[0] == "passed", ["critical", "major", "minor"].index(item[1])))
    assert "Critical cases: 37.5% (3 of 8), but at least 100% is required." in page


@pytest.mark.security
def test_hostile_text_never_becomes_markup() -> None:
    page = Page(to_html(build_report(hostile_run(XSS[3]), baseline=hostile_run(XSS[0]))))
    names = {tag for tag, _ in page.tags}
    assert not names & {"script", "iframe", "img", "object", "embed", "form", "link", "base"}
    attributes = {name for _, attrs in page.tags for name in attrs}
    assert not {name for name in attributes if name.startswith("on")} | (attributes & {"src", "srcdoc", "style"})
    assert {attrs["href"] for tag, attrs in page.tags if tag == "a"} <= {f"#case-{n}" for n in range(1, 99)}
    for text in XSS:
        assert text in page.text


@pytest.mark.security
def test_the_policy_allows_the_style_sheet_and_nothing_else(guarded: str) -> None:
    policy = next(attrs["content"] or "" for tag, attrs in Page(guarded).tags if attrs.get("http-equiv"))
    style = re.search(r"<style>(.*?)</style>", guarded, re.DOTALL)
    assert style is not None
    digest = base64.b64encode(hashlib.sha256(style[1].encode()).digest()).decode()
    assert policy == f"default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'"
    assert "url(" not in style[1]
    assert "\r" not in guarded


def test_the_colours_match_the_design_system() -> None:
    def colours(css: str) -> dict[str, str]:
        light, dark = re.split(r"\bcolor-scheme: dark;|prefers-color-scheme: dark\)", css, maxsplit=2)[:2]
        pattern = re.compile(r"--([\w-]+): (#[0-9a-f]{6});")
        return {f"{n} light": v for n, v in pattern.findall(light)} | {f"{n} dark": v for n, v in pattern.findall(dark)}

    ours, theirs = colours(REPORT_CSS.read_text("utf-8")), colours(TOKENS.read_text("utf-8"))
    assert len(ours) > 20
    assert {name: theirs.get(name) for name in ours} == ours


def test_the_rule_leaves_out_what_does_not_apply() -> None:
    page = to_html(build_report(evaluate(Dataset("S", (Case("a", "Q"),)), [Answer("a", "Yes.")])))
    assert "At least 85% of all cases must pass." in page
    assert "critical cases must" not in page


def test_a_changed_dataset_is_named_in_every_format() -> None:
    old = evaluate(Dataset("S", (Case("a", "Q"), Case("b", "Q"))), [])
    new = evaluate(Dataset("S", (Case("a", "Q"), Case("c", "Q"))), [])
    report = build_report(new, baseline=old)
    note = "The cases differ: 1 added, 1 removed and 0 edited."
    assert note in to_html(report)
    assert note in to_markdown(report)


def test_a_run_with_unknown_answers_and_silence_says_so() -> None:
    dataset = Dataset("S", (Case("a", "Q"), Case("b", "Q")))
    page = to_html(build_report(evaluate(dataset, [Answer("b", ""), Answer("x", "y", latency_ms=5)])))
    text = " ".join(Page(page).text.split())
    assert "1 answer has an id that the dataset does not have, so it was not checked: x." in text
    assert text.count("No answer.") == 2
    assert "Critical pass rate Not measured" in text


@pytest.mark.security
def test_markdown_shows_hostile_text_as_text() -> None:
    summary = to_markdown(build_report(hostile_run(), baseline=hostile_run()))
    for text in XSS:
        assert escape(text) in summary
    assert not re.search(r"(?<!\\)[<\[`$]", summary)
    assert "javascript\\:" in summary


def test_markdown_lists_failures_and_stops_at_a_limit() -> None:
    cases = tuple(Case(f"case-{n}", "Q", severity="critical") for n in range(60))
    dataset = Dataset("Set", cases)
    good = evaluate(dataset, [Answer(case.id, "Fine.") for case in cases])
    summary = to_markdown(build_report(evaluate(dataset, []), baseline=good))
    assert "❌ Release gate failed" in summary
    assert "**Passed before, fails now (60):**" in summary
    assert "| and 10 more | | |" in summary
    assert "✅" in to_markdown(build_report(good))
    assert escape("x" * 300) == "x" * 200 + "…"


def test_json_has_a_summary_and_can_be_read_back() -> None:
    before = evaluate(demo_dataset(), demo_answers("toy-baseline"), "toy-baseline")
    after = evaluate(demo_dataset(), demo_answers("toy-guarded"), "toy-guarded")
    content = to_json(build_report(after, baseline=before))
    summary = json.loads(content)["summary"]
    assert summary["gate"]["passed"] is True
    assert summary["overall"] == {"passed": 25, "total": 25, "rate": 1.0}
    assert len(summary["comparison"]["fixes"]) == 6
    assert parse_run(content) == after
