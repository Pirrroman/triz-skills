#!/usr/bin/env python3
"""Validate the external JSON contract for ATOM-048 separation packages."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


FAMILIES = {"time", "space", "condition", "hierarchy"}
BRANCH_STATUSES = {"applicable", "conditional", "unclear", "not_applicable"}
PACKAGE_STATUSES = {
    "draft_pending_human_validation",
    "validated_for_handoff",
    "negative_complete",
    "blocked_invalid_input",
    "blocked_missing_facts",
}
SOURCE_ROUTES = {"from_042", "from_044", "from_045", "from_047", "direct_qualified"}
EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
EVIDENCE_STATUSES = {"confirmed", "hypothesis", "needs_check"}


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_text(obj: dict[str, Any], key: str, path: str, errors: list[str]) -> None:
    if not nonempty(obj.get(key)):
        errors.append(f"{path}.{key}: требуется непустой текст")


def normalized_refs(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {
        str(item).strip().upper().replace("–", "-").replace("—", "-")
        for item in value
    }


def check_route_inputs(data: dict[str, Any], errors: list[str], warnings: list[str]) -> None:
    refs = normalized_refs(data.get("input_refs"))
    route = data.get("source_route")
    context = data.get("execution_context")
    required_by_route = {
        "from_042": {"АРТ-141"},
        "from_044": {"АРТ-145", "АРТ-146"},
        "from_045": {"АРТ-147", "АРТ-148"},
        "from_047": {"АРТ-153", "АРТ-154"},
    }

    required = {"АРТ-139"} | required_by_route.get(route, set())
    if route == "direct_qualified" and not refs.intersection({"АРТ-001", "АРТ-133", "АРТ-134"}):
        required.add("один из АРТ-001/133/134")
    if context == "system_project":
        required |= {"АРТ-117", "АРТ-119"}

    missing = sorted(item for item in required if item not in refs)
    if context == "system_project" and missing:
        errors.append("input_refs: отсутствуют системные входы: " + ", ".join(missing))
    elif missing:
        warnings.append("input_refs: ad_hoc-пакет не содержит: " + ", ".join(missing))


def check_contradiction(art139: Any, errors: list[str]) -> None:
    if not isinstance(art139, dict):
        errors.append("artifacts.art_139_update: требуется объект")
        return
    path = "artifacts.art_139_update"
    for key in ("contradiction_id", "object_or_zone", "parameter"):
        require_text(art139, key, path, errors)
    for label in ("requirement_a", "requirement_b"):
        requirement = art139.get(label)
        req_path = f"{path}.{label}"
        if not isinstance(requirement, dict):
            errors.append(f"{req_path}: требуется объект")
            continue
        for key in ("state", "conditions", "useful_result_or_prevented_harm"):
            require_text(requirement, key, req_path, errors)


def check_resource(resource: Any, path: str, errors: list[str]) -> None:
    if not isinstance(resource, dict):
        errors.append(f"{path}: ресурс должен быть объектом")
        return
    require_text(resource, "name_or_requirement", path, errors)
    if resource.get("evidence_status") not in EVIDENCE_STATUSES:
        errors.append(f"{path}.evidence_status: допустимо {sorted(EVIDENCE_STATUSES)}")


def check_branches(art155: Any, errors: list[str], warnings: list[str]) -> set[str]:
    if not isinstance(art155, dict):
        errors.append("artifacts.art_155: требуется объект")
        return set()
    branches = art155.get("branches")
    if not isinstance(branches, list):
        errors.append("artifacts.art_155.branches: требуется список")
        return set()

    seen: set[str] = set()
    branch_ids: set[str] = set()
    hierarchy_subtypes: set[str] = set()
    for index, branch in enumerate(branches):
        path = f"artifacts.art_155.branches[{index}]"
        if not isinstance(branch, dict):
            errors.append(f"{path}: ветвь должна быть объектом")
            continue
        family = branch.get("family")
        status = branch.get("status")
        branch_id = branch.get("branch_id")
        if family not in FAMILIES:
            errors.append(f"{path}.family: допустимо {sorted(FAMILIES)}")
        else:
            seen.add(family)
        if status not in BRANCH_STATUSES:
            errors.append(f"{path}.status: допустимо {sorted(BRANCH_STATUSES)}")
        if not nonempty(branch_id):
            errors.append(f"{path}.branch_id: требуется непустой текст")
        else:
            if branch_id in branch_ids:
                errors.append(f"{path}.branch_id: дубликат {branch_id}")
            branch_ids.add(branch_id)
        require_text(branch, "reason", path, errors)

        if family == "hierarchy" and nonempty(branch.get("hierarchy_subtype")):
            hierarchy_subtypes.add(branch["hierarchy_subtype"])

        variants = branch.get("variants", [])
        if not isinstance(variants, list):
            errors.append(f"{path}.variants: требуется список")
            variants = []
        if status in {"applicable", "conditional"} and not variants:
            errors.append(f"{path}.variants: для {status} нужен хотя бы один вариант")
        for variant_index, variant in enumerate(variants):
            vpath = f"{path}.variants[{variant_index}]"
            if not isinstance(variant, dict):
                errors.append(f"{vpath}: вариант должен быть объектом")
                continue
            for key in ("variant_id", "boundary", "state_a", "state_b", "transition_or_coexistence"):
                require_text(variant, key, vpath, errors)
            resources = variant.get("required_resources", [])
            if not isinstance(resources, list):
                errors.append(f"{vpath}.required_resources: требуется список")
            else:
                for resource_index, resource in enumerate(resources):
                    check_resource(resource, f"{vpath}.required_resources[{resource_index}]", errors)

    missing_families = sorted(FAMILIES - seen)
    if missing_families:
        errors.append("artifacts.art_155.branches: не покрыты семейства: " + ", ".join(missing_families))
    missing_hierarchy = {"system_subsystem", "system_supersystem"} - hierarchy_subtypes
    if "hierarchy" in seen and missing_hierarchy:
        errors.append(
            "иерархическое семейство не покрывает подслучаи: "
            + ", ".join(sorted(missing_hierarchy))
        )
    return branch_ids


def check_ideas(ideas: Any, branch_ids: set[str], errors: list[str], warnings: list[str]) -> None:
    if not isinstance(ideas, list):
        errors.append("artifacts.art_137_updates: требуется список")
        return
    for index, idea in enumerate(ideas):
        path = f"artifacts.art_137_updates[{index}]"
        if not isinstance(idea, dict):
            errors.append(f"{path}: идея должна быть объектом")
            continue
        for key in ("idea_id", "mechanism"):
            require_text(idea, key, path, errors)
        refs = idea.get("branch_refs")
        if not isinstance(refs, list) or not refs:
            errors.append(f"{path}.branch_refs: нужна трассировка хотя бы на одну ветвь АРТ-155")
        else:
            unknown = sorted(str(ref) for ref in refs if str(ref) not in branch_ids)
            if unknown:
                errors.append(f"{path}.branch_refs: неизвестные ветви: {', '.join(unknown)}")
        if len(str(idea.get("mechanism", "")).split()) < 4:
            warnings.append(f"{path}.mechanism: проверьте, что это предметный механизм, а не название принципа")


def check_package(art156: Any, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(art156, dict):
        errors.append("artifacts.art_156: требуется объект")
        return
    path = "artifacts.art_156"
    require_text(art156, "summary", path, errors)
    require_text(art156, "disclaimer", path, errors)
    for key in ("unknowns", "next_routes"):
        if not isinstance(art156.get(key), list):
            errors.append(f"{path}.{key}: требуется список")
    human = art156.get("human_validation")
    if not isinstance(human, dict) or not nonempty(human.get("status")):
        errors.append(f"{path}.human_validation.status: требуется статус")
    disclaimer = str(art156.get("disclaimer", "")).lower()
    if not any(word in disclaimer for word in ("не доказы", "not prove", "не подтверж")):
        warnings.append(f"{path}.disclaimer: явно отделите концепцию от доказательства осуществимости")


def validate(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["корень JSON должен быть объектом"], warnings

    if str(data.get("atom_id")) != "048":
        errors.append("atom_id: ожидается '048'")
    if data.get("execution_context") not in EXECUTION_CONTEXTS:
        errors.append(f"execution_context: допустимо {sorted(EXECUTION_CONTEXTS)}")
    if data.get("source_route") not in SOURCE_ROUTES:
        errors.append(f"source_route: допустимо {sorted(SOURCE_ROUTES)}")
    status = data.get("status")
    if status not in PACKAGE_STATUSES:
        errors.append(f"status: допустимо {sorted(PACKAGE_STATUSES)}")

    check_route_inputs(data, errors, warnings)

    if status in {"blocked_invalid_input", "blocked_missing_facts"}:
        require_text(data, "diagnostic", "root", errors)
        routes = data.get("next_routes")
        if not isinstance(routes, list) or not routes:
            errors.append("next_routes: заблокированный пакет должен содержать маршрут")
        return errors, warnings

    artifacts = data.get("artifacts")
    if not isinstance(artifacts, dict):
        errors.append("artifacts: требуется объект")
        return errors, warnings

    check_contradiction(artifacts.get("art_139_update"), errors)
    branch_ids = check_branches(artifacts.get("art_155"), errors, warnings)
    check_ideas(artifacts.get("art_137_updates"), branch_ids, errors, warnings)
    check_package(artifacts.get("art_156"), errors, warnings)

    if status == "negative_complete" and artifacts.get("art_137_updates"):
        warnings.append("negative_complete содержит идеи: проверьте согласованность статуса")
    if status == "validated_for_handoff":
        human = artifacts.get("art_156", {}).get("human_validation", {})
        if human.get("status") not in {"confirmed", "corrected_and_confirmed"}:
            errors.append("validated_for_handoff требует подтверждённую человеческую валидацию")
    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: validate_separation_package.py PATH.json", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read valid JSON: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate(data)
    for message in warnings:
        print(f"WARNING: {message}")
    for message in errors:
        print(f"ERROR: {message}")
    if errors:
        print(f"FAIL: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"PASS: 0 error(s), {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
