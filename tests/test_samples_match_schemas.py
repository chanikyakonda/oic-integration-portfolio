"""Contract tests: every sample payload must match its published JSON Schema."""
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent

PAIRS = [
    ("salesforce-ebs/samples/opportunity-to-quote-request.json", "schemas/opportunity-to-quote-request.schema.json"),
    ("salesforce-ebs/samples/quote-response.json", "schemas/quote-response.schema.json"),
    ("hcm/samples/new-hire-payload.json", "schemas/new-hire.schema.json"),
    ("edi-x12-erp/samples/850-mapped-sales-order.json", "schemas/edi-850-sales-order.schema.json"),
]
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__"}  # only the repo's own JSON, wherever it runs


@pytest.mark.parametrize("sample,schema", PAIRS)
def test_sample_matches_schema(sample, schema):
    validator = Draft202012Validator(json.loads((ROOT / schema).read_text()), format_checker=FormatChecker())
    errors = list(validator.iter_errors(json.loads((ROOT / sample).read_text())))
    assert not errors, [e.message for e in errors]


@pytest.mark.parametrize("schema", sorted((ROOT / "schemas").glob("*.json")))
def test_schemas_are_valid(schema):
    Draft202012Validator.check_schema(json.loads(schema.read_text()))


REPO_JSON = sorted(p for p in ROOT.rglob("*.json") if not SKIP_DIRS & set(p.relative_to(ROOT).parts))


@pytest.mark.parametrize("path", REPO_JSON)
def test_all_json_parses(path):
    json.loads(path.read_text())
