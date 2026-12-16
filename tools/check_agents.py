"""Lint Claude Code subagent definitions so a team's agents stay consistent and least-privilege.

Rules (see ai-dev-workflow/README.md):
  - Each file starts with YAML-style frontmatter containing `name`, `description` and `tools`.
  - `name` is kebab-case and matches the file name.
  - `tools` only lists known tools.
  - Read-only roles (reviewer, planner) may not have Write, Edit or Bash.

Usage:
    python tools/check_agents.py ai-dev-workflow/templates/agents
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

KNOWN_TOOLS = {"Read", "Grep", "Glob", "Edit", "Write", "Bash", "WebFetch", "WebSearch"}
WRITE_TOOLS = {"Edit", "Write", "Bash"}
READ_ONLY_ROLES = {"reviewer", "planner"}
NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise ValueError("frontmatter is not closed") from exc
    meta = {}
    for line in lines[1:end]:
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    if not "\n".join(lines[end + 1 :]).strip():
        raise ValueError("agent has no instructions after the frontmatter")
    return meta


def check_file(path: Path) -> list[str]:
    try:
        meta = parse_frontmatter(path.read_text())
    except ValueError as exc:
        return [str(exc)]
    errors = [f"missing '{key}'" for key in ("name", "description", "tools") if not meta.get(key)]
    name = meta.get("name", "")
    if name and not NAME.match(name):
        errors.append(f"name '{name}' is not kebab-case")
    if name and name != path.stem:
        errors.append(f"name '{name}' does not match file name '{path.stem}'")
    tools = {t.strip() for t in meta.get("tools", "").split(",") if t.strip()}
    if unknown := tools - KNOWN_TOOLS:
        errors.append(f"unknown tools: {sorted(unknown)}")
    if name in READ_ONLY_ROLES and tools & WRITE_TOOLS:
        errors.append(f"read-only role '{name}' must not have {sorted(tools & WRITE_TOOLS)}")
    return errors


def check_dir(folder: Path) -> dict[str, list[str]]:
    return {p.name: check_file(p) for p in sorted(folder.glob("*.md"))}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    results = check_dir(Path(argv[1]))
    for name, errors in results.items():
        print(f"{'OK  ' if not errors else 'FAIL'} {name}" + "".join(f"\n     - {e}" for e in errors))
    return 1 if any(results.values()) or not results else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
