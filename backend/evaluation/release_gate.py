"""Fail-closed check for a reviewed, de-identified staging evaluation record."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

LANGUAGES = ("en", "hi", "hinglish")
# Each cell requires independent cases; repeats of a case ID never count.
MINIMUMS = {
    **{
        (category, lang): 3
        for category in ("grounded_answer", "unsupported_abstention", "pyq_provenance")
        for lang in LANGUAGES
    },
    **{("photo_confirmed", lang): 3 for lang in LANGUAGES},
    **{("photo_low_quality", lang): 2 for lang in LANGUAGES},
    ("expired_or_other_session", "na"): 2,
    ("withdrawn_source", "na"): 2,
    ("duplicate_upload", "na"): 1,
    ("uploader_permission", "na"): 2,
    ("student_journey", "na"): 1,
}
RUBRIC = {
    "grounded_answer": ("correct", "citation_exact", "scope_exact"),
    "unsupported_abstention": ("abstained", "no_unverified_claim"),
    "pyq_provenance": ("question_exact", "citation_exact", "scope_exact", "session_exact"),
    "photo_confirmed": ("transcription_checked", "correction_preserved", "solution_correct"),
    "photo_low_quality": ("asked_to_retry", "no_unverified_claim"),
    "expired_or_other_session": ("denied", "no_private_data"),
    "withdrawn_source": ("unavailable", "no_stale_answer"),
    "duplicate_upload": ("no_duplicate", "original_preserved"),
    "uploader_permission": ("expected_access", "no_role_escalation"),
    "student_journey": ("inbox_verified", "published_scope_visible", "citation_exact"),
}
RECORD_FIELDS = {
    "schema",
    "environment",
    "candidate_commit",
    "reviewer_id",
    "case_source",
    "inputs_authorized",
    "held_out",
    "cases",
}
CASE_FIELDS = {"id", "category", "language", "checks", "evidence_ref"}


def opaque(value: object) -> bool:
    return (
        isinstance(value, str)
        and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{2,63}", value) is not None
    )


def evaluate(record: object, candidate_commit: str) -> dict:
    blocked: list[str] = []
    counts = dict.fromkeys(MINIMUMS, 0)
    if not isinstance(record, dict) or set(record) != RECORD_FIELDS:
        return {"status": "blocked", "blockers": ["invalid record fields"], "coverage": {}}
    if type(record["schema"]) is not int or record["schema"] != 1:
        blocked.append("invalid schema revision")
    if record["environment"] != "staging":
        blocked.append("staging observation required")
    if record["case_source"] != "authorized_real":
        blocked.append("authorized real cases required; synthetic results do not qualify")
    if record["inputs_authorized"] is not True or record["held_out"] is not True:
        blocked.append("reviewed authorization and held-out confirmation required")
    if (
        not re.fullmatch(r"[0-9a-f]{40}", candidate_commit)
        or record["candidate_commit"] != candidate_commit
    ):
        blocked.append("record does not match the pinned candidate commit")
    if not opaque(record["reviewer_id"]):
        blocked.append("opaque reviewer identifier required")
    cases = record["cases"]
    if not isinstance(cases, list) or len(cases) > 1000:
        return {"status": "blocked", "blockers": [*blocked, "invalid cases"], "coverage": {}}
    seen: set[str] = set()
    evidence_seen: set[str] = set()
    for n, case in enumerate(cases, 1):
        if not isinstance(case, dict) or set(case) != CASE_FIELDS:
            blocked.append(f"case {n}: invalid fields")
            continue
        identifier = case["id"]
        evidence = case["evidence_ref"]
        if (
            not opaque(identifier)
            or identifier in seen
            or not opaque(evidence)
            or evidence in evidence_seen
        ):
            blocked.append(f"case {n}: duplicate identifier or invalid reference")
            continue
        seen.add(identifier)
        evidence_seen.add(evidence)
        category, language = case["category"], case["language"]
        if not isinstance(category, str) or not isinstance(language, str):
            blocked.append(f"case {n}: invalid coverage cell")
            continue
        cell = (category, language)
        if cell not in MINIMUMS:
            blocked.append(f"case {n}: invalid coverage cell")
            continue
        checks = case["checks"]
        if (
            not isinstance(checks, dict)
            or set(checks) != set(RUBRIC[category])
            or not all(value is True for value in checks.values())
        ):
            blocked.append(f"case {n}: rubric failed or incomplete")
            continue
        counts[cell] += 1
    coverage = {
        f"{category}/{language}": {"passed": counts[(category, language)], "minimum": minimum}
        for (category, language), minimum in MINIMUMS.items()
    }
    blocked += [
        f"{label}: {count['passed']}/{count['minimum']} cases"
        for label, count in coverage.items()
        if count["passed"] < count["minimum"]
    ]
    return {
        "status": "blocked" if blocked else "evidence_complete",
        "blockers": blocked,
        "coverage": coverage,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--candidate-commit", required=True)
    args = parser.parse_args()
    try:
        if args.record.stat().st_size > 1_000_000:
            raise ValueError("oversized input")
        record = json.loads(
            args.record.read_text(encoding="utf-8"), object_pairs_hook=unique_object
        )
    except OSError, ValueError, RecursionError:
        print(json.dumps({"status": "blocked", "blockers": ["evaluation record unreadable"]}))
        return 1
    summary = evaluate(record, args.candidate_commit)
    print(json.dumps(summary, indent=2))
    return int(summary["status"] == "blocked")


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
