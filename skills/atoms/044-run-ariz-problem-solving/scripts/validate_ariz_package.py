#!/usr/bin/env python3
"""Validate a machine-readable ATOM-044 ARIZ package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


PACKAGE_STATUSES = {
    "draft_pending_human_validation",
    "validated_for_handoff",
    "blocked_reference",
    "blocked_evidence",
    "returned_to_problem_framing",
    "not_applicable",
}
DECISIONS = {
    "continue",
    "early_stop_to_analysis",
    "return",
    "reformulate",
    "route_external",
    "complete",
    "terminate_not_applicable",
}
TRANSITION_TYPES = {"forward", "branch", "return", "resume", "external_result_return"}
RESOURCE_STATUSES = {"confirmed", "hypothesis", "needs_verification"}
HUMAN_STATUSES = {"pending", "confirmed", "rejected", "unavailable"}
CONTRADICTION_OUTCOMES = {"eliminated", "separated", "mitigated", "transferred", "not_proven"}
BANNED_KEYS = {
    "chain_of_thought",
    "hidden_reasoning",
    "internal_monologue",
    "reasoning_trace",
    "private_thoughts",
}
DISCLAIMER_FRAGMENT = (
    "не доказывают осуществимость, безопасность, патентную новизну, "
    "экономическую ценность, оптимальность или готовность к внедрению"
)


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_object(parent: dict[str, Any], key: str, path: str, report: Report) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        report.error(f"{path}.{key}", "ожидается объект")
        return {}
    return value


def require_list(parent: dict[str, Any], key: str, path: str, report: Report) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        report.error(f"{path}.{key}", "ожидается массив")
        return []
    return value


def require_string(parent: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = parent.get(key)
    if not is_nonempty_string(value):
        report.error(f"{path}.{key}", "ожидается непустая строка")
        return ""
    return value.strip()


def scan_banned_keys(value: Any, path: str, report: Report) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in BANNED_KEYS:
                report.error(f"{path}.{key}", "скрытая цепочка рассуждений не входит в АРТ-145/146")
            scan_banned_keys(child, f"{path}.{key}", report)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            scan_banned_keys(child, f"{path}[{index}]", report)


def validate_source_task(data: dict[str, Any], report: Report) -> None:
    source = require_object(data, "source_task", "$", report)
    mode = require_string(source, "context_mode", "$.source_task", report)
    if mode and mode not in {"system_project", "ad_hoc", "resume", "audit"}:
        report.error("$.source_task.context_mode", f"неизвестный режим {mode!r}")
    require_string(source, "original_statement", "$.source_task", report)
    require_string(source, "boundary", "$.source_task", report)
    require_string(source, "useful_function", "$.source_task", report)
    for key in ("source_refs", "facts", "assumptions", "unknowns", "constraints_refs"):
        require_list(source, key, "$.source_task", report)


def validate_procedure(data: dict[str, Any], package_status: str, report: Report) -> None:
    procedure = require_object(data, "procedure", "$", report)
    name = require_string(procedure, "name", "$.procedure", report)
    if name and name != "АРИЗ-85В":
        report.error("$.procedure.name", "для АТОМА-044 ожидается 'АРИЗ-85В'")
    require_string(procedure, "canonical_edition", "$.procedure", report)
    require_string(procedure, "system_adaptation_version", "$.procedure", report)
    fund = require_object(procedure, "information_fund", "$.procedure", report)
    availability = require_string(fund, "availability", "$.procedure.information_fund", report)
    if availability and availability not in {"available", "partial", "unavailable"}:
        report.error("$.procedure.information_fund.availability", "допустимо available|partial|unavailable")
    used = require_list(fund, "used_elements", "$.procedure.information_fund", report)
    for index, element in enumerate(used):
        path = f"$.procedure.information_fund.used_elements[{index}]"
        if not isinstance(element, dict):
            report.error(path, "ожидается объект")
            continue
        for key in ("id", "name", "version", "source"):
            require_string(element, key, path, report)
    if used and availability != "available":
        report.warn("$.procedure.information_fund", "использованы элементы фонда, но availability не равен available")
    if availability in {"partial", "unavailable"} and not is_nonempty_string(fund.get("blocked_reason")):
        report.warn("$.procedure.information_fund.blocked_reason", "указать причину неполноты/недоступности")
    if package_status == "blocked_reference" and availability == "available":
        report.error("$.procedure.information_fund.availability", "blocked_reference несовместим с available")


def validate_resources(state: dict[str, Any], path: str, report: Report) -> None:
    resources = state.get("resources", [])
    if not isinstance(resources, list):
        report.error(f"{path}.resources", "ожидается массив")
        return
    for index, resource in enumerate(resources):
        rpath = f"{path}.resources[{index}]"
        if not isinstance(resource, dict):
            report.error(rpath, "ожидается объект")
            continue
        for key in ("category", "item", "provenance", "status"):
            require_string(resource, key, rpath, report)
        status = resource.get("status")
        if is_nonempty_string(status) and status not in RESOURCE_STATUSES:
            report.error(f"{rpath}.status", f"допустимо {sorted(RESOURCE_STATUSES)}")


def validate_protocol(data: dict[str, Any], package_status: str, report: Report) -> tuple[set[str], set[str]]:
    protocol = require_object(data, "protocol", "$", report)
    if require_string(protocol, "artifact_id", "$.protocol", report) not in {"", "АРТ-145"}:
        report.error("$.protocol.artifact_id", "ожидается АРТ-145")
    require_string(protocol, "run_id", "$.protocol", report)
    require_string(protocol, "version", "$.protocol", report)
    states = require_list(protocol, "states", "$.protocol", report)
    transitions = require_list(protocol, "transitions", "$.protocol", report)
    require_list(protocol, "external_requests", "$.protocol", report)
    require_list(protocol, "open_unknowns", "$.protocol", report)
    if not states:
        report.error("$.protocol.states", "нужен минимум один проверяемый узел состояния")

    state_ids: set[str] = set()
    branch_by_state: dict[str, str] = {}
    complete_count = 0
    termination_count = 0
    saw_zone = False
    saw_time = False
    saw_resources = False

    for index, state in enumerate(states):
        path = f"$.protocol.states[{index}]"
        if not isinstance(state, dict):
            report.error(path, "ожидается объект")
            continue
        state_id = require_string(state, "id", path, report)
        branch_id = require_string(state, "branch_id", path, report)
        if state_id in state_ids:
            report.error(f"{path}.id", "ИД состояния должен быть уникальным")
        state_ids.add(state_id)
        branch_by_state[state_id] = branch_id
        for key in ("part", "step", "output_summary", "decision", "decision_basis", "status"):
            require_string(state, key, path, report)
        for key in (
            "input_refs",
            "alternatives",
            "contradiction_refs",
            "ikr_refs",
            "idea_refs",
            "reference_elements",
            "previous_state_ids",
            "next_state_ids",
            "skipped_parts",
            "unknowns",
            "constraint_conflicts",
        ):
            if key in state:
                require_list(state, key, path, report)
        validate_resources(state, path, report)
        decision = state.get("decision")
        if is_nonempty_string(decision) and decision not in DECISIONS:
            report.error(f"{path}.decision", f"допустимо {sorted(DECISIONS)}")
        complete_count += decision == "complete"
        termination_count += decision == "terminate_not_applicable"
        saw_zone = saw_zone or is_nonempty_string(state.get("operational_zone"))
        saw_time = saw_time or is_nonempty_string(state.get("operational_time"))
        saw_resources = saw_resources or bool(state.get("resources"))

    transition_ids: set[str] = set()
    for index, transition in enumerate(transitions):
        path = f"$.protocol.transitions[{index}]"
        if not isinstance(transition, dict):
            report.error(path, "ожидается объект")
            continue
        transition_id = require_string(transition, "id", path, report)
        if transition_id in transition_ids:
            report.error(f"{path}.id", "ИД перехода должен быть уникальным")
        transition_ids.add(transition_id)
        from_id = require_string(transition, "from_state_id", path, report)
        to_id = require_string(transition, "to_state_id", path, report)
        transition_type = require_string(transition, "type", path, report)
        require_string(transition, "basis", path, report)
        if transition_type and transition_type not in TRANSITION_TYPES:
            report.error(f"{path}.type", f"допустимо {sorted(TRANSITION_TYPES)}")
        if from_id and from_id not in state_ids:
            report.error(f"{path}.from_state_id", "ссылка на неизвестное состояние")
        if to_id and to_id not in state_ids:
            report.error(f"{path}.to_state_id", "ссылка на неизвестное состояние")
        if not isinstance(transition.get("created_new_branch"), bool):
            report.error(f"{path}.created_new_branch", "ожидается boolean")
        if transition_type == "return":
            if transition.get("created_new_branch") is not True:
                report.error(path, "возврат должен создавать новую ветвь")
            if from_id in branch_by_state and to_id in branch_by_state and branch_by_state[from_id] == branch_by_state[to_id]:
                report.error(path, "возврат не должен переписывать ту же ветвь")

    if package_status == "validated_for_handoff" and complete_count == 0:
        report.error("$.protocol.states", "validated_for_handoff требует состояния decision=complete")
    if package_status == "not_applicable" and termination_count == 0:
        report.error("$.protocol.states", "not_applicable требует decision=terminate_not_applicable")
    if package_status not in {"not_applicable", "returned_to_problem_framing"}:
        if not saw_zone:
            report.warn("$.protocol.states", "оперативная зона не зафиксирована")
        if not saw_time:
            report.warn("$.protocol.states", "оперативное время не зафиксировано")
        if not saw_resources:
            report.warn("$.protocol.states", "локальные ресурсы не зафиксированы")
    return state_ids, transition_ids


def validate_updates(data: dict[str, Any], package_status: str, state_ids: set[str], report: Report) -> set[str]:
    updates = require_object(data, "updates", "$", report)
    for key in ("contradiction_registry", "ikr_registry", "idea_registry"):
        require_list(updates, key, "$.updates", report)
    ideas = updates.get("idea_registry", [])
    idea_ids: set[str] = set()
    if isinstance(ideas, list):
        for index, idea in enumerate(ideas):
            path = f"$.updates.idea_registry[{index}]"
            if not isinstance(idea, dict):
                report.error(path, "ожидается объект")
                continue
            idea_id = require_string(idea, "id", path, report)
            if idea_id in idea_ids:
                report.error(f"{path}.id", "ИД идеи должен быть уникальным")
            idea_ids.add(idea_id)
            for key in ("version", "normalized_formulation", "mechanism", "status"):
                require_string(idea, key, path, report)
            refs = require_list(idea, "source_state_ids", path, report)
            for ref in refs:
                if ref not in state_ids:
                    report.error(f"{path}.source_state_ids", f"неизвестное состояние {ref!r}")
            if "rank" in idea or "score" in idea:
                report.error(path, "АРИЗ не ранжирует идеи; удалить rank/score")
    if package_status == "validated_for_handoff" and not idea_ids:
        report.error("$.updates.idea_registry", "валидированный пакет должен содержать минимум один конкретный концепт")
    return idea_ids


def validate_human(data: dict[str, Any], package_status: str, report: Report) -> None:
    human = require_object(data, "human_validation", "$", report)
    status = require_string(human, "status", "$.human_validation", report)
    checkpoints = require_list(human, "checkpoints", "$.human_validation", report)
    if status and status not in HUMAN_STATUSES:
        report.error("$.human_validation.status", f"допустимо {sorted(HUMAN_STATUSES)}")
    if package_status == "validated_for_handoff":
        if status != "confirmed":
            report.error("$.human_validation.status", "validated_for_handoff требует confirmed")
        if not checkpoints:
            report.error("$.human_validation.checkpoints", "нужна минимум одна человеческая контрольная точка")


def validate_ariz_package(data: dict[str, Any], idea_ids: set[str], report: Report) -> None:
    package = require_object(data, "ariz_package", "$", report)
    if require_string(package, "artifact_id", "$.ariz_package", report) not in {"", "АРТ-146"}:
        report.error("$.ariz_package.artifact_id", "ожидается АРТ-146")
    for key in ("objective", "final_mini_problem", "final_conflict_model"):
        require_string(package, key, "$.ariz_package", report)
    for key in (
        "resource_summary",
        "reference_elements",
        "contradiction_outcomes",
        "concept_ids",
        "constraint_conflicts",
        "open_unknowns",
        "human_decisions",
        "next_routes",
    ):
        require_list(package, key, "$.ariz_package", report)
    for concept_id in package.get("concept_ids", []):
        if concept_id not in idea_ids:
            report.error("$.ariz_package.concept_ids", f"неизвестная идея {concept_id!r}")
    for index, outcome in enumerate(package.get("contradiction_outcomes", [])):
        if isinstance(outcome, dict):
            value = outcome.get("outcome")
        else:
            value = outcome
        if value not in CONTRADICTION_OUTCOMES:
            report.error(
                f"$.ariz_package.contradiction_outcomes[{index}]",
                f"допустимо {sorted(CONTRADICTION_OUTCOMES)}",
            )


def validate(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$", "верхний уровень должен быть объектом")
        return report
    scan_banned_keys(data, "$", report)
    require_string(data, "package_version", "$", report)
    atom = require_string(data, "atom", "$", report)
    if atom and atom != "044":
        report.error("$.atom", "ожидается '044'")
    package_status = require_string(data, "status", "$", report)
    if package_status and package_status not in PACKAGE_STATUSES:
        report.error("$.status", f"допустимо {sorted(PACKAGE_STATUSES)}")
    validate_source_task(data, report)
    validate_procedure(data, package_status, report)
    state_ids, _ = validate_protocol(data, package_status, report)
    idea_ids = validate_updates(data, package_status, state_ids, report)
    validate_human(data, package_status, report)
    validate_ariz_package(data, idea_ids, report)
    if "telemetry" in data and not isinstance(data["telemetry"], dict):
        report.error("$.telemetry", "ожидается объект")
    disclaimer = require_string(data, "disclaimer", "$", report)
    if disclaimer and DISCLAIMER_FRAGMENT.lower() not in disclaimer.lower():
        report.error("$.disclaimer", "отсутствует обязательная граница доказательности АРИЗ")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to the ARIZ JSON package")
    parser.add_argument("--json", action="store_true", help="Print the validation report as JSON")
    args = parser.parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2

    report = validate(data)
    if args.json:
        print(json.dumps({"errors": report.errors, "warnings": report.warnings}, ensure_ascii=False, indent=2))
    else:
        for error in report.errors:
            print(f"ERROR: {error}")
        for warning in report.warnings:
            print(f"WARNING: {warning}")
        print(f"Validation: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
