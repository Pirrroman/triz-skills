#!/usr/bin/env python3
"""Validate a machine-readable ATOM-054 modification package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


ATOM_STATUSES = {
    "qualifying",
    "decomposing",
    "sweeping_first_order",
    "normalizing",
    "checking_consequences",
    "sweeping_second_order",
    "draft_pending_human_gate",
    "complete_candidate",
    "complete_accepted",
    "blocked",
}
EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
EXECUTION_MODES = {"ai_led", "co_creative", "human_led_with_ai_support"}
OPERATORS = {
    "substitute",
    "combine",
    "adapt",
    "modify_scale",
    "put_to_other_use",
    "eliminate_simplify",
    "rearrange_reverse",
}
UNIT_TYPES = {
    "whole_solution",
    "component",
    "function",
    "material_or_environment",
    "interface",
    "process_stage",
    "use_context",
}
CRITICALITIES = {"critical", "high_change", "ordinary"}
COVERAGE_STATUSES = {
    "applied",
    "not_applicable",
    "blocked_by_constraint",
    "no_substantive_variant",
}
TECHNICAL_VALIDITIES = {
    "unverified",
    "plausible",
    "needs_check",
    "subject_confirmed",
    "rejected",
}
IDEA_STATUSES = {"candidate", "needs_validation", "accepted", "rejected"}
GATE_TRIGGERS = {
    "core_conflict",
    "boundary_change",
    "normative_permission",
    "technical_acceptance",
}
GATE_STATUSES = {"pending", "approved", "accepted", "rejected", "conditional"}
ROUTE_STATUSES = {"proposed", "accepted", "completed", "rejected"}
NON_CLAIMS = {
    "feasibility_not_proven",
    "safety_not_proven",
    "novelty_not_proven",
    "economic_value_not_proven",
    "priority_not_proven",
    "optimality_not_proven",
}
FORBIDDEN_RANK_KEYS = {"score", "rank", "ranking", "winner", "best_variant", "priority_score"}
PLACEHOLDER_RE = re.compile(
    r"(?:\bTODO\b|\bTBD\b|<[^>]+>|заполнить\s+позже|эквивалент\s+текущего\s+запроса)",
    re.I,
)


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def walk(value: Any, path: str = "$") -> Iterable[tuple[str, Any]]:
    yield path, value
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from walk(item, f"{path}.{key}")


class Validator:
    def __init__(self, data: Any, strict: bool = False) -> None:
        self.data = data
        self.strict = strict
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warning(self, path: str, message: str) -> None:
        target = self.errors if self.strict else self.warnings
        target.append(f"{path}: {message}")

    def require_object(self, parent: Any, key: str, path: str) -> dict[str, Any]:
        value = parent.get(key) if isinstance(parent, dict) else None
        if not isinstance(value, dict):
            self.error(f"{path}.{key}", "ожидался объект")
            return {}
        return value

    def require_list(
        self,
        parent: Any,
        key: str,
        path: str,
        *,
        nonempty: bool = False,
    ) -> list[Any]:
        value = parent.get(key) if isinstance(parent, dict) else None
        if not isinstance(value, list):
            self.error(f"{path}.{key}", "ожидался список")
            return []
        if nonempty and not value:
            self.error(f"{path}.{key}", "список не должен быть пустым")
        return value

    def require_string(self, parent: Any, key: str, path: str) -> str:
        value = parent.get(key) if isinstance(parent, dict) else None
        if not nonempty_string(value):
            self.error(f"{path}.{key}", "ожидалась непустая строка")
            return ""
        return value.strip()

    def validate(self) -> dict[str, Any]:
        if not isinstance(self.data, dict):
            self.error("$", "верхний уровень должен быть объектом")
            return self.result()

        self._validate_placeholders_and_ranking()
        status, context = self._validate_header()
        complete = status in {"complete_candidate", "complete_accepted"}
        self._validate_inputs(context, complete)
        parent = self._validate_parent(complete)
        units = self._validate_coverage_plan(complete)
        gates = self._validate_gates()
        routes = self._validate_routes()
        artifacts = self.require_object(self.data, "artifacts", "$")
        if "ART-054" in artifacts:
            self.error("$.artifacts.ART-054", "АРТ-054 не является выходом АТОМА-054")
        branches = self._validate_art170(artifacts, units, gates, routes, complete)
        ideas = self._validate_art137(artifacts, branches, gates, routes)
        self._validate_art171(artifacts, ideas, complete)
        self._validate_completion(status, parent, branches, ideas, gates)
        return self.result()

    def _validate_placeholders_and_ranking(self) -> None:
        for path, value in walk(self.data):
            if isinstance(value, str) and PLACEHOLDER_RE.search(value):
                self.error(path, "обнаружена незаполненная заглушка")
            if isinstance(value, dict):
                for key in value:
                    if key.lower() in FORBIDDEN_RANK_KEYS:
                        self.warning(f"{path}.{key}", "поле похоже на скрытое ранжирование внутри 054")

    def _validate_header(self) -> tuple[str, str]:
        if str(self.data.get("atom_id")) != "054":
            self.error("$.atom_id", "ожидалось '054'")
        if str(self.data.get("atom_version")) != "0.2":
            self.error("$.atom_version", "ожидалась версия '0.2'")
        status = self.data.get("status")
        if status not in ATOM_STATUSES:
            self.error("$.status", f"недопустимый статус: {status!r}")
            status = ""
        context = self.data.get("execution_context")
        if context not in EXECUTION_CONTEXTS:
            self.error("$.execution_context", f"недопустимый контекст: {context!r}")
            context = ""
        mode = self.data.get("execution_mode")
        if mode not in EXECUTION_MODES:
            self.error("$.execution_mode", f"недопустимый режим: {mode!r}")
        return status, context

    def _validate_inputs(self, context: str, complete: bool) -> None:
        inputs = self.require_object(self.data, "input_contract", "$")
        primary = self.require_list(inputs, "primary_refs", "$.input_contract")
        conditional = self.require_list(inputs, "conditional_refs", "$.input_contract")
        if any(not nonempty_string(item) for item in primary + conditional):
            self.error("$.input_contract", "ссылки должны быть непустыми строками")
        if context == "system_project":
            if not any(re.match(r"АРТ-(?:001|133|134)(?:@|$)", str(ref)) for ref in primary):
                self.error(
                    "$.input_contract.primary_refs",
                    "системный контекст требует АРТ-001, АРТ-133 или АРТ-134",
                )
        elif context == "ad_hoc" and complete:
            self.require_string(inputs, "source_description", "$.input_contract")

    def _validate_parent(self, complete: bool) -> dict[str, Any]:
        parent = self.require_object(self.data, "parent_solution", "$")
        for key in (
            "solution_id",
            "version",
            "description",
            "desired_improvement",
            "useful_function",
            "core_provenance",
        ):
            self.require_string(parent, key, "$.parent_solution")
        for key in ("critical_interfaces", "mandatory_constraints", "prohibited_changes"):
            self.require_list(parent, key, "$.parent_solution")
        if complete and not parent.get("mandatory_constraints") and not parent.get("prohibited_changes"):
            self.warning(
                "$.parent_solution",
                "у завершённого прохода нет ни обязательных ограничений, ни явных запретов",
            )
        return parent

    def _validate_coverage_plan(self, complete: bool) -> dict[str, dict[str, Any]]:
        plan = self.require_object(self.data, "coverage_plan", "$")
        units = self.require_list(plan, "units", "$.coverage_plan", nonempty=complete)
        result: dict[str, dict[str, Any]] = {}
        for index, unit in enumerate(units):
            path = f"$.coverage_plan.units[{index}]"
            if not isinstance(unit, dict):
                self.error(path, "ожидался объект")
                continue
            unit_id = self.require_string(unit, "unit_id", path)
            if unit_id in result:
                self.error(f"{path}.unit_id", "дублирующийся ИД")
            result[unit_id] = unit
            if unit.get("unit_type") not in UNIT_TYPES:
                self.error(f"{path}.unit_type", "недопустимый тип единицы")
            if unit.get("criticality") not in CRITICALITIES:
                self.error(f"{path}.criticality", "недопустимая критичность")
            self.require_string(unit, "description", path)
            self.require_string(unit, "coverage_rationale", path)
            required = self.require_list(unit, "required_operators", path, nonempty=True)
            invalid = sorted(set(required) - OPERATORS)
            if invalid:
                self.error(f"{path}.required_operators", f"неизвестные операторы: {invalid}")
            if len(required) != len(set(required)):
                self.error(f"{path}.required_operators", "операторы не должны дублироваться")
            if unit.get("criticality") in {"critical", "high_change"} and set(required) != OPERATORS:
                self.error(
                    f"{path}.required_operators",
                    "критическая/высокоизменяемая единица требует все семь операторов",
                )
        return result

    def _validate_gates(self) -> dict[str, dict[str, Any]]:
        gates = self.require_list(self.data, "human_gates", "$")
        result: dict[str, dict[str, Any]] = {}
        for index, gate in enumerate(gates):
            path = f"$.human_gates[{index}]"
            if not isinstance(gate, dict):
                self.error(path, "ожидался объект")
                continue
            gate_id = self.require_string(gate, "gate_id", path)
            if gate_id in result:
                self.error(f"{path}.gate_id", "дублирующийся ИД")
            result[gate_id] = gate
            if gate.get("trigger") not in GATE_TRIGGERS:
                self.error(f"{path}.trigger", "недопустимый триггер")
            if not isinstance(gate.get("required"), bool):
                self.error(f"{path}.required", "ожидалось логическое значение")
            if gate.get("status") not in GATE_STATUSES:
                self.error(f"{path}.status", "недопустимый статус")
            self.require_string(gate, "subject", path)
            if gate.get("status") in {"approved", "accepted", "rejected", "conditional"}:
                self.require_string(gate, "decision", path)
                self.require_string(gate, "decided_by", path)
        return result

    def _validate_routes(self) -> dict[str, dict[str, Any]]:
        routes = self.require_list(self.data, "routes", "$")
        result: dict[str, dict[str, Any]] = {}
        for index, route in enumerate(routes):
            path = f"$.routes[{index}]"
            if not isinstance(route, dict):
                self.error(path, "ожидался объект")
                continue
            route_id = self.require_string(route, "route_id", path)
            if route_id in result:
                self.error(f"{path}.route_id", "дублирующийся ИД")
            result[route_id] = route
            target = self.require_string(route, "target_atom", path)
            if target and not re.fullmatch(r"\d{3}", target):
                self.error(f"{path}.target_atom", "ожидался трёхзначный ИД атома")
            self.require_list(route, "object_refs", path, nonempty=True)
            self.require_string(route, "reason", path)
            self.require_string(route, "expected_result", path)
            self.require_list(route, "triggered_by_branch_refs", path)
            if route.get("status") not in ROUTE_STATUSES:
                self.error(f"{path}.status", "недопустимый статус маршрута")
        return result

    def _validate_art170(
        self,
        artifacts: dict[str, Any],
        units: dict[str, dict[str, Any]],
        gates: dict[str, dict[str, Any]],
        routes: dict[str, dict[str, Any]],
        complete: bool,
    ) -> dict[str, dict[str, Any]]:
        art = self.require_object(artifacts, "ART-170", "$.artifacts")
        if art.get("artifact_type") != "КАРТА_СЕМИ_ОПЕРАТОРОВ_МОДИФИКАЦИИ":
            self.error("$.artifacts.ART-170.artifact_type", "неверный тип артефакта")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.artifacts.ART-170.schema_version", "ожидалась версия схемы '0.2'")
        self.require_string(art, "version", "$.artifacts.ART-170")
        rows = self.require_list(art, "branches", "$.artifacts.ART-170", nonempty=complete)
        branches: dict[str, dict[str, Any]] = {}
        coverage: set[tuple[str, str]] = set()
        second_order: list[tuple[str, dict[str, Any], str]] = []
        for index, branch in enumerate(rows):
            path = f"$.artifacts.ART-170.branches[{index}]"
            if not isinstance(branch, dict):
                self.error(path, "ожидался объект")
                continue
            branch_id = self.require_string(branch, "branch_id", path)
            if branch_id in branches:
                self.error(f"{path}.branch_id", "дублирующийся ИД")
            branches[branch_id] = branch
            self.require_string(branch, "parent_solution_ref", path)
            unit_id = self.require_string(branch, "unit_id", path)
            if unit_id not in units:
                self.error(f"{path}.unit_id", "единица отсутствует в плане покрытия")
            operator = branch.get("operator")
            if operator not in OPERATORS:
                self.error(f"{path}.operator", "недопустимый оператор")
            coverage_status = branch.get("coverage_status")
            if coverage_status not in COVERAGE_STATUSES:
                self.error(f"{path}.coverage_status", "недопустимый статус покрытия")
            self.require_string(branch, "question", path)
            depth = branch.get("chain_depth")
            if depth not in {1, 2}:
                self.error(f"{path}.chain_depth", "допустима глубина 1 или 2")
            if depth == 1 and unit_id and operator in OPERATORS:
                coverage.add((unit_id, operator))
            if depth == 2:
                parent_ref = self.require_string(branch, "parent_branch_ref", path)
                second_order.append((path, branch, parent_ref))
            self.require_string(branch, "proposal_source", path)
            if coverage_status == "applied":
                for key in ("exact_change", "preserved_function", "expected_mechanism"):
                    self.require_string(branch, key, path)
            else:
                self.require_string(branch, "status_reason", path)
            for key in (
                "affected_functions",
                "interfaces",
                "resources",
                "new_assumptions",
                "new_constraints",
                "new_contradictions",
                "technical_unknowns",
                "dependent_changes",
                "consequences",
                "route_refs",
            ):
                self.require_list(branch, key, path)
            validity = branch.get("technical_validity")
            if validity not in TECHNICAL_VALIDITIES:
                self.error(f"{path}.technical_validity", "недопустимый технический статус")
            gate_required = branch.get("human_gate_required")
            if not isinstance(gate_required, bool):
                self.error(f"{path}.human_gate_required", "ожидалось логическое значение")
            gate_ref = branch.get("human_gate_ref")
            if gate_required and gate_ref not in gates:
                self.error(f"{path}.human_gate_ref", "обязательный gate должен ссылаться на human_gates")
            if validity == "subject_confirmed":
                gate = gates.get(gate_ref, {})
                if gate.get("status") not in {"approved", "accepted", "conditional"}:
                    self.error(f"{path}.technical_validity", "subject_confirmed требует разрешённый human gate")
            for route_ref in branch.get("route_refs", []):
                if route_ref not in routes:
                    self.error(f"{path}.route_refs", f"неизвестный маршрут {route_ref!r}")
            if branch.get("technical_unknowns") and not branch.get("route_refs"):
                self.warning(path, "есть технические неизвестности без явного маршрута проверки")
        for path, branch, parent_ref in second_order:
            parent = branches.get(parent_ref)
            if parent is None:
                self.error(f"{path}.parent_branch_ref", "неизвестная родительская ветвь")
            elif parent.get("chain_depth") != 1:
                self.error(f"{path}.parent_branch_ref", "второй порядок должен ссылаться на глубину 1")
        for branch_id, branch in branches.items():
            duplicate_of = branch.get("duplicate_of")
            if duplicate_of is None:
                continue
            if duplicate_of == branch_id:
                self.error(f"$.artifacts.ART-170.branches[{branch_id}].duplicate_of", "ветвь не может дублировать себя")
            elif duplicate_of not in branches:
                self.error(f"$.artifacts.ART-170.branches[{branch_id}].duplicate_of", "неизвестная ветвь-дубликат")
        if complete:
            for unit_id, unit in units.items():
                for operator in unit.get("required_operators", []):
                    if (unit_id, operator) not in coverage:
                        self.error(
                            "$.artifacts.ART-170.branches",
                            f"нет первого прохода для {unit_id} × {operator}",
                        )
        return branches

    def _validate_art137(
        self,
        artifacts: dict[str, Any],
        branches: dict[str, dict[str, Any]],
        gates: dict[str, dict[str, Any]],
        routes: dict[str, dict[str, Any]],
    ) -> dict[str, dict[str, Any]]:
        art = self.require_object(artifacts, "ART-137", "$.artifacts")
        if art.get("artifact_type") != "РЕЕСТР_ИДЕЙ_РЕШЕНИЯ":
            self.error("$.artifacts.ART-137.artifact_type", "неверный тип артефакта")
        updates = self.require_list(art, "updates", "$.artifacts.ART-137")
        ideas: dict[str, dict[str, Any]] = {}
        for index, idea in enumerate(updates):
            path = f"$.artifacts.ART-137.updates[{index}]"
            if not isinstance(idea, dict):
                self.error(path, "ожидался объект")
                continue
            idea_id = self.require_string(idea, "idea_id", path)
            if idea_id in ideas:
                self.error(f"{path}.idea_id", "дублирующийся ИД")
            ideas[idea_id] = idea
            self.require_string(idea, "idea_version", path)
            if str(idea.get("origin_atom")) != "054":
                self.error(f"{path}.origin_atom", "ожидалось '054'")
            branch_ref = self.require_string(idea, "origin_branch_ref", path)
            branch = branches.get(branch_ref)
            if branch is None:
                self.error(f"{path}.origin_branch_ref", "неизвестная ветвь АРТ-170")
            elif branch.get("coverage_status") != "applied":
                self.error(f"{path}.origin_branch_ref", "идея должна происходить из applied-ветви")
            for key in (
                "parent_solution_ref",
                "original_formulation",
                "normalized_formulation",
                "desired_improvement",
                "preserved_function",
                "exact_change",
                "expected_mechanism",
                "provenance",
            ):
                self.require_string(idea, key, path)
            for key in (
                "components",
                "interfaces",
                "resources",
                "mandatory_conditions",
                "conflicts",
                "assumptions",
                "unknowns",
                "route_refs",
            ):
                self.require_list(idea, key, path)
            if idea.get("technical_validity") not in TECHNICAL_VALIDITIES:
                self.error(f"{path}.technical_validity", "недопустимый технический статус")
            status = idea.get("idea_status")
            if status not in IDEA_STATUSES:
                self.error(f"{path}.idea_status", "недопустимый статус идеи")
            if status == "accepted":
                gate_ref = idea.get("acceptance_gate_ref")
                gate = gates.get(gate_ref, {})
                if gate.get("status") not in {"approved", "accepted", "conditional"}:
                    self.error(f"{path}.acceptance_gate_ref", "accepted требует разрешённый human gate")
            for route_ref in idea.get("route_refs", []):
                if route_ref not in routes:
                    self.error(f"{path}.route_refs", f"неизвестный маршрут {route_ref!r}")
        for branch_id, branch in branches.items():
            idea_ref = branch.get("idea_ref")
            if idea_ref is not None and idea_ref not in ideas:
                self.error(
                    f"$.artifacts.ART-170.branches[{branch_id}].idea_ref",
                    "ссылка не разрешается в АРТ-137",
                )
        return ideas

    def _validate_art171(
        self,
        artifacts: dict[str, Any],
        ideas: dict[str, dict[str, Any]],
        complete: bool,
    ) -> None:
        art = self.require_object(artifacts, "ART-171", "$.artifacts")
        if art.get("artifact_type") != "ПАКЕТ_СИСТЕМАТИЧЕСКОЙ_МОДИФИКАЦИИ":
            self.error("$.artifacts.ART-171.artifact_type", "неверный тип артефакта")
        if str(art.get("schema_version")) != "0.2":
            self.error("$.artifacts.ART-171.schema_version", "ожидалась версия схемы '0.2'")
        self.require_string(art, "version", "$.artifacts.ART-171")
        self.require_string(art, "summary", "$.artifacts.ART-171")
        if not isinstance(art.get("coverage_summary"), dict):
            self.error("$.artifacts.ART-171.coverage_summary", "ожидался объект")
        if not isinstance(art.get("technical_validity_distribution"), dict):
            self.error("$.artifacts.ART-171.technical_validity_distribution", "ожидался объект")
        non_claims = set(self.require_list(art, "non_claims", "$.artifacts.ART-171"))
        missing = sorted(NON_CLAIMS - non_claims)
        if missing:
            self.error("$.artifacts.ART-171.non_claims", f"не хватает ограничений вывода: {missing}")
        if complete and not ideas and not nonempty_string(art.get("negative_result_reason")):
            self.error(
                "$.artifacts.ART-171.negative_result_reason",
                "завершённый проход без идей требует объяснения отрицательного результата",
            )

    def _validate_completion(
        self,
        status: str,
        parent: dict[str, Any],
        branches: dict[str, dict[str, Any]],
        ideas: dict[str, dict[str, Any]],
        gates: dict[str, dict[str, Any]],
    ) -> None:
        complete = status in {"complete_candidate", "complete_accepted"}
        if complete and not branches:
            self.error("$.status", "завершённый проход требует ветви АРТ-170")
        pending_required = [
            gate_id
            for gate_id, gate in gates.items()
            if gate.get("required") is True and gate.get("status") == "pending"
        ]
        if complete and pending_required:
            self.error("$.human_gates", f"есть ожидающие обязательные решения: {pending_required}")
        if status == "complete_accepted":
            accepted_ideas = [idea for idea in ideas.values() if idea.get("idea_status") == "accepted"]
            if not accepted_ideas:
                self.error("$.status", "complete_accepted требует хотя бы одну accepted-идею")
            if not any(gate.get("status") in {"approved", "accepted", "conditional"} for gate in gates.values()):
                self.error("$.status", "complete_accepted требует прослеживаемый human gate")
        if status == "complete_candidate" and any(
            idea.get("idea_status") == "accepted" for idea in ideas.values()
        ):
            self.warning("$.status", "пакет содержит accepted-идею, но общий статус остаётся candidate")
        if complete and not nonempty_string(parent.get("core_provenance")):
            self.error("$.parent_solution.core_provenance", "завершённый проход требует происхождение ядра")

    def result(self) -> dict[str, Any]:
        return {
            "valid": not self.errors,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="JSON-пакет АТОМА-054")
    parser.add_argument("--strict", action="store_true", help="считать предупреждения ошибками")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(json.dumps({"valid": False, "errors": ["файл не найден"], "warnings": []}, ensure_ascii=False))
        return 2
    except json.JSONDecodeError as exc:
        print(
            json.dumps(
                {"valid": False, "errors": [f"некорректный JSON: {exc}"], "warnings": []},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    result = Validator(data, strict=args.strict).validate()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
