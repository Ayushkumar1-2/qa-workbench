"""Turns a run into something to read: a standalone HTML page, a Markdown summary or a JSON file."""

from rageval.report.build import Report, build_report
from rageval.report.html import to_html
from rageval.report.markdown import to_markdown
from rageval.report.results import to_json

__all__ = ["Report", "build_report", "to_html", "to_json", "to_markdown"]
