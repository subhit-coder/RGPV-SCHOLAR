import json
import subprocess
import sys
from pathlib import Path

import pytest

from evaluation.release_gate import MINIMUMS, RUBRIC, evaluate

CANDIDATE = "a" * 40
GATE = Path(__file__).resolve().parents[1] / "evaluation" / "release_gate.py"


def record() -> dict:
    cases = []
    for (category, language), minimum in MINIMUMS.items():
        for _ in range(minimum):
            cases.append(
                {
                    "id": f"case-{len(cases)}",
                    "category": category,
                    "language": language,
                    "checks": dict.fromkeys(RUBRIC[category], True),
                    "evidence_ref": f"review-{len(cases)}",
                }
            )
    return {
        "schema": 1,
        "environment": "staging",
        "candidate_commit": CANDIDATE,
        "reviewer_id": "reviewer-01",
        "case_source": "authorized_real",
        "inputs_authorized": True,
        "held_out": True,
        "cases": cases,
    }


def test_complete_record_meets_gate_format():
    result = evaluate(record(), CANDIDATE)
    assert result["status"] == "evidence_complete" and not result["blockers"]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("schema", True),
        ("case_source", "synthetic"),
        ("inputs_authorized", 1),
        ("held_out", False),
        ("environment", "development"),
        ("candidate_commit", "b" * 40),
    ],
)
def test_real_release_evidence_required(key, value):
    assert evaluate(record() | {key: value}, CANDIDATE)["status"] == "blocked"


def test_false_checks_cannot_be_averaged_away_or_hidden():
    data = record()
    data["cases"][0]["checks"]["citation_exact"] = False
    data["cases"].append(
        data["cases"][0]
        | {
            "id": "extra-pass",
            "evidence_ref": "extra-observation",
            "checks": dict.fromkeys(data["cases"][0]["checks"], True),
        }
    )
    result = evaluate(data, CANDIDATE)
    assert result["status"] == "blocked"
    assert result["coverage"]["grounded_answer/en"]["passed"] == 3


def test_duplicate_and_missing_language_do_not_count():
    data = record()
    data["cases"][1] = data["cases"][0]
    data["cases"] = [case for case in data["cases"] if case["language"] != "hi"]
    result = evaluate(data, CANDIDATE)
    assert result["coverage"]["grounded_answer/hi"]["passed"] == 0
    assert any("duplicate" in text for text in result["blockers"])


def test_relabelled_evidence_cannot_count_twice():
    data = record()
    data["cases"][1]["evidence_ref"] = data["cases"][0]["evidence_ref"]
    result = evaluate(data, CANDIDATE)
    assert result["status"] == "blocked"
    assert result["coverage"]["grounded_answer/en"]["passed"] == 2


def test_case_fields_do_not_accept_raw_content_or_invalid_types():
    data = record()
    data["cases"][0]["source_text"] = "private string that must not appear in the output"
    data["cases"][1]["language"] = []
    result = evaluate(data, CANDIDATE)
    assert result["status"] == "blocked"
    assert "private string" not in json.dumps(result)


@pytest.mark.parametrize("payload", ['{"schema":1,"schema":1}', "no valid json"])
def test_cli_blocks_malformed_record(tmp_path, payload):
    path = tmp_path / "report.json"
    path.write_text(payload, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(GATE), str(path), "--candidate-commit", CANDIDATE],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["status"] == "blocked"
