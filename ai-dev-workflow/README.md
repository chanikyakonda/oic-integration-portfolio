# AI-Assisted Engineering with Claude Code

How I use Claude Code as my day-to-day development environment on integration work, with guardrails strong
enough for enterprise and client-sensitive projects. The newer modules in this portfolio were built with AI assistance under these guardrails.

## Workflow

```mermaid
flowchart LR
    REQ["Request / ticket"] --> PLAN["planner<br/>(read-only)"]
    PLAN --> OK1{"Human approves plan"}
    OK1 --> IMPL["implementer<br/>schema → sample → code"]
    IMPL --> TEST["test-writer<br/>edge cases · failure paths"]
    TEST --> HOOK["Hooks<br/>ruff · pytest · confidentiality scan"]
    HOOK --> REV["reviewer<br/>(read-only)"]
    REV --> OK2{"Human approves push"}
    OK2 --> CI["CI<br/>same checks again"]
```

## What's in this folder

| File | Purpose |
|---|---|
| [templates/CLAUDE.md](templates/CLAUDE.md) | Project instructions: how to work, what never to do, what "done" means |
| [templates/agents/](templates/agents) | Four subagents with least-privilege tools: `planner`, `implementer`, `test-writer`, `reviewer` |
| [templates/settings.json](templates/settings.json) | Permissions (no reading secrets, no unattended `git push`) and hooks (lint on edit, tests + scan on stop) |
| [../tools/check_agents.py](../tools/check_agents.py) | Lints agent definitions: frontmatter, naming, known tools, read-only roles stay read-only |
| [../tools/confidential_scan.py](../tools/confidential_scan.py) | Pre-publish scan for tokens, keys, private IPs, real emails, passwords and private terms |

## Guardrails that make it safe for client work

- **Least privilege by role.** Planner and reviewer can only read. A test enforces it, so nobody can quietly give
  the reviewer write access.
- **Humans approve the two decisions that matter:** the plan, and the push.
- **Secrets are out of reach.** `.env`, keys and certificates are denied in settings, not just "please don't".
- **Confidentiality is checked by a machine, not by memory.** `confidential_scan.py` combines published generic
  patterns with a private list of client and project names kept in a git-ignored `.confidential-terms` file. The list
  never enters the repo; the scan runs on every push in CI, and locally before publishing.
- **Contract-first, test-first.** The instructions require schema → sample → code → test, and "done" means
  `ruff` and `pytest` pass.

```bash
python tools/check_agents.py ai-dev-workflow/templates/agents
python tools/confidential_scan.py
```
