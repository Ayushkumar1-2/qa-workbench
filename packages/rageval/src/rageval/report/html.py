"""The HTML report: one file that works offline, runs no scripts and loads nothing.

Dataset and answer text is untrusted. Jinja2 escapes all of it, and the page's policy blocks every script, so even a
mistake in the template could not run anything.
"""

from __future__ import annotations

import base64
import hashlib
from functools import cache
from importlib.resources import files

from jinja2 import Environment, FunctionLoader, StrictUndefined, Template

from rageval import __version__
from rageval.compare import Delta
from rageval.evaluate import CaseResult
from rageval.metrics import format_percent
from rageval.report.build import CHECK_TEXTS, Report, failures_first, label


def _read(name: str) -> str:
    return files(__package__).joinpath(name).read_text("utf-8")


@cache
def _template() -> Template:
    environment = Environment(  # nosemgrep: direct-use-of-jinja2  # not a Flask app, and everything is escaped
        autoescape=True,
        loader=FunctionLoader(_read),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.filters["label"] = label
    environment.filters["percent"] = lambda value: "Not measured" if value is None else format_percent(value)
    environment.filters["points"] = _points
    return environment.get_template("report.html")


def _points(delta: Delta) -> str:
    """A change in percentage points, such as `+24 points`."""
    if delta.change is None:
        return "No earlier value"
    points = round(delta.change * 100, 1)
    if not points:
        return "No change"
    return f"{points:+g} {'point' if abs(points) == 1 else 'points'}"


def _status(report: Report, result: CaseResult) -> str:
    if report.comparison and result.case.id in report.comparison.regressions:
        return "regression"
    return "fix" if report.comparison and result.case.id in report.comparison.fixes else ""


def to_html(report: Report) -> str:
    style = _read("report.css")
    digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    ordered = failures_first(report.run.results)
    failed = [result for result in ordered if not result.passed]
    return _template().render(
        style=style,
        policy=f"default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'",
        version=__version__,
        report=report,
        run=report.run,
        metrics=report.metrics,
        comparison=report.comparison,
        deltas={delta.name: delta for delta in report.comparison.deltas} if report.comparison else {},
        check_texts=CHECK_TEXTS,
        cases=[(result, _status(report, result)) for result in ordered],
        numbers={result.case.id: number for number, result in enumerate(ordered, 1)},
        failed=len(failed),
        failed_critical=sum(result.case.severity == "critical" for result in failed),
        created=report.created.strftime("%d %B %Y, %H:%M UTC").lstrip("0"),
    )
