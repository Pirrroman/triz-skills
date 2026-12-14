#!/usr/bin/env python3
"""Validate a machine-readable ATOM-042 package without external dependencies."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


PACKAGE_STATUSES = {
    "draft_pending_human_validation",
    "validated",
    "returned_to_framing",
    "blocked_reference",
    "routed",
}
PACKAGE_VERSIONS = {"0.1", "0.2"}
EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
CONTRADICTION_TYPES = {
    "administrative",
    "technical",
    "physical",
    "not_contradiction",
    "ambiguous",
}
CONTRADICTION_HUMAN_STATUSES = {"not_reviewed", "confirmed", "corrected", "rejected"}
REFERENCE_STATUSES = {"available", "unavailable", "not_required"}
OPERATOR_BRANCHES = {
    "technical_matrix",
    "direct_principle",
    "basic_physical_separation",
    "technical_to_physical",
}
SEPARATION_CLASSES = {"time", "space", "conditions", "part_whole", None, ""}
OPERATOR_HUMAN_STATUSES = {"not_reviewed", "confirmed", "corrected", "rejected"}
IDEA_TYPES = {
    "sketch",
    "principle_of_action",
    "mechanism",
    "concept",
    "variant",
    "modification",
    "other",
}
IDEA_STATUSES = {
    "raw_candidate",
    "normalized",
    "needs_clarification",
    "explicit_conflict",
    "routed_for_validation",
    "routed_to_next_generator",
    "routed_to_058",
}
HUMAN_VALIDATION_STATUSES = {"pending", "completed", "unavailable"}
DISCLAIMER_FRAGMENT = "не являются доказательством осуществимости"
FORBIDDEN_RANKING_KEYS = {"score", "rank", "rating", "priority_score", "quality_score"}


def present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def normalized_refs(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {str(item).strip().upper().replace("ART-", "АРТ-") for item in value}


def require_fields(obj: Any, fields: list[str], path: str, errors: list[str]) -> None:
    if not isinstance(obj, dict):
        errors.append(f"{path}: ожидается объект")
        return
    for field in fields:
        if field not in obj:
            errors.append(f"{path}.{field}: отсутствует поле")


def find_forbidden_ranking_keys(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in FORBIDDEN_RANKING_KEYS:
                errors.append(f"{path}.{key}: скрытый рейтинг запрещён в АТОМЕ-042")
            find_forbidden_ranking_keys(child, f"{path}.{key}", errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            find_forbidden_ranking_keys(child, f"{path}[{index}]", errors)


def validate(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Невозможно прочитать корректный JSON: {exc}"], warnings

    require_fields(
        data,
        [
            "package_version",
            "atom",
            "status",
            "source_task",
            "focus",
            "triz_reference",
            "contradiction_registry",
            "operator_map",
            "idea_registry",
            "human_validation",
            "handoff",
            "disclaimer",
        ],
        "$",
        errors,
    )
    if errors:
        return errors, warnings

    package_version = str(data["package_version"])
    if package_version not in PACKAGE_VERSIONS:
        errors.append(f"$.package_version: неподдерживаемая версия {package_version!r}")
    is_v02 = package_version == "0.2"

    find_forbidden_ranking_keys(data, "$", errors)

    if str(data["atom"]) != "042":
        errors.append("$.atom: должно быть '042'")
    if data["status"] not in PACKAGE_STATUSES:
        errors.append(f"$.status: неподдерживаемое значение {data['status']!r}")
    if DISCLAIMER_FRAGMENT not in str(data["disclaimer"]).lower():
        errors.append("$.disclaimer: должна быть оговорка об отсутствии доказательства осуществимости")

    source_task = data["source_task"]
    if is_v02:
        require_fields(
            source_task,
            ["execution_context", "route_refs", "initial_hypothesis_refs", "missing_contract_items"],
            "$.source_task",
            errors,
        )
        if isinstance(source_task, dict):
            execution_context = source_task.get("execution_context")
            if execution_context not in EXECUTION_CONTEXTS:
                errors.append("$.source_task.execution_context: неподдерживаемое значение")
            route_refs = normalized_refs(source_task.get("route_refs"))
            hypothesis_refs = normalized_refs(source_task.get("initial_hypothesis_refs"))
            missing_items = source_task.get("missing_contract_items")
            if not isinstance(source_task.get("route_refs"), list):
                errors.append("$.source_task.route_refs: ожидается массив")
            if not isinstance(source_task.get("initial_hypothesis_refs"), list):
                errors.append("$.source_task.initial_hypothesis_refs: ожидается массив")
            if not isinstance(missing_items, list):
                errors.append("$.source_task.missing_contract_items: ожидается массив")
                missing_items = []
            if execution_context == "system_project":
                if not route_refs.intersection({"АРТ-001", "АРТ-133", "АРТ-134"}):
                    errors.append("$.source_task.route_refs: нужен АРТ-001 либо АРТ-133/134")
                required_hypotheses = {"АРТ-129", "АРТ-130", "АРТ-131"}
                absent_hypotheses = sorted(required_hypotheses - hypothesis_refs)
                if absent_hypotheses:
                    errors.append(
                        "$.source_task.initial_hypothesis_refs: отсутствуют "
                        + ", ".join(absent_hypotheses)
                    )
                if missing_items:
                    errors.append("$.source_task.missing_contract_items: в system_project должен быть пустым")
            if execution_context == "ad_hoc" and data["status"] == "validated":
                errors.append("$.status: ad_hoc-пакет не может иметь статус validated")
    require_fields(
        data["focus"],
        [
            "system_or_object",
            "boundary",
            "useful_function",
            "desired_change",
            "undesired_effect",
            "causal_status",
            "mandatory_constraints_refs",
            "criteria_refs",
            "source_refs",
        ],
        "$.focus",
        errors,
    )
    if isinstance(data["focus"], dict):
        for field in ("system_or_object", "boundary", "useful_function"):
            if not present(data["focus"].get(field)):
                errors.append(f"$.focus.{field}: обязательное непустое поле")

    reference = data["triz_reference"]
    require_fields(reference, ["status", "version", "path_or_id"], "$.triz_reference", errors)
    if isinstance(reference, dict):
        reference_status = reference.get("status")
        if reference_status not in REFERENCE_STATUSES:
            errors.append("$.triz_reference.status: неподдерживаемое значение")
        if reference_status == "available":
            if not present(reference.get("version")):
                errors.append("$.triz_reference.version: обязательна для доступного справочника")
            if not present(reference.get("path_or_id")):
                errors.append("$.triz_reference.path_or_id: обязателен для доступного справочника")
    else:
        reference_status = None

    contradictions = data["contradiction_registry"]
    if not isinstance(contradictions, list):
        errors.append("$.contradiction_registry: ожидается массив")
        contradictions = []

    contradiction_ids: set[str] = set()
    active_contradictions = 0
    for index, item in enumerate(contradictions):
        item_path = f"$.contradiction_registry[{index}]"
        require_fields(
            item,
            [
                "id",
                "version",
                "source_refs",
                "boundary",
                "useful_function",
                "subject_formulation",
                "type",
                "facts",
                "assumptions",
                "unknowns",
                "constraints_refs",
                "technical",
                "physical",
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
            errors.append(f"{item_path}.id: не должно быть пустым")
        elif item_id in contradiction_ids:
            errors.append(f"{item_path}.id: дубликат {item_id!r}")
        else:
            contradiction_ids.add(item_id)
        contradiction_type = item.get("type")
        if contradiction_type not in CONTRADICTION_TYPES:
            errors.append(f"{item_path}.type: неподдерживаемое значение")
        if item.get("human_status") not in CONTRADICTION_HUMAN_STATUSES:
            errors.append(f"{item_path}.human_status: неподдерживаемое значение")
        for field in ("boundary", "useful_function", "subject_formulation"):
            if not present(item.get(field)):
                errors.append(f"{item_path}.{field}: обязательное непустое поле")

        if contradiction_type in {"technical", "physical"}:
            active_contradictions += 1

        if contradiction_type == "technical":
            technical = item.get("technical")
            require_fields(
                technical,
                [
                    "change",
                    "improving_characteristic",
                    "worsening_characteristic",
                    "direction",
                    "parameter_mappings",
                ],
                f"{item_path}.technical",
                errors,
            )
            if isinstance(technical, dict):
                for field in ("change", "improving_characteristic", "worsening_characteristic", "direction"):
                    if not present(technical.get(field)):
                        errors.append(f"{item_path}.technical.{field}: обязательное непустое поле")
                mappings = technical.get("parameter_mappings", [])
                if not isinstance(mappings, list):
                    errors.append(f"{item_path}.technical.parameter_mappings: ожидается массив")
                    mappings = []
                for map_index, mapping in enumerate(mappings):
                    map_path = f"{item_path}.technical.parameter_mappings[{map_index}]"
                    require_fields(
                        mapping,
                        [
                            "improving_parameter_id",
                            "worsening_parameter_id",
                            "explanation",
                            "confidence",
                            "status",
                        ],
                        map_path,
                        errors,
                    )
                if data["status"] == "validated" and reference_status != "available":
                    errors.append(f"{item_path}: подтверждённая техническая ветка требует доступного справочника")
                if data["status"] == "validated" and not mappings:
                    errors.append(f"{item_path}: подтверждённая техническая ветка требует сопоставления параметров")

        if contradiction_type == "physical":
            physical = item.get("physical")
            require_fields(
                physical,
                [
                    "element_or_zone",
                    "property_or_parameter",
                    "requirement_a",
                    "function_a",
                    "requirement_b",
                    "function_b",
                    "conditions_a",
                    "conditions_b",
                    "time",
                    "space",
                    "scale",
                ],
                f"{item_path}.physical",
                errors,
            )
            if isinstance(physical, dict):
                for field in (
                    "element_or_zone",
                    "property_or_parameter",
                    "requirement_a",
                    "function_a",
                    "requirement_b",
                    "function_b",
                    "conditions_a",
                    "conditions_b",
                ):
                    if not present(physical.get(field)):
                        errors.append(f"{item_path}.physical.{field}: обязательное непустое поле")

    operators = data["operator_map"]
    if not isinstance(operators, list):
        errors.append("$.operator_map: ожидается массив")
        operators = []

    operator_ids: set[str] = set()
    operator_idea_links: dict[str, set[str]] = {}
    for index, item in enumerate(operators):
        item_path = f"$.operator_map[{index}]"
        require_fields(
            item,
            [
                "id",
                "contradiction_id",
                "branch",
                "reference_version",
                "lookup",
                "separation_class",
                "operator_id",
                "operator_name",
                "rationale",
                "subject_interpretation",
                "known_resources",
                "proposed_mechanism",
                "constraints_conflicts",
                "unknowns",
                "human_status",
                "outside_matrix",
                "outside_matrix_reason",
                "idea_ids",
            ],
            item_path,
            errors,
        )
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", ""))
        if not item_id:
            errors.append(f"{item_path}.id: не должно быть пустым")
        elif item_id in operator_ids:
            errors.append(f"{item_path}.id: дубликат {item_id!r}")
        else:
            operator_ids.add(item_id)
        if str(item.get("contradiction_id", "")) not in contradiction_ids:
            errors.append(f"{item_path}.contradiction_id: нет ссылки на АРТ-139 этого пакета")
        branch = item.get("branch")
        if branch not in OPERATOR_BRANCHES:
            errors.append(f"{item_path}.branch: неподдерживаемое значение")
        if item.get("human_status") not in OPERATOR_HUMAN_STATUSES:
            errors.append(f"{item_path}.human_status: неподдерживаемое значение")
        for field in ("operator_name", "rationale", "subject_interpretation", "proposed_mechanism"):
            if not present(item.get(field)):
                errors.append(f"{item_path}.{field}: обязательное непустое поле")

        if branch in {"technical_matrix", "direct_principle"}:
            if reference_status != "available":
                errors.append(f"{item_path}: справочная ветка требует доступного справочника")
            if not present(item.get("reference_version")):
                errors.append(f"{item_path}.reference_version: обязательна для справочной ветки")
        if branch == "technical_matrix":
            lookup = item.get("lookup")
            require_fields(
                lookup,
                [
                    "improving_parameter_id",
                    "worsening_parameter_id",
                    "matrix_key",
                    "recommended_principle_ids",
                ],
                f"{item_path}.lookup",
                errors,
            )
        if branch == "basic_physical_separation":
            if item.get("separation_class") not in SEPARATION_CLASSES - {None, ""}:
                errors.append(f"{item_path}.separation_class: неподдерживаемый класс разделения")
        elif item.get("separation_class") not in SEPARATION_CLASSES:
            errors.append(f"{item_path}.separation_class: неподдерживаемое значение")

        idea_ids = item.get("idea_ids", [])
        if not isinstance(idea_ids, list):
            errors.append(f"{item_path}.idea_ids: ожидается массив")
            idea_ids = []
        operator_idea_links[item_id] = {str(value) for value in idea_ids}
        if not idea_ids:
            warnings.append(f"{item_path}.idea_ids: оператор не связан с конкретной идеей")
        if item.get("outside_matrix") and not present(item.get("outside_matrix_reason")):
            errors.append(f"{item_path}.outside_matrix_reason: нужна причина выхода за матрицу")

    ideas = data["idea_registry"]
    if not isinstance(ideas, list):
        errors.append("$.idea_registry: ожидается массив")
        ideas = []

    idea_ids: set[str] = set()
    idea_operator_links: dict[str, set[str]] = {}
    for index, item in enumerate(ideas):
        item_path = f"$.idea_registry[{index}]"
        require_fields(
            item,
            [
                "id",
                "version",
                "source_atom",
                "operator_trace_ids",
                "source_refs",
                "original_formulation",
                "normalized_formulation",
                "type",
                "problem_or_desired_result",
                "proposed_mechanism",
                "assumptions",
                "constraints_conflicts",
                "unknowns",
                "relations",
                "status",
            ],
            item_path,
            errors,
        )
        if not isinstance(item, dict):
            continue
        if is_v02:
            require_fields(
                item,
                [
                    "source_session_or_method",
                    "primary_or_parent_refs",
                    "related_initial_hypothesis_refs",
                    "mandatory_constraints_refs",
                    "explicit_constraint_conflict",
                    "cluster",
                    "provenance_or_alias_author",
                ],
                item_path,
                errors,
            )
        item_id = str(item.get("id", ""))
        if not item_id:
            errors.append(f"{item_path}.id: не должно быть пустым")
        elif item_id in idea_ids:
            errors.append(f"{item_path}.id: дубликат {item_id!r}")
        else:
            idea_ids.add(item_id)
        if str(item.get("source_atom")) != "042":
            errors.append(f"{item_path}.source_atom: должно быть '042'")
        if item.get("type") not in IDEA_TYPES:
            errors.append(f"{item_path}.type: неподдерживаемое значение")
        if item.get("status") not in IDEA_STATUSES:
            errors.append(f"{item_path}.status: неподдерживаемое значение")
        if is_v02 and item.get("status") == "routed_for_validation":
            errors.append(
                f"{item_path}.status: в версии 0.2 использовать routed_to_next_generator или routed_to_058"
            )
        if is_v02 and not isinstance(item.get("explicit_constraint_conflict"), bool):
            errors.append(f"{item_path}.explicit_constraint_conflict: ожидается true|false")
        for field in ("normalized_formulation", "problem_or_desired_result", "proposed_mechanism"):
            if not present(item.get(field)):
                errors.append(f"{item_path}.{field}: обязательное непустое поле")
        trace_ids = item.get("operator_trace_ids", [])
        if not isinstance(trace_ids, list) or not trace_ids:
            errors.append(f"{item_path}.operator_trace_ids: нужна хотя бы одна трассировка АРТ-140")
            trace_ids = []
        normalized_trace_ids = {str(value) for value in trace_ids}
        idea_operator_links[item_id] = normalized_trace_ids
        for trace_id in normalized_trace_ids:
            if trace_id not in operator_ids:
                errors.append(f"{item_path}.operator_trace_ids: неизвестная трассировка {trace_id!r}")

    for operator_id, linked_ideas in operator_idea_links.items():
        for idea_id in linked_ideas:
            if idea_id not in idea_ids:
                errors.append(f"$.operator_map[{operator_id}].idea_ids: неизвестная идея {idea_id!r}")
            elif operator_id not in idea_operator_links.get(idea_id, set()):
                warnings.append(f"Связь {operator_id} → {idea_id} не отражена обратно в operator_trace_ids")
    for idea_id, linked_operators in idea_operator_links.items():
        for operator_id in linked_operators:
            if idea_id not in operator_idea_links.get(operator_id, set()):
                warnings.append(f"Связь {idea_id} → {operator_id} не отражена обратно в idea_ids")

    human = data["human_validation"]
    require_fields(
        human,
        ["status", "decisions", "corrections", "rejected_items", "unresolved_conflicts"],
        "$.human_validation",
        errors,
    )
    if isinstance(human, dict) and human.get("status") not in HUMAN_VALIDATION_STATUSES:
        errors.append("$.human_validation.status: неподдерживаемое значение")

    require_fields(
        data["handoff"],
        ["recommended_atoms", "reasons", "validation_requests", "return_to_research_questions"],
        "$.handoff",
        errors,
    )

    if data["status"] == "validated":
        if not isinstance(human, dict) or human.get("status") != "completed":
            errors.append("$.human_validation.status: для validated требуется completed")
        if active_contradictions == 0:
            errors.append("$.contradiction_registry: для validated нужно техническое или физическое противоречие")
        if not operators:
            errors.append("$.operator_map: для validated нужен хотя бы один оператор")
        if not ideas:
            errors.append("$.idea_registry: для validated нужна хотя бы одна конкретная идея")
        if not any(
            isinstance(item, dict) and item.get("human_status") in {"confirmed", "corrected"}
            for item in contradictions
        ):
            errors.append("$.contradiction_registry: для validated требуется подтверждённая или исправленная формулировка")

    if data["status"] == "blocked_reference":
        if reference_status != "unavailable":
            errors.append("$.triz_reference.status: для blocked_reference требуется unavailable")
        if not any(isinstance(item, dict) and item.get("type") == "technical" for item in contradictions):
            errors.append("$.contradiction_registry: blocked_reference требует технического противоречия")
        if any(isinstance(item, dict) and item.get("branch") == "technical_matrix" for item in operators):
            errors.append("$.operator_map: при blocked_reference матричная ветка недопустима")

    if not contradictions and data["status"] not in {"returned_to_framing", "routed"}:
        errors.append("$.contradiction_registry: пустой реестр допустим только при возврате или маршрутизации")

    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: validate_contradiction_package.py path/to/contradiction-package.json", file=sys.stderr)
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
