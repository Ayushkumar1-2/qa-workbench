"""Blocks a push when the repository contains something that looks internal or personal.

Scans the working tree and the full git history (content, messages, authors, branch and tag names)
for company-style email addresses, internal hosts, private IPs, ticket IDs, phone numbers and unknown
authors. It cannot recognise a plain company name, an ordinary company web address or a lowercase
ticket ID outside a link, so those still need a careful look.
Known-safe strings live in scripts/confidentiality-allow.txt, one per line, each with a reason.

Run with: python scripts/confidentiality_scan.py
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

ALLOW_FILE = Path(__file__).with_name("confidentiality-allow.txt")
SAFE_EMAIL = re.compile(
    r"@(?:[\w-]+\.)*example\.(?:com|org|net)$|@users\.noreply\.github\.com$"
    r"|^noreply@(?:github|anthropic)\.com$|^(?:git|support)@github\.com$",
    re.IGNORECASE,
)
# Standards and advisories that look like ticket IDs, plus DEMO, the prefix for fictional tickets.
SAFE_TICKET = re.compile(r"^(?:SHA|UTF|ISO|RFC|CVE|CWE|GHSA|WCAG|OWASP|HTTP|TLS|ES|AES|PYSEC|DEMO|TM)-")
SAFE_AUTHORS = {"Ayush Kumar", "Ayushkumar1-2", "GitHub", "dependabot[bot]", "github-actions[bot]"}
NOREPLY = "@users.noreply.github.com"
LOCK_FILES = {"package-lock.json"}
BINARY_SUFFIXES = {".png", ".woff2"}
AUTHOR_PREFIX = "\x01author\x01"


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern[str]
    safe: re.Pattern[str] | None = None
    in_lock_files: bool = True


RULES = (
    Rule("email address", re.compile(r"\b[\w.+-]{1,64}@(?:[a-z0-9-]{1,63}\.){1,4}[a-z]{2,12}\b", re.I), SAFE_EMAIL),
    Rule("internal host", re.compile(r"\b(?:[a-z0-9-]{1,63}\.){1,5}(?:internal|corp|intranet|lan)\b(?![\w(])", re.I)),
    Rule("internal host", re.compile(r"://(?:[a-z0-9-]{1,63}\.){0,5}[a-z0-9-]{1,63}\.local\b", re.I)),
    Rule(
        "internal host",
        re.compile(r"(?<![\w./-])(?:[a-z0-9-]{1,63}\.){1,5}[a-z0-9-]{1,63}\.local\b(?!\.\w|[\w(-])", re.I),
    ),
    Rule("tracker link", re.compile(r"/browse/[a-z][a-z0-9]{1,9}-\d{1,6}\b")),
    Rule(
        "internal tool",
        re.compile(
            r"\b(?:jira|confluence|jenkins|gitlab|sonar|grafana)\.(?:[a-z0-9-]{1,63}\.){1,5}[a-z]{2,12}\b", re.I
        ),
    ),
    Rule("hosted tracker", re.compile(r"\b[a-z0-9-]{1,63}\.(?:atlassian\.net|sharepoint\.com|slack\.com)\b", re.I)),
    Rule(
        "private IP",
        re.compile(r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])"),
    ),
    Rule(
        "ticket ID",
        re.compile(r"(?<![A-Za-z0-9+=-])[A-Z][A-Z0-9]{1,9}-\d{1,6}(?![A-Za-z0-9+=])"),
        SAFE_TICKET,
        in_lock_files=False,
    ),
    Rule("phone number", re.compile(r"(?<![\w.-])(?:(?:\+91|0)[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?![\w.-])")),
)


@dataclass(frozen=True)
class Finding:
    rule: str
    where: str
    match: str


def scan_text(where: str, text: str, allowed: frozenset[str], *, lock_file: bool = False) -> Iterator[Finding]:
    """Yields every suspicious match in one text."""
    for rule in RULES:
        if lock_file and not rule.in_lock_files:
            continue
        for found in rule.pattern.finditer(text):
            match = found.group(0)
            if match in allowed or (rule.safe and rule.safe.search(match)):
                continue
            yield Finding(rule.name, where, match)


def scan_author(where: str, name: str, email: str) -> Iterator[Finding]:
    """Reports an unknown name, unless GitHub's private address shows that the author chose it for public work."""
    if name and name not in SAFE_AUTHORS and not email.endswith(NOREPLY):
        yield Finding("unknown author", where, name)


def load_allowed(path: Path = ALLOW_FILE) -> frozenset[str]:
    """Reads the allow list. Every entry needs a reason: `value  # reason`."""
    allowed = set()
    for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        value, separator, reason = line.partition("  # ")
        if not separator or not reason.strip():
            raise ValueError(f"{path.name}:{number}: add a reason after two spaces and '# '")
        allowed.add(value.strip())
    return frozenset(allowed)


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, check=True)
    return result.stdout.decode("utf-8", "replace")


def readable(data: bytes) -> str:
    """Decodes a file. Dropping the zero bytes makes UTF-16 text, common on Windows, readable too."""
    return data.replace(b"\0", b"").decode("utf-8", "replace")


def scan_tree(allowed: frozenset[str]) -> Iterator[Finding]:
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    for name in filter(None, listed):
        yield from scan_text("a file name", name, allowed)
        path = Path(name)
        if path.is_file() and path.suffix not in BINARY_SUFFIXES:
            yield from scan_text(name, readable(path.read_bytes()), allowed, lock_file=path.name in LOCK_FILES)


def scan_history(lines: Iterable[str], allowed: frozenset[str]) -> Iterator[Finding]:
    """Reads `git log -p` output. Removed lines count too: they stay public in the history."""
    commit, lock_file, binary = "history", False, False
    for line in lines:
        if line.startswith(AUTHOR_PREFIX):
            commit, *people = line.removeprefix(AUTHOR_PREFIX).split("\x01")
            lock_file = binary = False
            for name, email in zip(people[::2], people[1::2], strict=True):
                yield from scan_author(f"commit {commit[:10]}", name, email)
                yield from scan_text(f"commit {commit[:10]}", email, allowed)
        elif line.startswith("diff --git "):
            path = Path(line.rstrip('"'))
            lock_file, binary = path.name in LOCK_FILES, path.suffix in BINARY_SUFFIXES
        elif not binary:
            text = line[1:] if line[:1] in "+-" else line
            yield from scan_text(f"commit {commit[:10]}", text, allowed, lock_file=lock_file)


def main() -> int:
    allowed = load_allowed()
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    findings = list(scan_tree(allowed))
    refs = git("for-each-ref", "--format=%(refname) %(taggername) %(taggeremail)%0a%(contents)")
    findings += scan_text("a branch or tag", refs, allowed)
    commits = int(git("rev-list", "--all", "--count"))
    if commits:
        log_format = f"--format={AUTHOR_PREFIX}%H%x01%an%x01%ae%x01%cn%x01%ce%n%B".replace("\x01", "%x01")
        findings += scan_history(
            git("log", "--all", "-p", "-m", "--text", "--no-color", log_format).replace("\0", "").split("\n"), allowed
        )
    if findings:
        for finding in dict.fromkeys(findings):
            print(f"{finding.rule} in {finding.where}: {finding.match}", file=sys.stderr)
        print("\nFix these, or add a safe string to scripts/confidentiality-allow.txt with a reason.", file=sys.stderr)
        return 1
    print(f"Confidentiality scan clean: working tree and {commits} commits.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
