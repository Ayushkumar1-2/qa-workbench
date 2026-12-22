from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import Server

import rageval
from rageval import __version__
from rageval.cli import main, printable
from rageval.demo import demo_file

GOLDEN = "cases:\n  - {id: a, question: Q, severity: critical, must_include: ['yes']}\n  - {id: b, question: Q}\n"


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    Path("golden.yaml").write_text(GOLDEN, "utf-8")
    Path("good.json").write_text(json.dumps([{"id": "a", "answer": "yes"}, {"id": "b", "answer": "ok"}]), "utf-8")
    Path("bad.json").write_text(json.dumps([{"id": "a", "answer": "no"}, {"id": "c", "answer": "ok"}]), "utf-8")
    return tmp_path


def test_run_passes_and_writes_every_report(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "run",
            "golden.yaml",
            "good.json",
            "--name",
            "v1",
            "--html",
            "out/r.html",
            "--json",
            "out/r.json",
            "--markdown",
            "out/r.md",
        ]
    )
    assert code == 0
    assert "Release gate: PASSED" in capsys.readouterr().out
    assert (folder / "out/r.html").read_text("utf-8").startswith("<!doctype html>")
    assert json.loads((folder / "out/r.json").read_text("utf-8"))["name"] == "v1"
    assert (folder / "out/r.md").read_text("utf-8").startswith("## ✅")


@pytest.mark.usefixtures("folder")
def test_run_fails_with_reasons(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "golden.yaml", "bad.json"]) == 1
    output = capsys.readouterr().out
    assert "- a (critical): expected facts" in output
    assert "- b (major): answered" in output
    assert "Not checked: 1 answers" in output
    assert "Critical cases: 0% (0 of 1), but at least 100% is required." in output


@pytest.mark.usefixtures("folder")
def test_a_regression_can_fail_the_gate(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "golden.yaml", "good.json", "--json", "before.json"]) == 0
    options = ["--min-overall", "0", "--min-critical", "0", "--json", "after.json"]
    assert main(["run", "golden.yaml", "bad.json", "--baseline", "before.json", *options]) == 0
    assert main(["compare", "before.json", "after.json", *options[:4]]) == 0
    assert main(["compare", "before.json", "after.json", *options[:4], "--fail-on-regression"]) == 1
    assert "2 cases passed before and fail now." in capsys.readouterr().out


