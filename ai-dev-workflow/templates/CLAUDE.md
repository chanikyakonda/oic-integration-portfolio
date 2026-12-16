# Project instructions for Claude Code

## What this repo is
Integration reference implementations. Python 3.11, pytest, ruff, JSON Schema. PL/SQL for the database layer.

## How to work here
- Read the module README and its mapping spec before changing code; the spec is the source of truth.
- Contract first: change the JSON Schema, then the sample, then the code. CI validates all three together.
- Every behaviour change ships with a test. Run `ruff check .` and `pytest -q` before saying a task is done.
- Keep functions small and pure; I/O stays in `main()`.

## Never
- Commit secrets, real hostnames, real emails, or anything from a client or employer system.
- Use real company, client, project or person names in samples. Use example.com and invented IDs.
- Push, open PRs or change git config without an explicit "yes" from me.

## Before publishing
Run `python tools/confidential_scan.py`. It must print "Clean."
