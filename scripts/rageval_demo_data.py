"""Runs the rageval demo and writes the results that the website shows, so that no number is typed by hand.

Run with: python scripts/rageval_demo_data.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rageval.demo import ASSISTANTS, demo_answers, demo_dataset
from rageval.evaluate import evaluate
from rageval.metrics import Rate
from rageval.report import build_report
from rageval.report.build import label

OUTPUT = Path(__file__).parent.parent / "apps/web/src/data/rageval-demo.json"


def _rate(rate: Rate) -> dict[str, int]:
    return {"passed": rate.passed, "total": rate.total}


def demo_data() -> str:
    assistants: list[dict[str, Any]] = []
    for name in ASSISTANTS:
        report = build_report(evaluate(demo_dataset(), demo_answers(name), name))
        cases = [
            {
                "id": result.case.id,
                "question": result.case.question,
                "answer": result.answer.answer if result.answer else "",
                "critical": result.case.severity == "critical",
                "failed": [label(check.name) for check in result.checks if not check.passed],
            }
            for result in report.run.results
        ]
        assistants.append(
            {
                "name": name,
                "passed": report.gate.passed,
                "all": _rate(report.metrics.overall),
                "critical": _rate(report.metrics.critical),
                "grounding": report.metrics.grounding,
                "cases": cases,
            }
        )
    return json.dumps(assistants, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(demo_data(), "utf-8", newline="\n")
    print(f"Wrote {OUTPUT}")
