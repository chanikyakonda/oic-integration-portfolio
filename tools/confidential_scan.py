"""Pre-publish confidentiality scan: fail if a public repo contains secrets or private terms.

Two layers:
  1. Generic patterns, safe to publish: tokens, cloud keys, private keys, private IPs, real-looking emails,
     hard-coded passwords.
  2. Private terms (client, employer and project names) read from a local, git-ignored file
     `.confidential-terms` (one term per line) or the CONFIDENTIAL_TERMS environment variable (comma-separated).
     The list itself never enters the repository.

Usage:
    python tools/confidential_scan.py            # scan the repo, exit 1 on any finding
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TERMS_FILE = ROOT / ".confidential-terms"
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
TEXT_SUFFIXES = {".md", ".py", ".json", ".csv", ".sql", ".pks", ".pkb", ".sh", ".yml", ".yaml", ".txt", ".edi",
                 ".xml", ".dat", ".toml", ".cfg", ".ini", ""}

# Patterns are assembled from parts so this file does not match itself.
GENERIC = {
    "GitHub token": re.compile("gh" + r"[pousr]_[A-Za-z0-9]{36}"),
    "AWS access key": re.compile("AK" + r"IA[0-9A-Z]{16}"),
    "Private key": re.compile("-----BEGIN " + r"(RSA |EC |OPENSSH |DSA )?" + "PRIVATE KEY-----"),
    "Private IP address": re.compile(r"\b(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"),
    "Non-example email": re.compile(
        r"\b[A-Za-z0-9._%+-]+@(?!(?i:example)\.)[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"
    ),
    "Hard-coded password": re.compile(r"(?i)\b(pass" + r"word|passwd|pwd)\s*[:=]\s*['\"][^'\"\s]{4,}['\"]"),
}


def load_private_terms() -> list[str]:
    terms: list[str] = []
    if TERMS_FILE.exists():
        terms += [t.strip() for t in TERMS_FILE.read_text().splitlines() if t.strip() and not t.startswith("#")]
    terms += [t.strip() for t in os.environ.get("CONFIDENTIAL_TERMS", "").split(",") if t.strip()]
    return terms


def private_pattern(terms: list[str]) -> re.Pattern | None:
    if not terms:
        return None
    return re.compile(r"(?i)\b(" + "|".join(re.escape(t) for t in terms) + r")\b")


def scan_text(text: str, terms: list[str]) -> list[tuple[int, str]]:
    findings = []
    private = private_pattern(terms)
    for line_no, line in enumerate(text.splitlines(), start=1):
        for label, pattern in GENERIC.items():
            if pattern.search(line):
                findings.append((line_no, label))
        if private and private.search(line):
            findings.append((line_no, "Private term"))  # never echo the term itself
    return findings


def candidate_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=root,
                             capture_output=True, text=True, check=True).stdout.split()
        files = [root / f for f in out]
    except (subprocess.CalledProcessError, FileNotFoundError):
        files = [p for p in root.rglob("*") if p.is_file()]
    return [f for f in files
            if f.is_file() and not SKIP_DIRS & set(f.relative_to(root).parts)
            and f.suffix.lower() in TEXT_SUFFIXES and f.name != TERMS_FILE.name]


def scan_repo(root: Path = ROOT, terms: list[str] | None = None) -> list[str]:
    terms = load_private_terms() if terms is None else terms
    results = []
    for path in sorted(candidate_files(root)):
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        for line_no, label in scan_text(text, terms):
            results.append(f"{path.relative_to(root)}:{line_no}: {label}")
    return results


def main() -> int:
    terms = load_private_terms()
    findings = scan_repo(ROOT, terms)
    print(f"Scanned with {len(GENERIC)} generic patterns and {len(terms)} private terms.")
    for f in findings:
        print(f"  FOUND {f}")
    print("Clean." if not findings else f"{len(findings)} finding(s). Fix before publishing.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
