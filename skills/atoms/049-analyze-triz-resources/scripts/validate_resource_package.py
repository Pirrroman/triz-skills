#!/usr/bin/env python3
"""Validate a machine-readable AТОМ-049 resource-analysis package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


LENSES = {"substance", "field", "information", "time", "space"}
LEVELS = {"subsystem", "system", "supersystem", "environment"}
COVERAGE = {"checked_found", "checked_empty", "not_checked"}
SOURCE_ROUTES = {
    "from_042",
    "from_043",
    "from_044",
    "from_045",
    "from_046",
    "from_047",
    "from_048",
    "from_050",
    "from_existing_idea",
    "direct_qualified",
}
EXISTENCE = {"confirmed", "assumed", "unknown", "absent"}
ACCESS = {"confirmed_available", "conditionally_available", "unknown", "unavailable"}
CONTROLLABILITY = {"as_is", "adjustable_known_range", "needs_control_mechanism", "unknown"}
OCCUPANCY = {"free_reserve", "partially_occupied", "critical_current_function", "unknown"}
ADMISSIBILITY = {"allowed", "conditional_conflict", "prohibited", "needs_check"}
ORIGINAL_ROLES = {"useful", "neutral", "side_effect", "harmful"}
BRANCH_STATUSES = {"abstract_opportunity", "mechanism", "concrete_idea", "needs_check", "rejected"}
ACTIVATION_TYPES = {
    "use_as_is",
    "change_parameter",
    "move_in_time",
    "move_in_space",
    "accumulate_or_concentrate",
    "separate_useful_harmful",
    "convert_energy_or_signal",
    "combine_resources",
}
HUMAN_STATUSES = {"pending", "partial", "confirmed", "rejected"}
RESULT_STATUSES = {
    "draft_pending_human_validation",
    "completed_resource_analysis",
    "diagnostic_not_applicable",
}
FORBIDDEN_SCORE_KEYS = {"score", "rank", "total_score", "universal_score", "weighted_score"}


class Reporter:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warning(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_keys(item: Any, keys: list[str], path: str, report: Reporter) -> bool:
    if not isinstance(item, dict):
        report.error(path, "ожидался объект")
        return False
    for key in keys:
        if key not in item:
            report.error(f"{path}.{key}", "обязательное поле отсутствует")
    return True


def require_list(value: Any, path: str, report: Reporter) -> list[Any]:
    if not isinstance(value, list):
        report.error(path, "ожидался массив")
        return []
    return value


def check_enum(value: Any, allowed: set[str], path: str, report: Reporter) -> None:
    if value not in allowed:
        report.error(path, f"недопустимый статус {value!r}; разрешено: {', '.join(sorted(allowed))}")


def check_forbidden_scores(item: dict[str, Any], path: str, report: Reporter) -> None:
    for key in FORBIDDEN_SCORE_KEYS.intersection(item):
        report.error(f"{path}.{key}", "АТОМ-049 не сворачивает статусы в универсальный балл или ранг")


def validate_needs(data: dict[str, Any], report: Reporter) -> set[str]:
    needs = require_list(data.get("needs"), "needs", report)
    if not needs:
        report.error("needs", "нужна хотя бы одна конкретная ресурсная потребность")
    ids: set[str] = set()
    for index, need in enumerate(needs):
        path = f"needs[{index}]"
        require_keys(need, ["need_id", "required_function", "required_effect_or_parameter", "harm_to_remove", "evidence_status"], path, report)
        if not isinstance(need, dict):
            continue
        need_id = need.get("need_id")
        if not is_nonempty_text(need_id):
            report.error(f"{path}.need_id", "нужен непустой идентификатор")
        elif need_id in ids:
            report.error(f"{path}.need_id", "идентификатор потребности повторяется")
        else:
            ids.add(need_id)
        if not any(is_nonempty_text(need.get(key)) for key in ("required_function", "required_effect_or_parameter", "harm_to_remove")):
            report.error(path, "потребность должна содержать функцию, эффект/параметр или устраняемый вред")
    return ids


def validate_coverage(data: dict[str, Any], report: Reporter) -> None:
    coverage = data.get("lens_coverage")
    if not isinstance(coverage, dict):
        report.error("lens_coverage", "ожидался объект покрытия пяти линз")
    else:
        missing = LENSES.difference(coverage)
        extra = set(coverage).difference(LENSES)
        for lens in sorted(missing):
            report.error(f"lens_coverage.{lens}", "линия не проверена и не имеет статуса")
        for lens in sorted(extra):
            report.warning(f"lens_coverage.{lens}", "неизвестная дополнительная линза")
        for lens in LENSES.intersection(coverage):
            check_enum(coverage[lens], COVERAGE, f"lens_coverage.{lens}", report)
            if coverage[lens] == "not_checked":
                report.error(f"lens_coverage.{lens}", "полный проход 049 требует явной проверки или обоснованно пустой линзы")

    boundary = data.get("system_boundary")
    if not require_keys(boundary, ["focus_system", "operational_zone", "included_levels", "level_coverage", "boundary_changes"], "system_boundary", report):
        return
    assert isinstance(boundary, dict)
    if not is_nonempty_text(boundary.get("focus_system")):
        report.error("system_boundary.focus_system", "фокусная система не определена")
    included = set(require_list(boundary.get("included_levels"), "system_boundary.included_levels", report))
    unknown = included.difference(LEVELS)
    if unknown:
        report.error("system_boundary.included_levels", f"неизвестные уровни: {', '.join(sorted(unknown))}")
    level_coverage = boundary.get("level_coverage")
    if not isinstance(level_coverage, dict):
        report.error("system_boundary.level_coverage", "ожидался объект покрытия уровней")
        return
    for level in included:
        if level not in level_coverage:
            report.error(f"system_boundary.level_coverage.{level}", "включённый уровень не имеет статуса покрытия")
        else:
            check_enum(level_coverage[level], COVERAGE, f"system_boundary.level_coverage.{level}", report)
            if level_coverage[level] == "not_checked":
                report.error(f"system_boundary.level_coverage.{level}", "включённый уровень не проверен")


def validate_resources(data: dict[str, Any], need_ids: set[str], report: Reporter) -> tuple[set[str], dict[str, dict[str, Any]]]:
    resources = require_list(data.get("resources"), "resources", report)
    ids: set[str] = set()
    by_id: dict[str, dict[str, Any]] = {}
    required = [
        "resource_id",
        "need_ids",
        "carrier_or_source",
        "tags",
        "system_level",
        "location",
        "time_window",
        "state",
        "current_function",
        "relevant_parameters",
        "evidence_status",
        "evidence_refs",
        "existence_status",
        "access_status",
        "access_basis",
        "controllability_status",
        "occupancy_status",
        "admissibility_status",
        "original_role",
        "constraints",
        "modifiable_parameters",
        "critical_unknowns",
        "verification_routes",
        "critical",
        "human_status",
    ]
    for index, resource in enumerate(resources):
        path = f"resources[{index}]"
        require_keys(resource, required, path, report)
        if not isinstance(resource, dict):
            continue
        check_forbidden_scores(resource, path, report)
        resource_id = resource.get("resource_id")
        if not is_nonempty_text(resource_id):
            report.error(f"{path}.resource_id", "нужен непустой идентификатор")
        elif resource_id in ids:
            report.error(f"{path}.resource_id", "идентификатор ресурса повторяется")
        else:
            ids.add(resource_id)
            by_id[resource_id] = resource

        linked_needs = require_list(resource.get("need_ids"), f"{path}.need_ids", report)
        for need_id in linked_needs:
            if need_id not in need_ids:
                report.error(f"{path}.need_ids", f"неизвестная потребность {need_id!r}")
        if not linked_needs:
            report.warning(f"{path}.need_ids", "ресурс не связан с конкретной потребностью")

        if not is_nonempty_text(resource.get("carrier_or_source")):
            report.error(f"{path}.carrier_or_source", "нужен носитель, объект или источник")
        tags = set(require_list(resource.get("tags"), f"{path}.tags", report))
        if not tags:
            report.error(f"{path}.tags", "нужен хотя бы один ресурсный тег")
        if tags.difference(LENSES):
            report.error(f"{path}.tags", f"неизвестные теги: {', '.join(sorted(tags.difference(LENSES)))}")
        if "information" in tags and not is_nonempty_text(resource.get("distinguishes")):
            report.error(f"{path}.distinguishes", "информационный ресурс должен указывать различаемое состояние/условие")
        check_enum(resource.get("system_level"), LEVELS, f"{path}.system_level", report)
        check_enum(resource.get("existence_status"), EXISTENCE, f"{path}.existence_status", report)
        check_enum(resource.get("access_status"), ACCESS, f"{path}.access_status", report)
        check_enum(resource.get("controllability_status"), CONTROLLABILITY, f"{path}.controllability_status", report)
        check_enum(resource.get("occupancy_status"), OCCUPANCY, f"{path}.occupancy_status", report)
        check_enum(resource.get("admissibility_status"), ADMISSIBILITY, f"{path}.admissibility_status", report)
        check_enum(resource.get("original_role"), ORIGINAL_ROLES, f"{path}.original_role", report)
        check_enum(resource.get("human_status"), HUMAN_STATUSES, f"{path}.human_status", report)

        evidence_refs = require_list(resource.get("evidence_refs"), f"{path}.evidence_refs", report)
        if resource.get("existence_status") == "confirmed" and not evidence_refs:
            report.error(f"{path}.evidence_refs", "подтверждённое существование требует основания")
        if resource.get("access_status") in {"confirmed_available", "conditionally_available"} and not is_nonempty_text(resource.get("access_basis")):
            report.error(f"{path}.access_basis", "подтверждённый или условный доступ требует основания/условия")
        if resource.get("external_candidate") is True and resource.get("access_status") != "confirmed_available":
            report.error(path, "неподтверждённый внешний кандидат должен храниться в external_candidates, а не в АРТ-157")

        for key in ("relevant_parameters", "constraints", "modifiable_parameters", "critical_unknowns", "verification_routes"):
            if not isinstance(resource.get(key), (list, dict)):
                report.error(f"{path}.{key}", "ожидался массив или объект")

    if not resources:
        report.warning("resources", "ресурсы не найдены; убедитесь, что пустой результат следует из явного покрытия линз и уровней")
    return ids, by_id


def validate_activation_map(
    data: dict[str, Any], need_ids: set[str], resource_ids: set[str], report: Reporter
) -> tuple[set[str], dict[str, dict[str, Any]]]:
    branches = require_list(data.get("activation_map"), "activation_map", report)
    ids: set[str] = set()
    by_id: dict[str, dict[str, Any]] = {}
    required = [
        "branch_id",
        "need_id",
        "resource_ids",
        "used_properties",
        "activation_type",
        "activation",
        "expected_effect",
        "mechanism",
        "additional_resources",
        "secondary_harms",
        "constraint_conflicts",
        "proof_requirements",
        "additional_cost_or_complexity",
        "status",
        "idea_id",
        "verification_routes",
        "human_status",
    ]
    for index, branch in enumerate(branches):
        path = f"activation_map[{index}]"
        require_keys(branch, required, path, report)
        if not isinstance(branch, dict):
            continue
        check_forbidden_scores(branch, path, report)
        branch_id = branch.get("branch_id")
        if not is_nonempty_text(branch_id):
            report.error(f"{path}.branch_id", "нужен непустой идентификатор")
        elif branch_id in ids:
            report.error(f"{path}.branch_id", "идентификатор ветви повторяется")
        else:
            ids.add(branch_id)
            by_id[branch_id] = branch

        if branch.get("need_id") not in need_ids:
            report.error(f"{path}.need_id", f"неизвестная потребность {branch.get('need_id')!r}")
        linked_resources = require_list(branch.get("resource_ids"), f"{path}.resource_ids", report)
        if not linked_resources:
            report.error(f"{path}.resource_ids", "ветвь должна ссылаться хотя бы на один ресурс")
        for resource_id in linked_resources:
            if resource_id not in resource_ids:
                report.error(f"{path}.resource_ids", f"неизвестный ресурс {resource_id!r}")
        check_enum(branch.get("activation_type"), ACTIVATION_TYPES, f"{path}.activation_type", report)
        check_enum(branch.get("status"), BRANCH_STATUSES, f"{path}.status", report)
        check_enum(branch.get("human_status"), HUMAN_STATUSES, f"{path}.human_status", report)
        if branch.get("status") in {"mechanism", "concrete_idea"} and not is_nonempty_text(branch.get("mechanism")):
            report.error(f"{path}.mechanism", "механистическая ветвь требует предметного механизма")
        if branch.get("status") == "concrete_idea" and not is_nonempty_text(branch.get("idea_id")):
            report.error(f"{path}.idea_id", "конкретная идея требует ссылки АРТ-137")
        if branch.get("status") != "concrete_idea" and branch.get("idea_id") not in (None, ""):
            report.warning(f"{path}.idea_id", "АРТ-137 допустим только для ветви concrete_idea")
        if branch.get("secondary_harms") is None:
            report.error(f"{path}.secondary_harms", "нужно явно проверить вторичный вред, даже если список пуст")
    return ids, by_id


def validate_ideas(
    data: dict[str, Any], branch_by_id: dict[str, dict[str, Any]], resource_ids: set[str], report: Reporter
) -> None:
    ideas = require_list(data.get("ideas"), "ideas", report)
    ids: set[str] = set()
    for index, idea in enumerate(ideas):
        path = f"ideas[{index}]"
        require_keys(
            idea,
            ["idea_id", "branch_id", "mechanism", "resource_ids", "conditions", "constraints", "unknowns", "secondary_harms", "verification_routes", "human_status"],
            path,
            report,
        )
        if not isinstance(idea, dict):
            continue
        check_forbidden_scores(idea, path, report)
        idea_id = idea.get("idea_id")
        if not is_nonempty_text(idea_id):
            report.error(f"{path}.idea_id", "нужен непустой идентификатор")
        elif idea_id in ids:
            report.error(f"{path}.idea_id", "идентификатор идеи повторяется")
        else:
            ids.add(idea_id)
        branch_id = idea.get("branch_id")
        branch = branch_by_id.get(branch_id)
        if branch is None:
            report.error(f"{path}.branch_id", f"неизвестная ветвь {branch_id!r}")
        elif branch.get("status") != "concrete_idea":
            report.error(f"{path}.branch_id", "АРТ-137 может ссылаться только на ветвь concrete_idea")
        elif branch.get("idea_id") != idea_id:
            report.error(f"{path}.idea_id", "idea_id не совпадает со ссылкой в АРТ-158")
        if not is_nonempty_text(idea.get("mechanism")):
            report.error(f"{path}.mechanism", "АРТ-137 требует предметного механизма")
        for resource_id in require_list(idea.get("resource_ids"), f"{path}.resource_ids", report):
            if resource_id not in resource_ids:
                report.error(f"{path}.resource_ids", f"неизвестный ресурс {resource_id!r}")
        check_enum(idea.get("human_status"), HUMAN_STATUSES, f"{path}.human_status", report)


def validate_human_and_boundary(data: dict[str, Any], resources: dict[str, dict[str, Any]], report: Reporter) -> None:
    validation = data.get("human_validation")
    if not require_keys(validation, ["status", "validated_claims", "corrections", "open_decisions"], "human_validation", report):
        return
    assert isinstance(validation, dict)
    check_enum(validation.get("status"), HUMAN_STATUSES, "human_validation.status", report)
    result_status = data.get("result_status")
    check_enum(result_status, RESULT_STATUSES, "result_status", report)
    if result_status == "completed_resource_analysis" and validation.get("status") != "confirmed":
        report.error("human_validation.status", "завершённый пакет требует подтверждённой человеческой контрольной точки")
    if result_status == "completed_resource_analysis":
        for resource_id, resource in resources.items():
            if resource.get("critical") is True and resource.get("human_status") != "confirmed":
                report.error(f"resources[{resource_id}].human_status", "критический ресурс завершённого пакета не подтверждён человеком")
    elif any(resource.get("critical") is True and resource.get("human_status") != "confirmed" for resource in resources.values()):
        report.warning("human_validation", "критические ресурсы не подтверждены; сохраняйте draft_pending_human_validation")

    if not is_nonempty_text(data.get("result_boundary")):
        report.error("result_boundary", "нужно явно отделить ресурсную возможность от доказанной осуществимости и выбора")
    if not is_nonempty_text(data.get("stopping_reason")):
        report.warning("stopping_reason", "причина остановки не зафиксирована")


def validate(data: Any) -> Reporter:
    report = Reporter()
    if not isinstance(data, dict):
        report.error("$", "корень JSON должен быть объектом")
        return report
    require_keys(
        data,
        [
            "atom_id",
            "schema_version",
            "execution_context",
            "source_route",
            "result_status",
            "source_refs",
            "constraint_refs",
            "needs",
            "system_boundary",
            "lens_coverage",
            "resources",
            "activation_map",
            "ideas",
            "external_candidates",
            "human_validation",
            "routes",
            "stopping_reason",
            "result_boundary",
        ],
        "$",
        report,
    )
    if data.get("atom_id") != "049":
        report.error("atom_id", "ожидалось строковое значение '049'")
    if data.get("schema_version") != "0.1":
        report.warning("schema_version", "валидатор рассчитан на схему 0.1")
    if data.get("execution_context") not in {"system_project", "ad_hoc"}:
        report.error("execution_context", "разрешено system_project или ad_hoc")
    check_enum(data.get("source_route"), SOURCE_ROUTES, "source_route", report)
    for key in ("source_refs", "constraint_refs", "external_candidates", "routes"):
        require_list(data.get(key), key, report)
    validate_coverage(data, report)
    need_ids = validate_needs(data, report)
    resource_ids, resources = validate_resources(data, need_ids, report)
    _, branches = validate_activation_map(data, need_ids, resource_ids, report)
    validate_ideas(data, branches, resource_ids, report)
    validate_human_and_boundary(data, resources, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМа-049")
    parser.add_argument("package", type=Path, help="Путь к resource-package.json")
    args = parser.parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR package: файл не найден: {args.package}")
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR package: не удалось прочитать JSON: {exc}")
        return 2

    report = validate(data)
    for item in report.errors:
        print(f"ERROR {item}")
    for item in report.warnings:
        print(f"WARNING {item}")
    if report.errors:
        print(f"VALIDATION FAILED: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"VALIDATION PASSED: 0 error(s), {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
