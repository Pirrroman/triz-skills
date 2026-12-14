#!/usr/bin/env python3
"""Проверить машиночитаемый пакет АТОМА-060 версии 0.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


AXES = {"technical", "economic_resource", "organizational"}
EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
EXECUTION_MODES = {"ai-led-analytical-human-gated"}
EXECUTION_STATUSES = {
    "qualifying",
    "drafting_specification",
    "awaiting_specification_gate",
    "calculating",
    "awaiting_evidence_gate",
    "countercheck",
    "review_pending_human_gate",
    "complete_approved",
    "blocked",
}
APPROVAL_STATUSES = {"pending", "approved", "rejected"}
CRITERION_OBLIGATORINESS = {"hard_gate", "condition", "diagnostic"}
FEASIBILITY_STATUSES = {
    "feasible_current_basis",
    "conditionally_feasible",
    "infeasible_current_conditions",
    "insufficient_data",
}
STATUS_STRENGTH = {
    "infeasible_current_conditions": 0,
    "insufficient_data": 1,
    "conditionally_feasible": 2,
    "feasible_current_basis": 3,
}
EPISTEMIC_STATUSES = {
    "observed_fact",
    "measured_data",
    "documented_fact",
    "calculated_model",
    "expert_judgment",
    "assumption",
    "unknown",
}
GAP_TYPES = {
    "known_blocker",
    "conditional_gap",
    "evidence_gap",
    "missing_resource",
    "missing_competence",
    "process_gap",
    "cost_gap",
    "technical_gap",
    "external_hard_gate",
    "other",
}
GAP_STATUSES = {"open", "in_progress", "closed", "accepted_constraint", "not_applicable"}
COUNTERCHECK_STATUSES = {"confirmed", "refuted", "needs_data", "accepted_alternative"}
ROUTE_ATOMS = {
    "016",
    "031",
    "035",
    *{f"{value:03d}" for value in range(41, 58)},
    "061",
    "062",
    "063",
    "064",
    "065",
    "066",
    "067",
    "068",
    "069",
    "085",
}
FORBIDDEN_KEYS = {
    "overall_score",
    "feasibility_score",
    "feasibility_percentage",
    "weighted_total",
    "compensated_score",
    "roi",
    "npv",
    "irr",
    "payback_period",
    "risk_probability",
    "monte_carlo",
    "generated_legal_opinion",
    "synthetic_test_result",
    "synthetic_pilot_result",
    "winning_option",
    "final_implementation_decision",
}


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def require_dict(self, value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            self.error(path, "ожидался объект")
            return {}
        return value

    def require_list(self, value: Any, path: str) -> list[Any]:
        if not isinstance(value, list):
            self.error(path, "ожидался массив")
            return []
        return value

    def require_text(self, obj: dict[str, Any], key: str, path: str) -> str:
        value = obj.get(key)
        if not isinstance(value, str) or not value.strip():
            self.error(f"{path}.{key}", "требуется непустая строка")
            return ""
        return value.strip()

    def require_bool(self, obj: dict[str, Any], key: str, path: str) -> bool | None:
        value = obj.get(key)
        if not isinstance(value, bool):
            self.error(f"{path}.{key}", "ожидалось логическое значение")
            return None
        return value

    def validate(self, payload: Any) -> None:
        root = self.require_dict(payload, "$")
        if str(root.get("atom_id")) != "060":
            self.error("$.atom_id", "ожидалось значение '060'")
        if str(root.get("atom_version")) != "0.2":
            self.error("$.atom_version", "ожидалась версия '0.2'")

        context = root.get("execution_context")
        mode = root.get("execution_mode")
        status = root.get("execution_status")
        if context not in EXECUTION_CONTEXTS:
            self.error("$.execution_context", f"допустимо: {sorted(EXECUTION_CONTEXTS)}")
        if mode not in EXECUTION_MODES:
            self.error("$.execution_mode", f"допустимо: {sorted(EXECUTION_MODES)}")
        if status not in EXECUTION_STATUSES:
            self.error("$.execution_status", "неизвестное состояние исполнения")

        task = self.require_dict(root.get("task_context"), "$.task_context")
        self._validate_task(task, context)
        gates = self.require_dict(root.get("human_gates"), "$.human_gates")
        self._validate_gates(gates, status)

        criteria: dict[str, dict[str, Any]] = {}
        assessment_id = ""
        art_185_value = root.get("art_185")
        if status not in {"qualifying", "blocked"} or art_185_value is not None:
            art_185 = self.require_dict(art_185_value, "$.art_185")
            assessment_id, criteria = self._validate_art_185(art_185, task)

        results: dict[str, dict[str, Any]] = {}
        art_186_value = root.get("art_186")
        if art_186_value is not None:
            art_186 = self.require_dict(art_186_value, "$.art_186")
            results = self._validate_art_186(art_186, assessment_id, criteria, status)
        elif status in {
            "calculating",
            "awaiting_evidence_gate",
            "countercheck",
            "review_pending_human_gate",
            "complete_approved",
        }:
            self.error("$.art_186", f"статус {status} требует ART-186")

        gaps: dict[str, dict[str, Any]] = {}
        art_187_value = root.get("art_187")
        if art_187_value is not None:
            art_187 = self.require_dict(art_187_value, "$.art_187")
            gaps = self._validate_art_187(art_187, assessment_id, criteria)
        elif status in {
            "calculating",
            "awaiting_evidence_gate",
            "countercheck",
            "review_pending_human_gate",
            "complete_approved",
        }:
            self.error("$.art_187", f"статус {status} требует ART-187, даже если реестр пуст")

        art_188_value = root.get("art_188")
        if art_188_value is not None:
            art_188 = self.require_dict(art_188_value, "$.art_188")
            self._validate_art_188(art_188, assessment_id, criteria, results, gaps, gates, status)
        elif status in {"review_pending_human_gate", "complete_approved"}:
            self.error("$.art_188", f"статус {status} требует ART-188")

        self._validate_gap_coverage(criteria, results, gaps, status)
        routes = self.require_list(root.get("planned_routes"), "$.planned_routes")
        self._validate_routes(routes, "$.planned_routes", gaps)
        limitations = self.require_list(root.get("limitations"), "$.limitations")
        if not limitations:
            self.warn("$.limitations", "ограничения не указаны")
        telemetry = self.require_dict(root.get("telemetry"), "$.telemetry")
        if status == "complete_approved" and not telemetry:
            self.warn("$.telemetry", "завершённый пакет не содержит телеметрию")

        self._scan_forbidden(root, "$")

    def _validate_task(self, task: dict[str, Any], context: Any) -> None:
        self.require_text(task, "context_id", "$.task_context")
        self.require_text(task, "decision_informed", "$.task_context")
        self.require_text(task, "decision_owner_role", "$.task_context")
        solution_ref = self.require_text(task, "solution_ref", "$.task_context")
        self.require_text(task, "solution_version", "$.task_context")
        input_refs = self.require_list(task.get("input_refs"), "$.task_context.input_refs")
        if not input_refs:
            self.error("$.task_context.input_refs", "нужна хотя бы одна входная ссылка")
        required = self.require_dict(task.get("required_state"), "$.task_context.required_state")
        for key in ("function", "environment", "scale", "deadline"):
            self.require_text(required, key, "$.task_context.required_state")
        self.require_list(task.get("constraints"), "$.task_context.constraints")

        if context == "system_project":
            normalized = {self._normalize_ref(value) for value in input_refs}
            if not any(value in normalized for value in {"ART-001", "ART-133", "ART-134"}):
                self.error("$.task_context.input_refs", "system_project требует один из ART-001/133/134")
            for required_ref in ("ART-178", "ART-179", "ART-180"):
                if required_ref not in normalized:
                    self.error("$.task_context.input_refs", f"system_project требует {required_ref}")
            for value in range(117, 124):
                required_ref = f"ART-{value:03d}"
                if required_ref not in normalized:
                    self.error("$.task_context.input_refs", f"system_project требует {required_ref}")
            solution_norm = self._normalize_ref(solution_ref)
            allowed_solution_refs = {"ART-137", *{f"ART-{value:03d}" for value in range(165, 178)}}
            if solution_norm not in allowed_solution_refs:
                self.error("$.task_context.solution_ref", "system_project требует ART-137 или ART-165–177")

    def _validate_gates(self, gates: dict[str, Any], status: Any) -> None:
        gate_names = ("specification_approval", "evidence_confirmation", "final_review")
        parsed: dict[str, dict[str, Any]] = {}
        for name in gate_names:
            gate = self.require_dict(gates.get(name), f"$.human_gates.{name}")
            parsed[name] = gate
            if gate.get("status") not in APPROVAL_STATUSES:
                self.error(f"$.human_gates.{name}.status", f"допустимо: {sorted(APPROVAL_STATUSES)}")
            self.require_text(gate, "approver_role", f"$.human_gates.{name}")
            if gate.get("status") == "approved":
                self.require_text(gate, "decision_source", f"$.human_gates.{name}")

        spec = parsed.get("specification_approval", {})
        evidence = parsed.get("evidence_confirmation", {})
        final = parsed.get("final_review", {})
        after_spec = {
            "calculating",
            "awaiting_evidence_gate",
            "countercheck",
            "review_pending_human_gate",
            "complete_approved",
        }
        after_evidence = {"countercheck", "review_pending_human_gate", "complete_approved"}
        if status in after_spec and spec.get("status") != "approved":
            self.error("$.human_gates.specification_approval.status", f"статус {status} требует approved")
        if status in after_evidence and evidence.get("status") != "approved":
            self.error("$.human_gates.evidence_confirmation.status", f"статус {status} требует approved")
        if status == "awaiting_specification_gate" and spec.get("status") != "pending":
            self.error("$.human_gates.specification_approval.status", "awaiting_specification_gate требует pending")
        if status == "awaiting_evidence_gate" and evidence.get("status") != "pending":
            self.error("$.human_gates.evidence_confirmation.status", "awaiting_evidence_gate требует pending")
        if status == "review_pending_human_gate" and final.get("status") != "pending":
            self.error("$.human_gates.final_review.status", "review_pending_human_gate требует pending")
        if status == "complete_approved" and final.get("status") != "approved":
            self.error("$.human_gates.final_review.status", "complete_approved требует approved")

    def _validate_art_185(
        self, art: dict[str, Any], task: dict[str, Any]
    ) -> tuple[str, dict[str, dict[str, Any]]]:
        self._validate_artifact_header(art, "ART-185", "$.art_185")
        assessment_id = self.require_text(art, "assessment_id", "$.art_185")
        if art.get("solution_ref") != task.get("solution_ref"):
            self.error("$.art_185.solution_ref", "не совпадает с task_context.solution_ref")
        if art.get("solution_version") != task.get("solution_version"):
            self.error("$.art_185.solution_version", "не совпадает с task_context.solution_version")
        axes = set(self.require_list(art.get("axes"), "$.art_185.axes"))
        if axes != AXES:
            self.error("$.art_185.axes", f"требуются ровно три оси: {sorted(AXES)}")
        criteria_list = self.require_list(art.get("criteria"), "$.art_185.criteria")
        criteria: dict[str, dict[str, Any]] = {}
        axis_counts = {axis: 0 for axis in AXES}
        for index, raw in enumerate(criteria_list):
            path = f"$.art_185.criteria[{index}]"
            criterion = self.require_dict(raw, path)
            criterion_id = self.require_text(criterion, "criterion_id", path)
            if criterion_id in criteria:
                self.error(f"{path}.criterion_id", "дублирующийся ИД")
            criteria[criterion_id] = criterion
            axis = criterion.get("axis")
            if axis not in AXES:
                self.error(f"{path}.axis", f"допустимо: {sorted(AXES)}")
            else:
                axis_counts[axis] += 1
            self.require_text(criterion, "name", path)
            self.require_text(criterion, "requirement_threshold", path)
            if criterion.get("obligatoriness") not in CRITERION_OBLIGATORINESS:
                self.error(f"{path}.obligatoriness", f"допустимо: {sorted(CRITERION_OBLIGATORINESS)}")
            for key in ("threshold_source", "evidence_class", "verification_method", "units", "owner_role"):
                self.require_text(criterion, key, path)
        for axis, count in axis_counts.items():
            if count == 0:
                self.error("$.art_185.criteria", f"нет критерия оси {axis}")
        if art.get("integration_rule") != "gate_logic_no_compensation":
            self.error("$.art_185.integration_rule", "ожидалось gate_logic_no_compensation")
        if art.get("unknown_policy") != "preserve_insufficient_data":
            self.error("$.art_185.unknown_policy", "ожидалось preserve_insufficient_data")
        self.require_list(art.get("deterministic_calculation_plan"), "$.art_185.deterministic_calculation_plan")
        self.require_list(art.get("machine_countercheck_plan"), "$.art_185.machine_countercheck_plan")
        return assessment_id, criteria

    def _validate_art_186(
        self,
        art: dict[str, Any],
        assessment_id: str,
        criteria: dict[str, dict[str, Any]],
        status: Any,
    ) -> dict[str, dict[str, Any]]:
        self._validate_artifact_header(art, "ART-186", "$.art_186")
        if art.get("assessment_id") != assessment_id:
            self.error("$.art_186.assessment_id", "не совпадает с ART-185")
        raw_results = self.require_list(art.get("criteria_results"), "$.art_186.criteria_results")
        results: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(raw_results):
            path = f"$.art_186.criteria_results[{index}]"
            result = self.require_dict(raw, path)
            criterion_id = self.require_text(result, "criterion_id", path)
            if criterion_id not in criteria:
                self.error(f"{path}.criterion_id", "нет такого критерия в ART-185")
            if criterion_id in results:
                self.error(f"{path}.criterion_id", "дублирующийся результат")
            results[criterion_id] = result
            evidence_refs = self.require_list(result.get("evidence_refs"), f"{path}.evidence_refs")
            epistemic = result.get("epistemic_status")
            if epistemic not in EPISTEMIC_STATUSES:
                self.error(f"{path}.epistemic_status", f"допустимо: {sorted(EPISTEMIC_STATUSES)}")
            self.require_text(result, "units", path)
            self.require_list(result.get("assumptions"), f"{path}.assumptions")
            feasibility_status = result.get("status")
            if feasibility_status not in FEASIBILITY_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(FEASIBILITY_STATUSES)}")
            self.require_text(result, "rationale", path)
            self.require_text(result, "sensitivity", path)
            self.require_bool(result, "human_confirmed", path)
            if feasibility_status != "insufficient_data":
                if not evidence_refs:
                    self.error(f"{path}.evidence_refs", "статус требует доказательное основание")
                self.require_text(result, "method_ref", path)
                if result.get("result") is None:
                    self.error(f"{path}.result", "статус требует результат")
            if epistemic == "expert_judgment" and feasibility_status == "feasible_current_basis":
                self.warn(path, "экспертное суждение не должно заменять более прямой расчёт/измерение")
        if status == "complete_approved":
            missing = sorted(set(criteria) - set(results))
            if missing:
                self.error("$.art_186.criteria_results", f"нет результатов критериев: {missing}")
            for criterion_id, criterion in criteria.items():
                result = results.get(criterion_id)
                if criterion.get("obligatoriness") == "hard_gate" and result and result.get("human_confirmed") is not True:
                    self.error(
                        f"$.art_186.criteria_results[{criterion_id}].human_confirmed",
                        "завершённый обязательный критерий требует человеческого подтверждения",
                    )
        return results

    def _validate_art_187(
        self,
        art: dict[str, Any],
        assessment_id: str,
        criteria: dict[str, dict[str, Any]],
    ) -> dict[str, dict[str, Any]]:
        self._validate_artifact_header(art, "ART-187", "$.art_187")
        if art.get("assessment_id") != assessment_id:
            self.error("$.art_187.assessment_id", "не совпадает с ART-185")
        raw_gaps = self.require_list(art.get("gaps"), "$.art_187.gaps")
        gaps: dict[str, dict[str, Any]] = {}
        for index, raw in enumerate(raw_gaps):
            path = f"$.art_187.gaps[{index}]"
            gap = self.require_dict(raw, path)
            gap_id = self.require_text(gap, "gap_id", path)
            if gap_id in gaps:
                self.error(f"{path}.gap_id", "дублирующийся ИД")
            gaps[gap_id] = gap
            criterion_id = self.require_text(gap, "criterion_id", path)
            if criterion_id not in criteria:
                self.error(f"{path}.criterion_id", "нет такого критерия в ART-185")
            if gap.get("gap_type") not in GAP_TYPES:
                self.error(f"{path}.gap_type", f"допустимо: {sorted(GAP_TYPES)}")
            for key in ("description", "transition_condition", "owner_role", "deadline"):
                self.require_text(gap, key, path)
            self.require_list(gap.get("basis_refs"), f"{path}.basis_refs")
            route_atom = str(gap.get("route_atom", ""))
            if route_atom not in ROUTE_ATOMS:
                self.error(f"{path}.route_atom", f"допустимо: {sorted(ROUTE_ATOMS)}")
            gap_status = gap.get("status")
            if gap_status not in GAP_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(GAP_STATUSES)}")
            if gap_status == "closed":
                self.require_text(gap, "closure_evidence", path)
                self.require_text(gap, "human_decision", path)
        return gaps

    def _validate_art_188(
        self,
        art: dict[str, Any],
        assessment_id: str,
        criteria: dict[str, dict[str, Any]],
        results: dict[str, dict[str, Any]],
        gaps: dict[str, dict[str, Any]],
        gates: dict[str, Any],
        status: Any,
    ) -> None:
        self._validate_artifact_header(art, "ART-188", "$.art_188")
        if art.get("assessment_id") != assessment_id:
            self.error("$.art_188.assessment_id", "не совпадает с ART-185")
        axis_statuses = self.require_dict(art.get("axis_statuses"), "$.art_188.axis_statuses")
        if set(axis_statuses) != AXES:
            self.error("$.art_188.axis_statuses", f"требуются ровно три оси: {sorted(AXES)}")
        for axis in AXES:
            if axis_statuses.get(axis) not in FEASIBILITY_STATUSES:
                self.error(f"$.art_188.axis_statuses.{axis}", f"допустимо: {sorted(FEASIBILITY_STATUSES)}")
        overall = art.get("overall_status")
        if overall not in FEASIBILITY_STATUSES:
            self.error("$.art_188.overall_status", f"допустимо: {sorted(FEASIBILITY_STATUSES)}")

        self._validate_axis_logic(axis_statuses, overall, criteria, results)
        blockers = set(self.require_list(art.get("mandatory_blockers"), "$.art_188.mandatory_blockers"))
        unknowns = set(self.require_list(art.get("mandatory_unknowns"), "$.art_188.mandatory_unknowns"))
        expected_blockers = {
            criterion_id
            for criterion_id, result in results.items()
            if criteria.get(criterion_id, {}).get("obligatoriness") == "hard_gate"
            and result.get("status") == "infeasible_current_conditions"
        }
        expected_unknowns = {
            criterion_id
            for criterion_id, result in results.items()
            if criteria.get(criterion_id, {}).get("obligatoriness") == "hard_gate"
            and result.get("status") == "insufficient_data"
        }
        if blockers != expected_blockers:
            self.error("$.art_188.mandatory_blockers", f"ожидалось: {sorted(expected_blockers)}")
        if unknowns != expected_unknowns:
            self.error("$.art_188.mandatory_unknowns", f"ожидалось: {sorted(expected_unknowns)}")

        self.require_list(art.get("calculation_refs"), "$.art_188.calculation_refs")
        gap_refs = set(self.require_list(art.get("gap_refs"), "$.art_188.gap_refs"))
        unknown_gap_refs = gap_refs - set(gaps)
        if unknown_gap_refs:
            self.error("$.art_188.gap_refs", f"неизвестные gap_id: {sorted(unknown_gap_refs)}")
        countercheck = self.require_list(art.get("machine_countercheck"), "$.art_188.machine_countercheck")
        if status == "complete_approved" and not countercheck:
            self.error("$.art_188.machine_countercheck", "завершённый пакет требует отдельный машинный проверочный проход")
        for index, raw in enumerate(countercheck):
            path = f"$.art_188.machine_countercheck[{index}]"
            issue = self.require_dict(raw, path)
            self.require_text(issue, "issue_id", path)
            self.require_text(issue, "assertion", path)
            if issue.get("status") not in COUNTERCHECK_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(COUNTERCHECK_STATUSES)}")
            basis = self.require_list(issue.get("basis_refs"), f"{path}.basis_refs")
            if issue.get("status") in {"confirmed", "refuted"} and not basis:
                self.error(f"{path}.basis_refs", "подтверждённый/опровергнутый вывод требует основания")
        limitations = self.require_list(art.get("limitations"), "$.art_188.limitations")
        if not limitations:
            self.error("$.art_188.limitations", "итоговый пакет требует ограничения")
        routes = self.require_list(art.get("routes"), "$.art_188.routes")
        self._validate_routes(routes, "$.art_188.routes", gaps)
        approval = self.require_dict(art.get("human_approval"), "$.art_188.human_approval")
        if approval.get("status") not in APPROVAL_STATUSES:
            self.error("$.art_188.human_approval.status", f"допустимо: {sorted(APPROVAL_STATUSES)}")
        if approval.get("status") == "approved":
            self.require_text(approval, "decision_source", "$.art_188.human_approval")
        if status == "complete_approved":
            if approval.get("status") != "approved":
                self.error("$.art_188.human_approval.status", "complete_approved требует approved")
            final_gate = self.require_dict(gates.get("final_review"), "$.human_gates.final_review")
            if approval.get("decision_source") != final_gate.get("decision_source"):
                self.error("$.art_188.human_approval.decision_source", "не совпадает с human_gates.final_review")

    def _validate_gap_coverage(
        self,
        criteria: dict[str, dict[str, Any]],
        results: dict[str, dict[str, Any]],
        gaps: dict[str, dict[str, Any]],
        status: Any,
    ) -> None:
        if status not in {"countercheck", "review_pending_human_gate", "complete_approved"}:
            return
        covered = {str(gap.get("criterion_id")) for gap in gaps.values()}
        for criterion_id, result in results.items():
            criterion = criteria.get(criterion_id, {})
            if criterion.get("obligatoriness") == "diagnostic":
                continue
            if result.get("status") != "feasible_current_basis" and criterion_id not in covered:
                self.error("$.art_187.gaps", f"критерий {criterion_id} требует разрыв и условие перехода")

    def _validate_axis_logic(
        self,
        axis_statuses: dict[str, Any],
        overall: Any,
        criteria: dict[str, dict[str, Any]],
        results: dict[str, dict[str, Any]],
    ) -> None:
        for axis in AXES:
            limiting_results = [
                result.get("status")
                for criterion_id, result in results.items()
                if criteria.get(criterion_id, {}).get("axis") == axis
                and criteria.get(criterion_id, {}).get("obligatoriness") != "diagnostic"
                and result.get("status") in STATUS_STRENGTH
            ]
            axis_status = axis_statuses.get(axis)
            if limiting_results and axis_status in STATUS_STRENGTH:
                maximum_allowed = min(STATUS_STRENGTH[value] for value in limiting_results)
                if STATUS_STRENGTH[axis_status] > maximum_allowed:
                    self.error(
                        f"$.art_188.axis_statuses.{axis}",
                        "статус сильнее ограничивающего обязательного критерия",
                    )
        valid_axis_values = [value for value in axis_statuses.values() if value in STATUS_STRENGTH]
        if valid_axis_values and overall in STATUS_STRENGTH:
            maximum_allowed = min(STATUS_STRENGTH[value] for value in valid_axis_values)
            if STATUS_STRENGTH[overall] > maximum_allowed:
                self.error("$.art_188.overall_status", "общий статус сильнее ограничивающей оси")

    def _validate_routes(
        self, routes: list[Any], path: str, gaps: dict[str, dict[str, Any]]
    ) -> None:
        for index, raw in enumerate(routes):
            item_path = f"{path}[{index}]"
            route = self.require_dict(raw, item_path)
            atom_id = str(route.get("atom_id", ""))
            if atom_id not in ROUTE_ATOMS:
                self.error(f"{item_path}.atom_id", f"допустимо: {sorted(ROUTE_ATOMS)}")
            self.require_text(route, "reason", item_path)
            source_gap_ids = self.require_list(route.get("source_gap_ids"), f"{item_path}.source_gap_ids")
            unknown = {str(value) for value in source_gap_ids} - set(gaps)
            if unknown:
                self.error(f"{item_path}.source_gap_ids", f"неизвестные gap_id: {sorted(unknown)}")

    def _validate_artifact_header(self, art: dict[str, Any], artifact_id: str, path: str) -> None:
        if art.get("artifact_id") != artifact_id:
            self.error(f"{path}.artifact_id", f"ожидалось '{artifact_id}'")
        if str(art.get("schema_version")) != "0.1":
            self.error(f"{path}.schema_version", "ожидалась версия '0.1'")

    def _normalize_ref(self, value: Any) -> str:
        return str(value).strip().upper().replace("АРТ", "ART")

    def _scan_forbidden(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                normalized_key = str(key).strip().lower()
                if normalized_key in FORBIDDEN_KEYS:
                    self.error(f"{path}.{key}", "поле принадлежит соседнему атому или нарушает логику ворот")
                self._scan_forbidden(nested, f"{path}.{key}")
        elif isinstance(value, list):
            for index, nested in enumerate(value):
                self._scan_forbidden(nested, f"{path}[{index}]")


def load_payload(path: str) -> Any:
    if path == "-":
        return json.load(sys.stdin)
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_path", help="Путь к JSON или '-' для stdin")
    parser.add_argument("--strict-warnings", action="store_true", help="Считать предупреждения ошибками")
    args = parser.parse_args()

    try:
        payload = load_payload(args.json_path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2

    validator = Validator()
    validator.validate(payload)
    for warning in validator.warnings:
        print(f"WARN: {warning}")
    for error in validator.errors:
        print(f"ERROR: {error}")
    if validator.errors or (args.strict_warnings and validator.warnings):
        print(
            f"FAIL: errors={len(validator.errors)} warnings={len(validator.warnings)}",
            file=sys.stderr,
        )
        return 1
    print(f"OK: errors=0 warnings={len(validator.warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
