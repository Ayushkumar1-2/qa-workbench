"""Draws the results of a run.

Dataset and answer text is untrusted, so it only ever goes to st.text and to select boxes, which show plain text.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

import streamlit as st

from rageval.compare import Delta
from rageval.evaluate import CaseResult
from rageval.inputs import InputError
from rageval.metrics import Rate, format_percent
from rageval.report import Report, to_html, to_json
from rageval.report.build import CHECK_TEXTS, failures_first, label

PAGE_SIZE = 10


def show_problem(title: str, error: InputError) -> None:
    st.error(title)
    st.text("\n".join(error.problems))


def file_name(name: str, ending: str) -> str:
    """Makes a safe file name from the name of a run or dataset."""
    return (re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.")[:60] or "rageval") + ending


def _percent(value: float | None) -> str:
    return "Not measured" if value is None else format_percent(value)


def _points(deltas: Sequence[Delta], name: str) -> float | None:
    change = next((delta.change for delta in deltas if delta.name == name), None)
    return None if change is None else round(change * 100, 1)


def show_summary(report: Report) -> None:
    metrics = report.metrics
    if report.gate.passed:
        st.success("**Release gate passed.** Every threshold is met.")
    else:
        st.error("**Release gate failed.**\n" + "".join(f"\n- {reason}" for reason in report.gate.reasons))
    deltas = report.comparison.deltas if report.comparison else ()
    cards = (
        ("Pass rate", metrics.overall.value),
        ("Critical pass rate", metrics.critical.value),
        ("Refusal accuracy", metrics.refusal_accuracy.value),
        ("Source recall", metrics.source_recall),
        ("Grounding", metrics.grounding),
    )
    with st.container(horizontal=True):
        for name, value in cards:
            points = _points(deltas, name)
            if points == 0:
                same = {"delta_color": "off", "delta_arrow": "off"}
                st.metric(name, _percent(value), "No change", border=True, width=170, **same)
            else:
                change = None if points is None else f"{points:+g} points"
                st.metric(name, _percent(value), change, border=True, width=170)
    if metrics.latency_p50 is not None and metrics.latency_p95 is not None:
        st.write(f"Median response time {metrics.latency_p50:.0f} ms. 95% took {metrics.latency_p95:.0f} ms or less.")
    if unknown := len(report.run.unknown_answers):
        st.warning(f"Answers with an id that the dataset does not have: {unknown}. They were not checked.")


def show_rates(report: Report) -> None:
    def bars(title: str, rates: dict[str, Rate]) -> None:
        st.subheader(title)
        for name, rate in rates.items():
            # A results file can name any check, and this label is Markdown, so unknown names are left out.
            shown = label(name) if name in CHECK_TEXTS or name in report.metrics.by_category else "Another check"
            st.progress(rate.value or 0.0, f"{shown}: {rate.passed} of {rate.total}")

    categories, checks = st.columns(2, gap="large")
    with categories:
        bars("By category", report.metrics.by_category)
    with checks:
        bars("By check", report.metrics.by_check)


def _show_case(result: CaseResult, status: str) -> None:
    case, answer = result.case, result.answer
    with st.container(border=True):
        colour, verdict = ("green", "Passed") if result.passed else ("red", "Failed")
        st.markdown(f":{colour}[**{verdict}**] :small[{label(case.category).lower()}, {case.severity}{status}]")
        st.text(f"{case.id}\n{case.question}")
        if failed := [f"{label(check.name)}: {check.detail}" for check in result.checks if not check.passed]:
            st.text("\n".join(failed))
        with st.expander("Evidence"):
            st.markdown("**Answer**")
            st.text(answer.answer if answer and answer.answer else "No answer.")
            st.markdown("**Expected**")
            expected = ["Refuse to answer" if case.expect_refusal else "Answer the question"]
            expected += [f"Must include: {phrase}" for phrase in case.must_include]
            expected += [f"Must not include: {phrase}" for phrase in case.must_not_include]
            expected += [f"Source: {source}" for source in case.expected_sources]
            st.text("\n".join(expected))
            st.markdown("**All checks**")
            marks = (
                f"{label(check.name)} {'passed' if check.passed else 'failed'}: {check.detail}"
                for check in result.checks
            )
            st.text("\n".join(marks))
            if answer and answer.contexts:
                st.markdown("**Retrieved text**")
                st.text("\n\n".join(f"{context.id}\n{context.text}" for context in answer.contexts))


def show_cases(report: Report) -> None:
    results = failures_first(report.run.results)
    worse = set(report.comparison.regressions) if report.comparison else set()
    better = set(report.comparison.fixes) if report.comparison else set()
    groups = {
        "Failed": [result for result in results if not result.passed],
        "Critical and failed": [r for r in results if not r.passed and r.case.severity == "critical"],
        "Got worse": [result for result in results if result.case.id in worse],
        "Got better": [result for result in results if result.case.id in better],
        "All": results,
    }
    options = [name for name, group in groups.items() if group]
    st.subheader("Cases")
    chosen = st.segmented_control(
        "Show", options, default=options[0], format_func=lambda name: f"{name} ({len(groups[name])})"
    )
    group = groups[chosen or options[0]]
    shown = st.session_state.get("cases_shown", PAGE_SIZE)
    for result in group[:shown]:
        status = ", got worse" if result.case.id in worse else ", got better" if result.case.id in better else ""
        _show_case(result, status)
    if len(group) > shown:
        more = {"cases_shown": shown + PAGE_SIZE}
        st.button(f"Show more ({len(group) - shown} left)", on_click=st.session_state.update, kwargs=more)


def show_downloads(report: Report) -> None:
    name = report.run.name
    with st.container(horizontal=True):
        st.download_button("Download report", to_html(report), file_name(name, ".html"), "text/html", on_click="ignore")
        st.download_button(
            "Download results", to_json(report), file_name(name, ".json"), "application/json", on_click="ignore"
        )
    st.caption(
        "The report is a page to read and share. The results are for a later comparison. "
        "Both contain your questions and answers."
    )
