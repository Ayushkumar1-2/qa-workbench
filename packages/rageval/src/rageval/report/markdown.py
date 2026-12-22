"""A short Markdown summary, made for the job summary of GitHub Actions."""

from __future__ import annotations

import re

from rageval.metrics import Rate
from rageval.report.build import Report, failures_first, label

MAX_LISTED = 50
_PUNCTUATION = re.compile(r"([!-/:-@\[-`{-~])")


def escape(text: str, limit: int = 200) -> str:
    """Makes untrusted text plain. In Markdown, a backslash takes the meaning away from any punctuation mark."""
    line = " ".join(text.split())
    return _PUNCTUATION.sub(r"\\\1", f"{line[:limit]}…" if len(line) > limit else line)


def _table(title: str, rates: dict[str, Rate]) -> list[str]:
    rows = [f"| {escape(label(name))} | {rate.passed} of {rate.total} |" for name, rate in rates.items()]
    return [f"| {title} | Passed |", "| --- | --- |", *rows, ""]


def _listed(title: str, ids: tuple[str, ...]) -> list[str]:
    if not ids:
        return []
    more = f" and {len(ids) - MAX_LISTED} more" if len(ids) > MAX_LISTED else ""
    return [f"**{title} ({len(ids)}):** {', '.join(escape(name) for name in ids[:MAX_LISTED])}{more}", ""]


def to_markdown(report: Report) -> str:
    metrics, comparison = report.metrics, report.comparison
    lines = [
        f"## {'✅ Release gate passed' if report.gate.passed else '❌ Release gate failed'}",
        "",
        f"{escape(report.run.dataset)}, {escape(report.run.name)}",
        "",
        *(f"- {reason}" for reason in report.gate.reasons),
        "",
        report.thresholds.describe(metrics.critical.total),
        "",
        f"**All cases:** {metrics.overall}. **Critical cases:** {metrics.critical}.",
        "",
    ]
    if comparison:
        lines += _listed("Passed before, fails now", comparison.regressions)
        lines += _listed("Failed before, passes now", comparison.fixes)
        lines += [comparison.dataset_note, ""] if comparison.dataset_note else []
    failed = [result for result in failures_first(report.run.results) if not result.passed]
    if failed:
        lines += ["| Failed case | Severity | Checks that failed |", "| --- | --- | --- |"]
        for result in failed[:MAX_LISTED]:
            checks = ", ".join(escape(label(check.name)) for check in result.checks if not check.passed)
            lines.append(f"| {escape(result.case.id)} | {result.case.severity} | {checks} |")
        if len(failed) > MAX_LISTED:
            lines.append(f"| and {len(failed) - MAX_LISTED} more | | |")
        lines.append("")
    lines += _table("Category", metrics.by_category)
    lines += _table("Check", metrics.by_check)
    return "\n".join(lines)
