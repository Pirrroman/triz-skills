#!/usr/bin/env python3
"""Validate a machine-readable ATOM-043 package without external dependencies."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


PACKAGE_STATUSES = {
    "draft_pending_human_validation",
    "validated",
    "returned_to_problem_framing",
}
HUMAN_STATUSES = {
    "candidate",
    "approved_as_guide",
    "corrected",
    "rejected",
    "kept_as_alternative",
}
SYSTEM_LEVELS = {"element", "subsystem", "system", "supersystem", "other"}
BEARERS = {
    "system_itself",
    "affected_object",
    "existing_resource",
    "supersystem",
    "undetermined",
}
GAP_TYPES = {
    "carrier_becomes_unnecessary",
    "harm_disappears",
    "cost_or_delay_disappears",
    "function_self_performs",
    "function_moves_to_existing_element_or_supersystem",
    "contradiction",
    "unknown_resource",
    "unknown_mechanism",
    "unverified_fact",
    "architectural_assumption",
    "boundary",
    "other",
}
GAP_STATUSES = {"open", "routed", "closed", "disputed"}
DISCLAIMER_FRAGMENT = "не является доказательством осуществимости"


def present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def require_fields(obj: Any, fields: list[str], path: str, errors: list[str]) -> None:
    if not isinstance(obj, dict):
        errors.append(f"{path}: expected object")
        return
    for field in fields:
        if field not in obj:
            errors.append(f"{path}.{field}: missing field")


def validate(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot read valid JSON: {exc}"], warnings

    require_fields(
        data,
        [
            "package_version",
            "atom",
            "status",
            "source_task",
            "focus",
            "current_state",
            "ikr_registry",
            "gap_map",
            "human_validation",
            "handoff",
            "disclaimer",
        ],
        "$",
        errors,
    )
    if errors:
        return errors, warnings

    if str(data["atom"]) != "043":
        errors.append("$.atom: must be '043'")
    if data["status"] not in PACKAGE_STATUSES:
        errors.append(f"$.status: unsupported value {data['status']!r}")
    if DISCLAIMER_FRAGMENT not in str(data["disclaimer"]).lower():
        errors.append("$.disclaimer: must state that IKR is not proof of feasibility")

    require_fields(
        data["focus"],
        ["problem_or_function", "beneficiary_or_object", "boundary", "place", "time", "conditions"],
        "$.focus",
        errors,
    )
    require_fields(
        data["current_state"],
        ["carrier_or_mechanism", "burdens", "mandatory_constraints", "architectural_assumptions"],
        "$.current_state",
        errors,
    )

    registry = data["ikr_registry"]
    if not isinstance(registry, list) or not registry:
        errors.append("$.ikr_registry: at least one IKR is required")
        registry = []

    ikr_ids: set[str] = set()
    for index, item in enumerate(registry):
        item_path = f"$.ikr_registry[{index}]"
        require_fields(
            item,
            [
                "id",
                "version",
                "source_refs",
                "focus_problem_or_function",
                "beneficiary_or_object",
                "system_level",
                "useful_result",
                "place",
                "time",
                "conditions",
                "current_carrier_or_mechanism",
                "removable_burdens",
                "formulation",
                "ideal_function_bearer",
                "solution_independence_check",
                "preserved_constraints_refs",
                "removed_architectural_assumptions",
                "unknowns_or_contradictions",
                "relations",
                "human_status",
                "human_reason",
            ],
            item_path,
            errors,
        )
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", ""))
        if not item_id:
            errors.append(f"{item_path}.id: must not be empty")
        elif item_id in ikr_ids:
            errors.append(f"{item_path}.id: duplicate {item_id!r}")
        else:
            ikr_ids.add(item_id)
        if item.get("system_level") not in SYSTEM_LEVELS:
            errors.append(f"{item_path}.system_level: unsupported value")
        if item.get("ideal_function_bearer") not in BEARERS:
            errors.append(f"{item_path}.ideal_function_bearer: unsupported value")
        if item.get("human_status") not in HUMAN_STATUSES:
            errors.append(f"{item_path}.human_status: unsupported value")
        for field in ("beneficiary_or_object", "useful_result", "formulation"):
            if field in item and not present(item[field]):
                errors.append(f"{item_path}.{field}: must not be empty")
        if not present(item.get("preserved_constraints_refs")):
            warnings.append(f"{item_path}.preserved_constraints_refs: empty; confirm explicitly")
        if not present(item.get("unknowns_or_contradictions")):
            warnings.append(f"{item_path}.unknowns_or_contradictions: empty; confirm explicitly")

    gaps = data["gap_map"]
    if not isinstance(gaps, list):
        errors.append("$.gap_map: expected array")
        gaps = []
    if data["status"] == "validated" and not gaps:
        warnings.append("$.gap_map: validated package has no gaps; verify that this is intentional")

    gap_ids: set[str] = set()
    for index, item in enumerate(gaps):
        item_path = f"$.gap_map[{index}]"
        require_fields(
            item,
            [
                "id",
                "version",
                "ikr_id",
                "current_element_function_harm_or_cost",
                "gap_type",
                "description",
                "why_it_blocks",
                "known_resources_hint",
                "linked_refs",
                "search_direction",
                "recommended_atom",
                "blocking_status",
                "evidence_or_unknown_status",
                "human_priority_or_decision",
                "status",
            ],
            item_path,
            errors,
        )
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", ""))
        if not item_id:
            errors.append(f"{item_path}.id: must not be empty")
        elif item_id in gap_ids:
            errors.append(f"{item_path}.id: duplicate {item_id!r}")
        else:
            gap_ids.add(item_id)
        if str(item.get("ikr_id", "")) not in ikr_ids:
            errors.append(f"{item_path}.ikr_id: must reference an IKR in the same package")
        if item.get("gap_type") not in GAP_TYPES:
            errors.append(f"{item_path}.gap_type: unsupported value")
        if item.get("status") not in GAP_STATUSES:
            errors.append(f"{item_path}.status: unsupported value")
        if not present(item.get("search_direction")):
            errors.append(f"{item_path}.search_direction: must not be empty")
        if not present(item.get("recommended_atom")):
            warnings.append(f"{item_path}.recommended_atom: empty; route or mark architectural gap")

    human = data["human_validation"]
    require_fields(human, ["status", "decisions", "unresolved_conflicts"], "$.human_validation", errors)
    if data["status"] == "validated" and isinstance(human, dict):
        if human.get("status") != "completed":
            errors.append("$.human_validation.status: validated package requires 'completed'")
        if not any(item.get("human_status") == "approved_as_guide" for item in registry if isinstance(item, dict)):
            errors.append("$.ikr_registry: validated package requires an approved_as_guide IKR")

    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: validate_ikr_package.py path/to/ikr-package.json", file=sys.stderr)
        return 2

    errors, warnings = validate(Path(sys.argv[1]))
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")

    if errors:
        print(f"INVALID: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"VALID: 0 error(s), {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
