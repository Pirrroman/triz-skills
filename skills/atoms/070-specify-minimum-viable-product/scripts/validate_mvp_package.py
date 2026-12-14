#!/usr/bin/env python3
"""Validate a structured ATOM-070 package.

This validator checks contractual completeness and cross-field invariants.
It does not assess whether the product hypothesis is substantively true.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


SCOPE_CLASSES = {
    "critical_for_hypothesis",
    "enabling",
    "mandatory_constraint",
    "measurement_observability",
}
REQUIREMENT_TYPES = {
    "functional",
    "nonfunctional",
    "data",
    "integration",
    "observability",
    "constraint",
}
EXECUTION_STATUSES = {
    "qualifying",
    "drafting_transfer_contract",
    "formulating_hypothesis",
    "minimizing_scope",
    "designing_concept",
    "drafting_requirements",
    "validating",
    "pending_human_approval",
    "complete",
    "blocked",
    "routed",
}
APPROVAL_STATUSES = {
    "ready_to_transfer",
    "ready_with_conditions",
    "rework",
}


class Validation:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warning(self, message: str) -> None:
        self.warnings.append(message)


def normalize_artifact_id(value: Any) -> str:
    return str(value or "").strip().upper().replace("АРТ", "ART")


def require_dict(parent: dict[str, Any], key: str, path: str, result: Validation) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        result.error(f"{path}.{key}: expected object")
        return {}
    return value


def require_list(parent: dict[str, Any], key: str, path: str, result: Validation) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        result.error(f"{path}.{key}: expected array")
        return []
    return value


def require_text(parent: dict[str, Any], key: str, path: str, result: Validation) -> str:
    value = parent.get(key)
    if not isinstance(value, str) or not value.strip():
        result.error(f"{path}.{key}: non-empty text required")
        return ""
    return value.strip()


def check_artifact_ref(
    parent: dict[str, Any],
    key: str,
    expected_id: str | None,
    path: str,
    result: Validation,
) -> None:
    ref = require_dict(parent, key, path, result)
    artifact_id = normalize_artifact_id(ref.get("id"))
    if expected_id and artifact_id != expected_id:
        result.error(f"{path}.{key}.id: expected {expected_id}, got {artifact_id or 'empty'}")
    elif not artifact_id:
        result.error(f"{path}.{key}.id: artifact id required")
    require_text(ref, "version", f"{path}.{key}", result)


def validate_art_258(data: dict[str, Any], result: Validation) -> None:
    path = "art_258"
    check_artifact_ref(data, "recommendation_ref", "ART-257", path, result)
    check_artifact_ref(data, "evidence_map_ref", "ART-254", path, result)
    check_artifact_ref(data, "solution_ref", None, path, result)
    for key in (
        "recipient",
        "transfer_goal",
        "key_uncertainty",
        "detail_depth",
        "approver",
        "snapshot_date",
    ):
        require_text(data, key, path, result)
    mode = require_text(data, "mode", path, result)
    if mode and mode not in {"minimum_product", "minimum_feasibility_demonstrator"}:
        result.error(f"{path}.mode: unsupported value {mode!r}")
    require_list(data, "required_constraints", path, result)
    require_list(data, "minimization_rules", path, result)


def validate_art_259(data: dict[str, Any], result: Validation) -> None:
    path = "art_259"
    hypothesis = require_dict(data, "hypothesis", path, result)
    for key in ("target_user", "context", "minimum_mechanism", "expected_result"):
        require_text(hypothesis, key, f"{path}.hypothesis", result)

    measurement = require_dict(hypothesis, "measurement", f"{path}.hypothesis", result)
    for key in ("metric", "source", "segment", "time_window"):
        require_text(measurement, key, f"{path}.hypothesis.measurement", result)
    decision_rule = require_dict(
        measurement, "decision_rule", f"{path}.hypothesis.measurement", result
    )
    for key in ("confirmed", "not_confirmed", "insufficient_data"):
        require_text(
            decision_rule,
            key,
            f"{path}.hypothesis.measurement.decision_rule",
            result,
        )

    flow = require_list(data, "minimum_flow", path, result)
    if len(flow) < 2:
        result.error(f"{path}.minimum_flow: at least two ordered steps required")

    scope_items = require_list(data, "scope_items", path, result)
    if not scope_items:
        result.error(f"{path}.scope_items: at least one included element required")
    seen_ids: set[str] = set()
    seen_classes: set[str] = set()
    for index, item in enumerate(scope_items):
        item_path = f"{path}.scope_items[{index}]"
        if not isinstance(item, dict):
            result.error(f"{item_path}: expected object")
            continue
        item_id = require_text(item, "id", item_path, result)
        if item_id in seen_ids:
            result.error(f"{item_path}.id: duplicate {item_id!r}")
        seen_ids.add(item_id)
        require_text(item, "name", item_path, result)
        item_class = require_text(item, "class", item_path, result)
        if item_class not in SCOPE_CLASSES:
            result.error(f"{item_path}.class: unsupported value {item_class!r}")
        else:
            seen_classes.add(item_class)
        basis_refs = require_list(item, "basis_refs", item_path, result)
        if not basis_refs:
            result.error(f"{item_path}.basis_refs: at least one basis required")
        require_list(item, "dependencies", item_path, result)

    if "critical_for_hypothesis" not in seen_classes:
        result.error(f"{path}.scope_items: missing critical_for_hypothesis element")
    if "measurement_observability" not in seen_classes:
        result.error(f"{path}.scope_items: missing measurement_observability element")

    excluded = require_list(data, "excluded_scope", path, result)
    if not excluded:
        result.warning(f"{path}.excluded_scope: empty; confirm that exclusions were considered")
    for index, item in enumerate(excluded):
        item_path = f"{path}.excluded_scope[{index}]"
        if not isinstance(item, dict):
            result.error(f"{item_path}: expected object")
            continue
        require_text(item, "name", item_path, result)
        require_text(item, "reason", item_path, result)


def validate_art_260(data: dict[str, Any], result: Validation) -> None:
    path = "art_260"
    require_text(data, "system_boundary", path, result)
    for key in (
        "actors",
        "components",
        "interfaces",
        "integrations",
        "data",
        "states_events",
        "nonfunctional_minimums",
        "observability",
        "approved_decisions",
        "open_engineering_decisions",
        "risks",
    ):
        require_list(data, key, path, result)
    if not data.get("components"):
        result.error(f"{path}.components: at least one logical component required")
    if not data.get("observability"):
        result.error(f"{path}.observability: measurement support required")


def validate_art_261(data: dict[str, Any], result: Validation) -> None:
    path = "art_261"
    for key in ("goal", "hypothesis_ref", "change_rule"):
        require_text(data, key, path, result)
    for key in (
        "boundaries",
        "non_goals",
        "minimum_scenarios",
        "critical_edge_cases",
        "dependencies",
        "open_engineering_decisions",
        "excluded_scope",
    ):
        require_list(data, key, path, result)

    for forbidden in ("timeline", "roadmap", "sprints", "budget", "stage_owners"):
        if forbidden in data:
            result.error(f"{path}.{forbidden}: belongs to ATOM-071, not ATOM-070")

    requirements = require_list(data, "requirements", path, result)
    if not requirements:
        result.error(f"{path}.requirements: at least one requirement required")
    seen_ids: set[str] = set()
    observed_types: set[str] = set()
    for index, requirement in enumerate(requirements):
        req_path = f"{path}.requirements[{index}]"
        if not isinstance(requirement, dict):
            result.error(f"{req_path}: expected object")
            continue
        req_id = require_text(requirement, "id", req_path, result)
        if req_id in seen_ids:
            result.error(f"{req_path}.id: duplicate {req_id!r}")
        seen_ids.add(req_id)
        req_type = require_text(requirement, "type", req_path, result)
        if req_type not in REQUIREMENT_TYPES:
            result.error(f"{req_path}.type: unsupported value {req_type!r}")
        else:
            observed_types.add(req_type)
        require_text(requirement, "statement", req_path, result)
        source_refs = require_list(requirement, "source_refs", req_path, result)
        if not source_refs:
            result.error(f"{req_path}.source_refs: at least one source or explicit decision required")
        require_text(requirement, "acceptance_criterion", req_path, result)

    if not ({"observability", "data"} & observed_types):
        result.warning(
            f"{path}.requirements: no data/observability requirement; verify hypothesis measurability"
        )


def validate_art_262(
    value: Any,
    execution_status: str,
    result: Validation,
) -> None:
    path = "art_262"
    if value is None:
        if execution_status == "complete":
            result.error(f"{path}: required when execution_status is complete")
        else:
            result.warning(f"{path}: absent until actual human decision")
        return
    if not isinstance(value, dict):
        result.error(f"{path}: expected object or null")
        return

    approval_status = require_text(value, "status", path, result)
    if approval_status and approval_status not in APPROVAL_STATUSES:
        result.error(f"{path}.status: unsupported value {approval_status!r}")
    require_text(value, "human_approver", path, result)
    require_text(value, "approver_role", path, result)
    require_text(value, "review_date", path, result)
    require_text(value, "substantial_change_rule", path, result)
    require_list(value, "conditions", path, result)
    require_list(value, "open_engineering_decisions", path, result)
    require_list(value, "residual_risks", path, result)
    versions = require_dict(value, "approved_versions", path, result)
    for key in ("art_258", "art_259", "art_260", "art_261"):
        require_text(versions, key, f"{path}.approved_versions", result)

    if execution_status == "complete" and approval_status == "rework":
        result.error(f"{path}.status: rework cannot be paired with execution_status complete")


def validate(payload: Any) -> Validation:
    result = Validation()
    if not isinstance(payload, dict):
        result.error("root: expected object")
        return result

    execution_status = require_text(payload, "execution_status", "root", result)
    if execution_status and execution_status not in EXECUTION_STATUSES:
        result.error(f"root.execution_status: unsupported value {execution_status!r}")

    art_258 = require_dict(payload, "art_258", "root", result)
    art_259 = require_dict(payload, "art_259", "root", result)
    art_260 = require_dict(payload, "art_260", "root", result)
    art_261 = require_dict(payload, "art_261", "root", result)

    validate_art_258(art_258, result)
    validate_art_259(art_259, result)
    validate_art_260(art_260, result)
    validate_art_261(art_261, result)
    validate_art_262(payload.get("art_262"), execution_status, result)
    return result


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: validate_mvp_package.py <package.json>", file=sys.stderr)
        return 2

    path = Path(sys.argv[1])
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 2

    result = validate(payload)
    for warning in result.warnings:
        print(f"WARNING: {warning}")
    for error in result.errors:
        print(f"ERROR: {error}")

    if result.errors:
        print(f"FAIL: {len(result.errors)} error(s), {len(result.warnings)} warning(s)")
        return 1
    print(f"PASS: contract valid, {len(result.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
