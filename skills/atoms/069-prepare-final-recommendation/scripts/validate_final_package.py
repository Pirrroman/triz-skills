#!/usr/bin/env python3
"""Validate structural consistency of a JSON ATOM-069 package.

The validator checks links, versions, required fields, and human approval
metadata. It does not judge the truth or strength of evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


CLAIM_TYPES = {
    "source_fact",
    "qualified_atom_conclusion",
    "synthesis_080",
    "model_result",
    "interpretation_069",
    "human_preference_or_decision",
    "recommendation",
}
CLAIM_STATUSES = {
    "confirmed_for_report",
    "needs_caveat",
    "conflicting",
    "unverified",
    "excluded",
}
APPROVAL_STATUSES = {
    "pending_human_approval",
    "approved",
    "approved_with_changes",
    "not_approved_return_required",
}


def _required(obj: dict[str, Any], keys: list[str], path: str, errors: list[str]) -> None:
    for key in keys:
        if key not in obj or obj[key] in (None, "", []):
            errors.append(f"{path}.{key}: required value is missing")


def _claim_ids(section: Any, path: str, errors: list[str]) -> set[str]:
    if not isinstance(section, dict):
        errors.append(f"{path}: expected object")
        return set()
    value = section.get("material_claim_ids", [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        errors.append(f"{path}.material_claim_ids: expected an array of strings")
        return set()
    return set(value)


def validate_package(package: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(package, dict):
        return ["root: expected object"]

    for key in ("art_253", "art_254", "art_255", "art_256", "art_257"):
        if key not in package:
            errors.append(f"root.{key}: required artifact is missing")
    if errors:
        return errors

    art_253 = package["art_253"]
    art_254 = package["art_254"]
    art_255 = package["art_255"]
    art_256 = package["art_256"]
    art_257 = package["art_257"]

    if not isinstance(art_253, dict):
        errors.append("art_253: expected object")
    else:
        _required(
            art_253,
            [
                "artifact_version",
                "task_id",
                "task_version",
                "object_id",
                "object_version",
                "cutoff_date",
                "decision_question",
                "audience",
                "disclosure_rules",
                "route_manifest_id",
                "human_approver_role",
            ],
            "art_253",
            errors,
        )

    claim_index: dict[str, dict[str, Any]] = {}
    if not isinstance(art_254, list):
        errors.append("art_254: expected an array of claim objects")
    else:
        for index, claim in enumerate(art_254):
            path = f"art_254[{index}]"
            if not isinstance(claim, dict):
                errors.append(f"{path}: expected object")
                continue
            _required(
                claim,
                [
                    "claim_id",
                    "statement",
                    "epistemic_type",
                    "claim_status",
                    "scope",
                    "uncertainty",
                    "cannot_claim",
                ],
                path,
                errors,
            )
            claim_id = claim.get("claim_id")
            if isinstance(claim_id, str):
                if claim_id in claim_index:
                    errors.append(f"{path}.claim_id: duplicate {claim_id}")
                claim_index[claim_id] = claim
            if claim.get("epistemic_type") not in CLAIM_TYPES:
                errors.append(f"{path}.epistemic_type: unsupported value")
            if claim.get("claim_status") not in CLAIM_STATUSES:
                errors.append(f"{path}.claim_status: unsupported value")
            if claim.get("claim_status") not in {"excluded", "unverified"}:
                support = claim.get("supporting_artifacts", [])
                if not isinstance(support, list) or not support:
                    errors.append(f"{path}.supporting_artifacts: support is required for an included claim")

    refs_255 = _claim_ids(art_255, "art_255", errors)
    refs_256 = _claim_ids(art_256, "art_256", errors)
    referenced = refs_255 | refs_256
    missing = sorted(referenced - set(claim_index))
    if missing:
        errors.append("art_255/art_256: claim ids absent from art_254: " + ", ".join(missing))
    excluded_used = sorted(
        claim_id
        for claim_id in referenced
        if claim_id in claim_index and claim_index[claim_id].get("claim_status") == "excluded"
    )
    if excluded_used:
        errors.append("art_255/art_256: excluded claims are referenced: " + ", ".join(excluded_used))

    for name, artifact in (("art_255", art_255), ("art_256", art_256)):
        if isinstance(artifact, dict):
            _required(artifact, ["artifact_version", "object_version", "cutoff_date"], name, errors)
            if isinstance(art_253, dict):
                for field in ("object_version", "cutoff_date"):
                    if artifact.get(field) != art_253.get(field):
                        errors.append(f"{name}.{field}: must match art_253.{field}")

    if not isinstance(art_257, dict):
        errors.append("art_257: expected object")
    else:
        _required(
            art_257,
            [
                "artifact_version",
                "approval_status",
                "art_253_version",
                "art_254_version",
                "art_255_version",
                "art_256_version",
            ],
            "art_257",
            errors,
        )
        status = art_257.get("approval_status")
        if status not in APPROVAL_STATUSES:
            errors.append("art_257.approval_status: unsupported value")
        if status in {"approved", "approved_with_changes", "not_approved_return_required"}:
            _required(art_257, ["human_approver", "human_approver_role", "approval_date"], "art_257", errors)
        if status == "pending_human_approval" and any(
            art_257.get(key) not in (None, "", []) for key in ("human_approver", "approval_date")
        ):
            errors.append("art_257: pending approval must not contain a completed approver/date assertion")

        expected_versions = {
            "art_253_version": art_253.get("artifact_version") if isinstance(art_253, dict) else None,
            "art_254_version": package.get("art_254_version"),
            "art_255_version": art_255.get("artifact_version") if isinstance(art_255, dict) else None,
            "art_256_version": art_256.get("artifact_version") if isinstance(art_256, dict) else None,
        }
        for field, expected in expected_versions.items():
            if expected is not None and art_257.get(field) != expected:
                errors.append(f"art_257.{field}: expected {expected!r}")

    return errors


def _sample(valid: bool = True) -> dict[str, Any]:
    package: dict[str, Any] = {
        "art_254_version": "254-v1",
        "art_253": {
            "artifact_version": "253-v1",
            "task_id": "TASK-1",
            "task_version": "t1",
            "object_id": "OBJ-1",
            "object_version": "o1",
            "cutoff_date": "2026-08-28",
            "decision_question": "Продолжать ли ограниченный пилот?",
            "audience": ["владелец решения"],
            "disclosure_rules": "internal",
            "route_manifest_id": "АРТ-134-v3",
            "human_approver_role": "владелец решения",
        },
        "art_254": [
            {
                "claim_id": "CLM-1",
                "statement": "Пилот допустим только при перечисленных условиях.",
                "epistemic_type": "recommendation",
                "claim_status": "needs_caveat",
                "supporting_artifacts": ["АРТ-197-v2", "АРТ-209-v1"],
                "limiting_artifacts": ["АРТ-224-v1"],
                "scope": "ограниченный пилот",
                "uncertainty": "нет данных полного масштаба",
                "cannot_claim": "готовность к полномасштабному внедрению",
            }
        ],
        "art_255": {
            "artifact_version": "255-v1",
            "object_version": "o1",
            "cutoff_date": "2026-08-28",
            "material_claim_ids": ["CLM-1"],
        },
        "art_256": {
            "artifact_version": "256-v1",
            "object_version": "o1",
            "cutoff_date": "2026-08-28",
            "material_claim_ids": ["CLM-1"],
        },
        "art_257": {
            "artifact_version": "257-draft",
            "approval_status": "pending_human_approval",
            "art_253_version": "253-v1",
            "art_254_version": "254-v1",
            "art_255_version": "255-v1",
            "art_256_version": "256-v1",
        },
    }
    if not valid:
        package["art_255"]["material_claim_ids"] = ["CLM-MISSING"]
        package["art_257"]["human_approver"] = "Synthetic Person"
        package["art_257"]["approval_date"] = "2026-08-28"
    return package


def self_test() -> int:
    valid_errors = validate_package(_sample(True))
    invalid_errors = validate_package(_sample(False))
    expected_invalid_fragments = ("CLM-MISSING", "pending approval")
    if valid_errors:
        print("SELF-TEST FAILED: valid sample produced errors", file=sys.stderr)
        for error in valid_errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    if not all(any(fragment in error for error in invalid_errors) for fragment in expected_invalid_fragments):
        print("SELF-TEST FAILED: invalid sample was not diagnosed as expected", file=sys.stderr)
        for error in invalid_errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print("SELF-TEST PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a JSON ATOM-069 final package")
    parser.add_argument("package", nargs="?", type=Path, help="Path to the JSON package")
    parser.add_argument("--self-test", action="store_true", help="Run embedded positive and negative tests")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if args.package is None:
        parser.error("provide a package path or --self-test")

    try:
        package = json.loads(args.package.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON package: {exc}", file=sys.stderr)
        return 2

    errors = validate_package(package)
    if errors:
        print(f"INVALID: {len(errors)} issue(s)")
        for error in errors:
            print(f"- {error}")
        return 1

    print("VALID: structural consistency checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
