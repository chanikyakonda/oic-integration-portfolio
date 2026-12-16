import json
from pathlib import Path

import pytest

from tools.check_agents import check_dir, check_file
from tools.confidential_scan import scan_repo, scan_text

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "ai-dev-workflow/templates/agents"


def test_shipped_agents_pass_lint():
    results = check_dir(AGENTS)
    assert set(results) == {"planner.md", "implementer.md", "test-writer.md", "reviewer.md"}
    assert all(errors == [] for errors in results.values()), results


def _agent(tmp_path, name, body):
    path = tmp_path / f"{name}.md"
    path.write_text(body)
    return path


def test_read_only_role_cannot_have_write_tools(tmp_path):
    path = _agent(tmp_path, "reviewer", "---\nname: reviewer\ndescription: x\ntools: Read, Edit\n---\nReview.\n")
    assert any("read-only role" in e for e in check_file(path))


@pytest.mark.parametrize(
    "body,message",
    [
        ("no frontmatter", "missing frontmatter"),
        ("---\nname: other\ndescription: x\ntools: Read\n---\nx\n", "does not match file name"),
        ("---\nname: helper\ndescription: x\ntools: Read, Teleport\n---\nx\n", "unknown tools"),
        ("---\nname: helper\ntools: Read\n---\nx\n", "missing 'description'"),
        ("---\nname: helper\ndescription: x\ntools: Read\n---\n\n", "no instructions"),
    ],
)
def test_agent_lint_rules(tmp_path, body, message):
    assert any(message in e for e in check_file(_agent(tmp_path, "helper", body)))


def test_settings_deny_secrets_and_unattended_push():
    deny = json.loads((ROOT / "ai-dev-workflow/templates/settings.json").read_text())["permissions"]["deny"]
    assert "Read(./.env)" in deny
    assert any(rule.startswith("Bash(git push") for rule in deny)


@pytest.mark.parametrize(
    "line,label",
    [
        ("token = " + "gh" + "p_" + "a" * 36, "GitHub token"),
        ("key: " + "AK" + "IA" + "A" * 16, "AWS access key"),
        ("-----BEGIN " + "RSA PRIVATE KEY-----", "Private key"),
        ("host: " + "10." + "20.30.40", "Private IP address"),
        ("contact: jane.doe@" + "realcorp.com", "Non-example email"),
        ("pass" + "word = 'hunter22'", "Hard-coded password"),
    ],
)
def test_generic_patterns_detected(line, label):
    assert [f[1] for f in scan_text(line, [])] == [label]


def test_example_domains_and_public_ips_are_allowed():
    assert scan_text("support@example.com via 8.8.8.8 and https://example.org", []) == []


def test_private_terms_match_whole_words_case_insensitively():
    findings = scan_text("Built for ACME logistics\nacmeville is fine", ["Acme"])
    assert findings == [(1, "Private term")]


def test_repository_is_clean_of_generic_findings():
    assert scan_repo(ROOT, terms=[]) == []
