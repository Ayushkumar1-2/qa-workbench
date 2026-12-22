"""The command line. Exit codes: 0 means passed, 1 means the gate failed, 2 means the input cannot be used."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from io import TextIOWrapper
from pathlib import Path

from rageval import __version__
from rageval.answers import parse_answers
from rageval.collect import collect, parse_endpoint
from rageval.dataset import parse_dataset, short_name
from rageval.demo import ASSISTANTS, demo_answers, demo_dataset, demo_file
from rageval.evaluate import ExtraCheck, Run, evaluate, parse_run
from rageval.gate import Thresholds
from rageval.inputs import InputError, decode
from rageval.judge import DEFAULT_RUBRIC, MODEL, Judge, make_client
from rageval.report import Report, build_report, to_html, to_json, to_markdown
from rageval.report.build import failures_first, label

PASSED, FAILED, BAD_INPUT = 0, 1, 2
MAX_LISTED = 20


def printable(text: str) -> str:
    """Makes untrusted text safe to print: no terminal codes, and no commands for the GitHub Actions log."""
    line = "".join(char if char.isprintable() else " " for char in text).replace("##[", "## [")
    # The runner reads a line that starts with :: as a command, even after spaces.
    return f": {line.lstrip()[1:]}" if line.lstrip().startswith("::") else line


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise InputError(f"{path}: {error.strerror or 'the file cannot be read'}.") from None


def _write(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8", newline="\n")
    except OSError as error:
        raise InputError(f"{path}: {error.strerror or 'the file cannot be written'}.") from None
    print(f"Wrote {printable(str(path))}")


def _load[T](path: Path, parse: Callable[[bytes, str], T]) -> T:
    """Reads one file. A problem gets the name of the file, because a command reads several."""
    content = _read(path)
    try:
        return parse(content, path.name)
    except InputError as error:
        raise InputError(*(f"{path.name}: {problem}" for problem in error.problems)) from None


def _results(path: Path) -> Run:
    return _load(path, lambda content, _name: parse_run(content))


def _print_report(report: Report) -> None:
    metrics, comparison = report.metrics, report.comparison
    print(f"\n{printable(report.run.name)} on {printable(report.run.dataset)}")
    print(f"  All cases       {metrics.overall}")
    print(f"  Critical cases  {metrics.critical}")
    failed = [result for result in failures_first(report.run.results) if not result.passed]
    if failed:
        print("\nFailed cases")
    for result in failed[:MAX_LISTED]:
        checks = ", ".join(label(check.name).lower() for check in result.checks if not check.passed)
        print(f"  - {printable(result.case.id)} ({result.case.severity}): {printable(checks)}")
    if len(failed) > MAX_LISTED:
        print(f"  and {len(failed) - MAX_LISTED} more")
    if report.run.unknown_answers:
        print(f"\nNot checked: {len(report.run.unknown_answers)} answers with an id that the dataset does not have.")
    if comparison:
        print(f"\nCompared with {printable(report.baseline.name if report.baseline else '')}")
        print(f"  Passed before, fails now   {len(comparison.regressions)}")
        print(f"  Failed before, passes now  {len(comparison.fixes)}")
        print(f"  Still failing              {len(comparison.still_failing)}")
        if comparison.dataset_note:
            print(f"  {comparison.dataset_note}")
    print(f"\n{report.thresholds.describe(metrics.critical.total)}")
    print(f"Release gate: {'PASSED' if report.gate.passed else 'FAILED'}")
    for reason in report.gate.reasons:
        print(f"  - {reason}")


def _finish(report: Report, args: argparse.Namespace) -> int:
    _print_report(report)
    print()
    for path, render in ((args.html, to_html), (args.json, to_json), (args.markdown, to_markdown)):
        if path:
            _write(path, render(report))
    return PASSED if report.gate.passed else FAILED


def _thresholds(args: argparse.Namespace, has_baseline: bool) -> Thresholds:
    """Checks the gate options and the report paths before any work, so a paid judge is never wasted."""
    if args.fail_on_regression and not has_baseline:
        raise InputError("Failing on a regression needs a baseline to compare with.")
    for path in (args.html, args.json, args.markdown):
        if path and (path.is_dir() or any(parent.exists() and not parent.is_dir() for parent in path.parents)):
            raise InputError(f"{printable(str(path))}: the report cannot be written there.")
    return Thresholds(args.min_overall, args.min_critical, args.fail_on_regression)


def _judge(args: argparse.Namespace) -> ExtraCheck | None:
    if not args.judge:
        return None
    rubric = _load(args.judge_rubric, lambda content, _name: decode(content)) if args.judge_rubric else DEFAULT_RUBRIC
    print(f"The judge sends each question, answer and source to the Claude API ({args.judge_model}).", file=sys.stderr)
    return Judge(make_client(), rubric, args.judge_model)


def _run(args: argparse.Namespace) -> int:
    dataset = _load(args.dataset, parse_dataset)
    answers = _load(args.answers, parse_answers)
    baseline = _results(args.baseline) if args.baseline else None
    thresholds = _thresholds(args, baseline is not None)
    run = evaluate(dataset, answers, args.name or short_name(args.answers.stem), _judge(args))
    return _finish(build_report(run, thresholds, baseline), args)


def _validate(args: argparse.Namespace) -> int:
    dataset = _load(args.dataset, parse_dataset)
    critical = sum(case.severity == "critical" for case in dataset.cases)
    print(f"{printable(dataset.name)}: {len(dataset.cases)} cases, {critical} of them critical. The file is valid.")
    return PASSED


def _compare(args: argparse.Namespace) -> int:
    thresholds = _thresholds(args, has_baseline=True)
    return _finish(build_report(_results(args.current), thresholds, _results(args.baseline)), args)


def _demo(args: argparse.Namespace) -> int:
    folder: Path = args.output_dir
    _write(folder / "golden.yaml", demo_file("golden.yaml"))
    dataset = demo_dataset()
    baseline: Run | None = None
    for name in ASSISTANTS:
        answers = demo_answers(name)
        _write(folder / f"{name}.answers.json", json.dumps([asdict(answer) for answer in answers], indent=1))
        report = build_report(evaluate(dataset, answers, name), baseline=baseline)
        baseline = report.run
        _print_report(report)
        print()
        _write(folder / f"{name}.results.json", to_json(report))
        _write(folder / f"{name}.html", to_html(report))
    return PASSED


def _collect(args: argparse.Namespace) -> int:
    dataset = _load(args.dataset, parse_dataset)
    endpoint = _load(args.endpoint, lambda content, _name: parse_endpoint(content))

    def report(case_id: str, problem: str | None) -> None:
        print(f"  - {printable(case_id)}: {printable(problem) if problem else 'answered'}", file=sys.stderr)

    answers = collect(endpoint, dataset, report)
    _write(args.output, json.dumps([asdict(answer) for answer in answers], indent=1, ensure_ascii=False))
    return PASSED


def _add_report_options(parser: argparse.ArgumentParser) -> None:
    gate = parser.add_argument_group("release gate")
    gate.add_argument("--min-overall", type=float, default=0.85, metavar="SHARE", help="of all cases (default: 0.85)")
    gate.add_argument("--min-critical", type=float, default=1.0, metavar="SHARE", help="of critical cases (default: 1)")
    gate.add_argument("--fail-on-regression", action="store_true", help="fail if a case passed in the baseline")
    output = parser.add_argument_group("reports")
    output.add_argument("--html", type=Path, metavar="FILE", help="a page to read and share")
    output.add_argument("--json", type=Path, metavar="FILE", help="results, also the baseline for a later run")
    output.add_argument("--markdown", type=Path, metavar="FILE", help="a short summary")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rageval", description="Test an AI assistant the way you test software.")
    parser.add_argument("--version", action="version", version=f"rageval {__version__}")
    commands = parser.add_subparsers(required=True, metavar="command")

    run = commands.add_parser("run", help="check answers against a dataset and decide the release gate")
    run.add_argument("dataset", type=Path, help="golden dataset, .yaml or .csv")
    run.add_argument("answers", type=Path, help="answers of the assistant, .json, .jsonl or .csv")
    run.add_argument("--baseline", type=Path, metavar="FILE", help="earlier results (JSON) to compare with")
    run.add_argument("--name", help="name of this run (default: the name of the answers file)")
    judge = run.add_argument_group("judge (sends the answers to the Claude API with your own key)")
    judge.add_argument("--judge", action="store_true", help="also let Claude grade every answer")
    judge.add_argument("--judge-rubric", type=Path, metavar="FILE", help="your own rubric, as plain text")
    judge.add_argument("--judge-model", default=MODEL, metavar="MODEL", help="default: %(default)s")
    _add_report_options(run)
    run.set_defaults(action=_run)

    validate = commands.add_parser("validate", help="check a dataset file")
    validate.add_argument("dataset", type=Path)
    validate.set_defaults(action=_validate)

    compare = commands.add_parser("compare", help="compare two results files")
    compare.add_argument("baseline", type=Path, help="results of the earlier run (JSON)")
    compare.add_argument("current", type=Path, help="results of the new run (JSON)")
    _add_report_options(compare)
    compare.set_defaults(action=_compare)

    collector = commands.add_parser("collect", help="ask a live HTTP endpoint every question and save the answers")
    collector.add_argument("dataset", type=Path)
    collector.add_argument("endpoint", type=Path, help="YAML file that describes the endpoint")
    collector.add_argument("output", type=Path, help="answers file to write (.json)")
    collector.set_defaults(action=_collect)

    demo = commands.add_parser("demo", help="evaluate an unsafe and a safe toy assistant")
    demo.add_argument("output_dir", type=Path, nargs="?", default=Path("rageval-demo"), help="default: %(default)s")
    demo.set_defaults(action=_demo)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, TextIOWrapper):
            stream.reconfigure(errors="replace")  # an old Windows console cannot show every character
    args = _parser().parse_args(argv)
    try:
        code: int = args.action(args)
    except InputError as error:
        for problem in error.problems:
            print(f"error: {printable(problem)}", file=sys.stderr)
        return BAD_INPUT
    return code


if __name__ == "__main__":
    sys.exit(main())