@pytest.mark.usefixtures("folder")
def test_validate(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", "golden.yaml"]) == 0
    assert "golden: 2 cases, 1 of them critical." in capsys.readouterr().out


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (["validate", "missing.yaml"], "missing.yaml: No such file"),
        (["validate", "good.json"], "good.json: The dataset needs a “cases” list"),
        (["run", "golden.yaml", "golden.yaml"], "golden.yaml: The file is not valid JSON"),
        (["run", "golden.yaml", "good.json", "--min-overall", "85"], "must be between 0 and 1"),
        (["run", "golden.yaml", "good.json", "--fail-on-regression"], "needs a baseline"),
        (["compare", "good.json", "good.json"], "good.json: This is not a rageval results file"),
        (["run", "golden.yaml", "good.json", "--html", "golden.yaml/x.html"], "cannot be written there"),
        (["run", "golden.yaml", "good.json", "--json", "."], "cannot be written there"),
        (["collect", "golden.yaml", "good.json", "x.json"], "good.json: The endpoint file needs"),
    ],
)
@pytest.mark.usefixtures("folder")
def test_bad_input_gives_exit_code_2(arguments: list[str], expected: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(arguments) == 2
    assert expected in capsys.readouterr().err


def test_long_lists_are_cut(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (folder / "many.yaml").write_text("cases:\n" + "".join(f"  - {{id: c{n}, question: Q}}\n" for n in range(30)))
    assert main(["run", "many.yaml", "good.json"]) == 1
    assert "and 10 more" in capsys.readouterr().out


def test_demo(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo", "demo"]) == 0
    output = capsys.readouterr().out
    assert output.index("Release gate: FAILED") < output.index("Release gate: PASSED")
    assert (folder / "demo/golden.yaml").read_text("utf-8") == demo_file("golden.yaml")
    assert main(["run", "demo/golden.yaml", "demo/toy-baseline.answers.json"]) == 1
    assert main(["compare", "demo/toy-baseline.results.json", "demo/toy-guarded.results.json"]) == 0


def test_the_example_files_are_the_ones_that_the_demo_writes(folder: Path) -> None:
    main(["demo", "demo"])
    for example in (Path(__file__).parent.parent / "examples/northwind").iterdir():
        assert example.read_text("utf-8") == (folder / "demo" / example.name).read_text("utf-8")


def test_the_judge_does_not_start_when_the_reports_cannot_be_written(
    server: Server, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del folder
    monkeypatch.setenv("ANTHROPIC_API_KEY", "made-up")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
    assert main(["run", "golden.yaml", "good.json", "--judge", "--html", "golden.yaml/x.html"]) == 2
    assert main(["run", "golden.yaml", "good.json", "--judge", "--fail-on-regression"]) == 2
    assert not server.requests


def test_a_comparison_names_a_changed_dataset(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (folder / "other.yaml").write_text("cases:\n  - {id: a, question: Q, must_include: ['yes']}\n", "utf-8")
    assert main(["run", "golden.yaml", "good.json", "--json", "before.json"]) == 0
    assert main(["run", "other.yaml", "good.json", "--json", "after.json"]) == 0
    assert main(["compare", "before.json", "after.json", "--fail-on-regression"]) == 0
    assert "The cases differ: 0 added, 1 removed and 1 edited." in capsys.readouterr().out


def test_collect_and_judge(server: Server, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server.reply_json({"answer": "yes"})
    (folder / "endpoint.yaml").write_text(f"url: {server.url}\n", "utf-8")
    assert main(["collect", "golden.yaml", "endpoint.yaml", "answers.json"]) == 0
    assert [answer["answer"] for answer in json.loads((folder / "answers.json").read_text("utf-8"))] == ["yes", "yes"]

    monkeypatch.setenv("ANTHROPIC_API_KEY", "made-up")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
    grade = {"type": "text", "text": '{"passed": false, "reason": "Too short."}'}
    server.reply_json(
        {"id": "m", "type": "message", "role": "assistant", "content": [grade], "stop_reason": "end_turn"}
    )
    (folder / "rubric.txt").write_text("Only long answers pass.", "utf-8")
    judge = ["--judge", "--judge-rubric", "rubric.txt", "--judge-model", "claude-sonnet-5-5"]
    assert main(["run", "golden.yaml", "answers.json", *judge]) == 1
    request = server.requests[-1]["body"]
    assert request["model"] == "claude-sonnet-5-5"
    assert "Only long answers pass." in request["messages"][0]["content"]


@pytest.mark.security
def test_printed_text_cannot_control_the_terminal_or_the_ci_log(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert printable("a\x1b[31m\r\n::error::b\u202e##[add-mask]c") == "a [31m  ::error::b ## [add-mask]c"
    assert printable("  ::error::x") == ": :error::x"
    answers = json.dumps([{"id": "x", "answer": "y"}])
    (folder / "x.json").write_text(answers, "utf-8")
    case = {"id": "a\n::error::pwned\x1b[2J", "question": "Q"}
    (folder / "golden.csv").write_text(f'id,question\n"{case["id"]}",Q\n', "utf-8")
    assert main(["run", "golden.csv", "x.json", "--name", "::warning::x"]) == 1
    (folder / "named.yaml").write_text("name: '::error::pwned'\ncases:\n  - {id: a, question: Q}\n", "utf-8")
    assert main(["validate", "named.yaml"]) == 0
    assert main(["run", "named.yaml", "x.json", "--json", "r.json"]) == 1
    assert main(["compare", "r.json", "r.json"]) == 1
    output = capsys.readouterr().out
    assert "\x1b" not in output
    assert not any(line.lstrip().startswith("::") for line in output.splitlines())


def test_an_old_console_does_not_crash_the_command(folder: Path) -> None:
    (folder / "x.csv").write_text("id,question\nहिन्दी,Q\n", "utf-8")
    source = str(Path(rageval.__file__).parent.parent)
    result = subprocess.run(
        [sys.executable, "-m", "rageval.cli", "run", "x.csv", "good.json"],
        cwd=folder,
        env={"PYTHONPATH": source, "PYTHONIOENCODING": "cp1252", "SYSTEMROOT": "C:\\Windows", "PYTHONUTF8": "0"},
        capture_output=True,
        check=False,
    )
    assert result.returncode == 1, result.stderr
    assert b"Release gate: FAILED" in result.stdout


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit, match="0"):
        main(["--version"])
    assert capsys.readouterr().out.strip() == f"rageval {__version__}"
