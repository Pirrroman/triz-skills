#!/usr/bin/env python3
"""Validate the machine-readable package for ATOM-050 / TRIZ STC operator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


BASE_BRANCH_TYPES = (
    "size_to_zero",
    "size_to_infinity",
    "time_to_zero",
    "time_to_infinity",
    "cost_to_zero",
    "cost_to_infinity",
)

SOURCE_ROUTES = {
    "direct_qualified",
    "from_initial_hypothesis",
    "from_existing_idea",
    "from_042",
    "from_043",
    "from_044",
    "from_045",
    "from_046",
    "from_047",
    "from_048",
    "from_049",
}

COVERAGE_STATUSES = {
    "not_run",
    "checked_no_result",
    "checked_with_result",
    "blocked",
    "not_applicable_with_reason",
}

RESULT_STATUSES = {
    "provocation_only",
    "reframing",
    "mechanism_direction",
    "concrete_mechanism",
    "needs_check",
    "new_contradiction",
}

FORBIDDEN_RANKING_KEYS = {
    "score",
    "scores",
    "rank",
    "ranking",
    "rating",
    "priority",
    "winner",
    "best_idea",
}


def is_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and len(value) > 0


def walk_forbidden_keys(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in FORBIDDEN_RANKING_KEYS:
                errors.append(f"{path}.{key}: ranking/selection fields are forbidden in ATOM-050")
            walk_forbidden_keys(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            walk_forbidden_keys(child, f"{path}[{index}]", errors)


def validate_package(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ["root: expected a JSON object"], warnings

    if data.get("atom_id") != "050":
        errors.append("atom_id: expected '050'")
    if data.get("schema_version") != "0.1":
        errors.append("schema_version: expected '0.1'")
    if data.get("execution_context") not in {"system_project", "ad_hoc"}:
        errors.append("execution_context: expected 'system_project' or 'ad_hoc'")
    if data.get("source_route") not in SOURCE_ROUTES:
        errors.append("source_route: unsupported or missing route")
    if not is_nonempty_text(data.get("desired_improvement")):
        errors.append("desired_improvement: non-empty text is required")

    focus = data.get("focus")
    if not isinstance(focus, dict):
        errors.append("focus: object is required")
    else:
        if not is_nonempty_text(focus.get("type")):
            errors.append("focus.type: non-empty text is required")
        if not is_nonempty_text(focus.get("name")):
            errors.append("focus.name: non-empty text is required")
        if not is_nonempty_text(focus.get("scope")):
            warnings.append("focus.scope: describe the boundary of the focus")

    axes = data.get("axes")
    if not isinstance(axes, dict):
        errors.append("axes: object with size, time and cost is required")
        axes = {}
    for axis_name in ("size", "time", "cost"):
        axis = axes.get(axis_name)
        if not isinstance(axis, dict):
            errors.append(f"axes.{axis_name}: object is required")
            continue
        if not is_nonempty_text(axis.get("definition")):
            errors.append(f"axes.{axis_name}.definition: non-empty stable meaning is required")
        if not is_nonempty_text(axis.get("scope")):
            warnings.append(f"axes.{axis_name}.scope: describe where the axis applies")
        if axis.get("human_status") not in {"pending", "confirmed", "corrected", "rejected", "not_required"}:
            warnings.append(f"axes.{axis_name}.human_status: use an explicit human status")
    cost_axis = axes.get("cost")
    if isinstance(cost_axis, dict) and not is_nonempty_list(cost_axis.get("excluded_meanings")):
        warnings.append("axes.cost.excluded_meanings: explicitly separate cost from value, price, profit and full economics")

    branches = data.get("branches")
    if not isinstance(branches, list):
        errors.append("branches: array is required")
        branches = []

    branch_by_id: dict[str, dict[str, Any]] = {}
    base_type_counts = {branch_type: 0 for branch_type in BASE_BRANCH_TYPES}
    combinations: list[tuple[int, dict[str, Any]]] = []
    referenced_idea_ids: set[str] = set()

    required_branch_lists = (
        "boundary_changes",
        "impossible",
        "unnecessary",
        "dominant",
        "removed_constraints",
        "new_constraints",
        "broken_assumptions",
        "emerging_resources",
        "lost_resources",
        "new_contradictions",
        "mode_shifts",
        "transferable_principles",
        "back_translation",
        "idea_ids",
        "unknowns",
        "evidence_requirements",
        "routes",
    )

    for index, branch in enumerate(branches):
        path = f"branches[{index}]"
        if not isinstance(branch, dict):
            errors.append(f"{path}: expected object")
            continue
        branch_id = branch.get("branch_id")
        if not is_nonempty_text(branch_id):
            errors.append(f"{path}.branch_id: non-empty text is required")
            branch_id = f"<invalid-{index}>"
        elif branch_id in branch_by_id:
            errors.append(f"{path}.branch_id: duplicate '{branch_id}'")
        branch_by_id[str(branch_id)] = branch

        branch_type = branch.get("branch_type")
        if branch_type in BASE_BRANCH_TYPES:
            base_type_counts[str(branch_type)] += 1
        elif branch_type == "combination":
            combinations.append((index, branch))
        else:
            errors.append(f"{path}.branch_type: unsupported type '{branch_type}'")

        coverage_status = branch.get("coverage_status")
        if coverage_status not in COVERAGE_STATUSES:
            errors.append(f"{path}.coverage_status: unsupported or missing status")
        if coverage_status in {"blocked", "not_applicable_with_reason"} and not is_nonempty_text(branch.get("coverage_reason")):
            errors.append(f"{path}.coverage_reason: reason is required for {coverage_status}")
        if coverage_status in {"checked_no_result", "checked_with_result"} and not is_nonempty_text(branch.get("extreme_provocation")):
            errors.append(f"{path}.extreme_provocation: required for a checked branch")

        result_status = branch.get("branch_result_status")
        if result_status not in RESULT_STATUSES:
            errors.append(f"{path}.branch_result_status: unsupported or missing result")

        for field in required_branch_lists:
            if not isinstance(branch.get(field), list):
                errors.append(f"{path}.{field}: array is required")

        idea_ids = branch.get("idea_ids") if isinstance(branch.get("idea_ids"), list) else []
        for idea_id in idea_ids:
            if not is_nonempty_text(idea_id):
                errors.append(f"{path}.idea_ids: every idea id must be non-empty text")
            else:
                referenced_idea_ids.add(idea_id)

        if result_status == "concrete_mechanism":
            if not is_nonempty_list(branch.get("back_translation")):
                errors.append(f"{path}.back_translation: concrete mechanism requires a real-world translation")
            if not idea_ids:
                errors.append(f"{path}.idea_ids: concrete mechanism requires an ART-137 idea")
        elif idea_ids:
            warnings.append(f"{path}.idea_ids: idea ids normally belong only to concrete_mechanism")

    for branch_type, count in base_type_counts.items():
        if count != 1:
            errors.append(f"branches: expected exactly one '{branch_type}', found {count}")

    base_pass_complete = data.get("base_pass_complete")
    if not isinstance(base_pass_complete, bool):
        errors.append("base_pass_complete: boolean is required")
    if combinations and base_pass_complete is not True:
        errors.append("branches: combinations require base_pass_complete=true")

    if base_pass_complete is True:
        for branch_type in BASE_BRANCH_TYPES:
            matching = [b for b in branch_by_id.values() if b.get("branch_type") == branch_type]
            if matching and matching[0].get("coverage_status") in {"not_run", "blocked"}:
                errors.append(f"base_pass_complete: '{branch_type}' is not complete")

    for index, branch in combinations:
        path = f"branches[{index}]"
        parents = branch.get("parent_branch_ids")
        if not isinstance(parents, list) or len(set(parents)) < 2:
            errors.append(f"{path}.parent_branch_ids: combination requires at least two unique parents")
            continue
        for parent in parents:
            parent_branch = branch_by_id.get(parent)
            if parent_branch is None:
                errors.append(f"{path}.parent_branch_ids: unknown parent '{parent}'")
            elif parent_branch.get("branch_type") not in BASE_BRANCH_TYPES:
                warnings.append(f"{path}.parent_branch_ids: parent '{parent}' is not a base branch")

    ideas = data.get("ideas")
    if not isinstance(ideas, list):
        errors.append("ideas: array is required")
        ideas = []
    idea_by_id: dict[str, dict[str, Any]] = {}
    for index, idea in enumerate(ideas):
        path = f"ideas[{index}]"
        if not isinstance(idea, dict):
            errors.append(f"{path}: expected object")
            continue
        idea_id = idea.get("idea_id")
        if not is_nonempty_text(idea_id):
            errors.append(f"{path}.idea_id: non-empty text is required")
            continue
        if idea_id in idea_by_id:
            errors.append(f"{path}.idea_id: duplicate '{idea_id}'")
        idea_by_id[idea_id] = idea
        source_branch_ids = idea.get("source_branch_ids")
        if not is_nonempty_list(source_branch_ids):
            errors.append(f"{path}.source_branch_ids: at least one source branch is required")
        else:
            for branch_id in source_branch_ids:
                if branch_id not in branch_by_id:
                    errors.append(f"{path}.source_branch_ids: unknown branch '{branch_id}'")
        if not is_nonempty_text(idea.get("mechanism")):
            errors.append(f"{path}.mechanism: concrete mechanism is required")
        if not is_nonempty_list(idea.get("real_conditions")):
            errors.append(f"{path}.real_conditions: at least one real condition is required")
        if idea.get("evidence_status") not in {"hypothesis", "partially_supported", "supported", "refuted", "unknown"}:
            warnings.append(f"{path}.evidence_status: use an explicit evidence status")

    for idea_id in referenced_idea_ids:
        if idea_id not in idea_by_id:
            errors.append(f"ideas: branch references missing idea '{idea_id}'")
    for idea_id in idea_by_id:
        if idea_id not in referenced_idea_ids:
            warnings.append(f"ideas: '{idea_id}' is not referenced from any branch")

    human_validation = data.get("human_validation")
    if not isinstance(human_validation, dict):
        errors.append("human_validation: object is required")
    elif human_validation.get("status") not in {"pending", "partial", "confirmed", "corrected", "rejected", "not_required"}:
        errors.append("human_validation.status: unsupported or missing status")

    if not isinstance(data.get("routes"), list):
        errors.append("routes: array is required")
    if not is_nonempty_text(data.get("stopping_reason")):
        warnings.append("stopping_reason: explain why ATOM-050 stopped")
    if not is_nonempty_text(data.get("result_boundary")):
        errors.append("result_boundary: explicit non-proof boundary is required")

    walk_forbidden_keys(data, "root", errors)
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to the ATOM-050 JSON package")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    args = parser.parse_args()

    try:
        with args.package.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
        return 2

    errors, warnings = validate_package(data)
    for message in errors:
        print(f"ERROR: {message}")
    for message in warnings:
        print(f"WARNING: {message}")

    if errors or (args.strict and warnings):
        print(f"FAIL: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
