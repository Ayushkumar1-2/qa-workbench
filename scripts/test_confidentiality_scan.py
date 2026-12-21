"""Tests for the confidentiality scan. Bad samples are assembled at run time, so this file stays clean."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from confidentiality_scan import AUTHOR_PREFIX, load_allowed, main, scan_author, scan_history, scan_text

NONE: frozenset[str] = frozenset()
AT = "@"
DOT = "."


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        (f"write to someone{AT}some-company{DOT}com", "email address"),
        (f"https://build{DOT}team{DOT}corp/job", "internal host"),
        (f"db01{DOT}prod{DOT}internal", "internal host"),
        (f"http://wiki{DOT}local/page", "internal host"),
        (f"https://jira{DOT}some-company{DOT}com/browse", "internal tool"),
        (f"https://some-team{DOT}atlassian{DOT}net", "hosted tracker"),
        ("host 10" + ".0.12.7", "private IP"),
        ("host 192" + ".168.1.20", "private IP"),
        (f"db01{DOT}prod{DOT}local is down", "internal host"),
        ("fixes ABC" + "-1234 today", "ticket ID"),
        ("feature/ABC" + "-1234-login", "ticket ID"),
        ("docs/notes_ABC" + "-1234.md", "ticket ID"),
        ("https://tracker.example.com/browse/ABC" + "-1234", "ticket ID"),
        ("https://tracker.example.com/browse/abc" + "-1234", "tracker link"),
        ("call +91" + " 98765" + " 43210", "phone number"),
        ("call 98765" + "43210", "phone number"),
    ],
)
def test_finds_internal_data(text: str, rule: str) -> None:
    assert [finding.rule for finding in scan_text("sample", text, NONE)] == [rule]


@pytest.mark.parametrize(
    "text",
    [
        "guest@example.com and ops@mail.example.org",
        "96521538+Ayushkumar1-2@users.noreply.github.com",
        "Co-Authored-By: Claude <noreply@anthropic.com>",
        "Signed-off-by: dependabot[bot] <support@github.com>",
        "SHA-256, UTF-8, ISO-8601, CVE-2024 and WCAG-2",
        "the fictional ticket DEMO-101",
        "http://127.0.0.1:4321/ and settings.local.json and app/settings.local.json",
        "the timestamp 1766300000",
        "astro@7.5.2 and @playwright/test@1.66.1",
        "node:internal/modules and self.internal()",
    ],
)
def test_accepts_safe_text(text: str) -> None:
    assert list(scan_text("sample", text, NONE)) == []


def test_lock_files_skip_only_the_ticket_rule() -> None:
    ticket = "ABC" + "-1234"
    assert list(scan_text("package-lock.json", ticket, NONE, lock_file=True)) == []
    assert list(scan_text("package-lock.json", f"a{AT}some-company{DOT}com", NONE, lock_file=True))


def test_allow_list_needs_a_reason(tmp_path: Path) -> None:
    path = tmp_path / "allow.txt"
    path.write_text("# comment\n\na-name  # a product name\n", "utf-8")
    assert load_allowed(path) == {"a-name"}
    path.write_text("a-name\n", "utf-8")
    with pytest.raises(ValueError, match="add a reason"):
        load_allowed(path)


def test_unknown_authors_are_reported() -> None:
    assert list(scan_author("commit", "Somebody Else", "somebody@example.com"))
    assert not list(scan_author("commit", "Somebody Else", "1+somebody@users.noreply.github.com"))
    assert not list(scan_author("commit", "Ayush Kumar", "somebody@example.com"))


def test_history_includes_removed_lines_and_authors() -> None:
    email = f"dev{AT}some-company{DOT}com"
    header = AUTHOR_PREFIX + "\x01".join(["a" * 40, "Somebody Else", email, "GitHub", "noreply@github.com"])
    findings = list(scan_history([header, "diff --git a/x b/x", f"-{email}"], NONE))
    assert [finding.rule for finding in findings] == ["unknown author", "email address", "email address"]


def test_adversarial_input_is_fast() -> None:
    # Bounded quantifiers keep every rule linear enough; the pytest timeout in CI is the limit.
    for piece in ("a.", "a-", "A1-", "9", "@a.", "a" * 63 + "."):
        list(scan_text("sample", piece * 20_000, NONE))


def run_git(*args: str) -> None:
    subprocess.run(["git", *args], check=True, capture_output=True)


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    run_git("init", "-q")
    run_git("config", "user.name", "Ayush Kumar")
    run_git("config", "user.email", "dev@example.com")
    run_git("config", "core.hooksPath", "none")
    return tmp_path


def commit(message: str) -> None:
    run_git("add", "-A")
    run_git("commit", "-q", "-m", message)


def test_a_clean_repository_passes(repository: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repository / "a.txt").write_text("hello", "utf-8")
    (repository / "b.png").write_bytes(f"x{AT}some-company{DOT}com".encode())
    assert main() == 0
    commit("first")
    assert main() == 0
    assert "working tree and 1 commits" in capsys.readouterr().out


def test_a_deleted_secret_is_still_found_in_the_history(repository: Path, capsys: pytest.CaptureFixture[str]) -> None:
    leak = repository / "leak.txt"
    leak.write_text(f"dev{AT}some-company{DOT}com\n", "utf-8")
    assert main() == 1
    assert "email address in leak.txt" in capsys.readouterr().err
    commit("oops")
    leak.unlink()
    commit("remove it")
    assert main() == 1
    assert "email address in commit" in capsys.readouterr().err


def test_a_windows_utf16_file_is_read(repository: Path) -> None:
    leak = repository / "leak.txt"
    leak.write_text(f"dev{AT}some-company{DOT}com", "utf-16")
    assert main() == 1
    commit("oops")
    leak.unlink()
    commit("remove it")
    assert main() == 1


def test_a_file_hidden_from_diffs_is_found_in_the_history(repository: Path) -> None:
    (repository / ".gitattributes").write_text("*.txt -diff\n", "utf-8")
    leak = repository / "leak.txt"
    leak.write_text(f"dev{AT}some-company{DOT}com\n", "utf-8")
    commit("oops")
    leak.unlink()
    commit("remove it")
    assert main() == 1


def test_branch_names_and_tag_messages_are_scanned(repository: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repository / "a.txt").write_text("hello", "utf-8")
    commit("first")
    run_git("branch", "fix/ABC" + "-1234")
    run_git("tag", "-a", "v1", "-m", f"thanks to dev{AT}some-company{DOT}com")
    assert main() == 1
    errors = capsys.readouterr().err
    assert "ticket ID in a branch or tag" in errors
    assert "email address in a branch or tag" in errors


def test_a_leak_only_in_a_merge_is_found(repository: Path) -> None:
    (repository / "a.txt").write_text("hello", "utf-8")
    commit("first")
    run_git("checkout", "-q", "-b", "side")
    (repository / "b.txt").write_text("side", "utf-8")
    commit("side")
    run_git("checkout", "-q", "-")
    run_git("merge", "-q", "--no-ff", "--no-commit", "side")
    leak = repository / "leak.txt"
    leak.write_text(f"dev{AT}some-company{DOT}com\n", "utf-8")
    commit("merge")
    leak.unlink()
    commit("remove it")
    assert main() == 1


def test_a_subfolder_run_scans_the_whole_repository(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repository / "leak.txt").write_text(f"dev{AT}some-company{DOT}com", "utf-8")
    (repository / "folder").mkdir()
    monkeypatch.chdir(repository / "folder")
    assert main() == 1
