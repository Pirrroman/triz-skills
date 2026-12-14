#!/usr/bin/env python3
"""Validate an ATOM-015 initial-solution-hypotheses JSON package.

The validator checks structure, cross-references, epistemic labels and routing
invariants. It cannot verify that evidence is true, a mechanism is feasible,
or a named approver has the stated authority.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT_STATUSES = {
    "qualifying",
    "selecting_mode",
    "extracting_candidates",
    "forming_hypotheses",
    "mapping_assumptions",
    "challenging",
    "deduplicating",
    "pending_human_approval",
    "blocked_inputs",
    "reentry_required",
    "research_gap",
    "not_applicable",
    "blocked",
    "complete",
}
MODES = {"preselected_hypothesis", "exploratory_hypothesis_formation"}
PROFILES = {"standalone", "pb001_disrupt"}
INPUT_APPLICABILITY = {"applicable", "not_applicable", "already_covered_equivalently", "unknown"}
INPUT_USAGE = {"base_frame", "preferred_input", "conditional_input", "context_only", "not_used"}
ORIGIN_TYPES = {
    "input_evidence",
    "source_position",
    "analytical_hypothesis",
    "analogy",
    "participant_proposal",
    "assumption",
}
HYPOTHESIS_STATUSES = {
    "candidate",
    "needs_clarification",
    "blocked_by_conditions",
    "routed",
    "removed",
}
CRITICALITIES = {"critical", "material", "exploratory"}
COMPLETENESS_GAPS = {
    "missing_actor_or_side",
    "missing_job_or_progress",
    "missing_intervention",
    "missing_mechanism",
    "missing_expected_result",
    "missing_counterhypothesis",
}
ASSUMPTION_TYPES = {
    "mechanism",
    "behavior_and_adoption",
    "technical_feasibility",
    "organizational",
    "economic_resource",
    "legal_ethical",
    "external_dependency",
    "side_effect",
    "other_defined",
}
ASSUMPTION_STATUSES = {
    "condition_from_art117",
    "solution_specific_assumption",
    "unknown",
    "disputed",
}
BLOCKING_LEVELS = {"blocking", "non_blocking", "unknown", "not_applicable"}
APPROVAL_STATUSES = {
    "pending",
    "approved",
    "approved_with_changes",
    "rejected",
    "not_required",
}
APPROVED = {"approved", "approved_with_changes"}
DEDUP_DECISIONS = {"merged", "kept_separate", "removed_as_duplicate"}
ROUTING_STATUSES = {
    "open",
    "qualified_candidate",
    "blocked",
    "human_decision_required",
    "closed_by_existing_input",
}
NONCLAIMS = {
    "not_a_detailed_solution_set",
    "not_a_ranking_or_winner",
    "not_a_test_or_experiment_plan",
    "not_evidence_of_suitability",
}
FORBIDDEN_KEYS = {
    "overall_score",
    "composite_score",
    "priority_score",
    "ranking",
    "rank",
    "winner",
    "selected_solution",
    "recommended_solution",
}
DISRUPTION_CLAIMS = {
    "broad_disruption_candidate",
    "classical_disruption_hypothesis",
    "not_a_disruption_claim",
}


@dataclass(frozen=True)
class Issue:
    severity: str
    path: str
    message: str

    def render(self) -> str:
        return f"{self.severity.upper():7} {self.path}: {self.message}"


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


class Validator:
    def __init__(self, data: Any) -> None:
        self.data = data
        self.issues: list[Issue] = []
        self.complete = isinstance(data, dict) and data.get("status") == "complete"
        self.ids: dict[str, str] = {}
        self.hypothesis_ids: set[str] = set()
        self.active_hypothesis_ids: set[str] = set()
        self.assumption_ids: set[str] = set()

    def error(self, path: str, message: str) -> None:
        self.issues.append(Issue("error", path, message))

    def warn(self, path: str, message: str) -> None:
        self.issues.append(Issue("warning", path, message))

    def incomplete(self, path: str, message: str) -> None:
        (self.error if self.complete else self.warn)(path, message)

    def require_dict(self, parent: dict[str, Any], key: str, path: str) -> dict[str, Any]:
        value = parent.get(key)
        if not isinstance(value, dict):
            self.error(f"{path}.{key}", "ожидается объект")
            return {}
        return value

    def require_list(self, parent: dict[str, Any], key: str, path: str) -> list[Any]:
        value = parent.get(key)
        if not isinstance(value, list):
            self.error(f"{path}.{key}", "ожидается массив")
            return []
        return value

    def require_text(self, parent: dict[str, Any], key: str, path: str) -> str:
        value = parent.get(key)
        if not nonempty(value):
            self.incomplete(f"{path}.{key}", "требуется непустой текст")
            return ""
        return value.strip()

    def add_id(self, value: Any, path: str) -> str:
        if not nonempty(value):
            self.error(path, "требуется устойчивый ИД")
            return ""
        value = value.strip()
        if value in self.ids:
            self.error(path, f"дублирует ИД из {self.ids[value]}")
        else:
            self.ids[value] = path
        return value

    def check_enum(self, value: Any, allowed: set[str], path: str) -> None:
        if value not in allowed:
            self.error(path, f"недопустимое значение {value!r}; ожидается одно из {sorted(allowed)}")

    def check_approval(self, value: Any, path: str, required_for_complete: bool = False) -> None:
        if not isinstance(value, dict):
            (self.error if required_for_complete and self.complete else self.warn)(
                path, "ожидается объект человеческого решения"
            )
            return
        status = value.get("status")
        if status not in APPROVAL_STATUSES:
            self.error(f"{path}.status", "недопустимый статус человеческого решения")
        if required_for_complete and self.complete and status not in APPROVED:
            self.error(f"{path}.status", "для complete требуется approved или approved_with_changes")
        if status in APPROVED:
            for key in ("approver", "role", "date", "rationale"):
                if not nonempty(value.get(key)):
                    self.error(f"{path}.{key}", "обязательно для утверждённого решения")
        if required_for_complete and self.complete:
            if not nonempty(value.get("portfolio_boundary_decision")):
                self.error(f"{path}.portfolio_boundary_decision", "требуется решение по границе портфеля")
            if value.get("residual_uncertainty_accepted") is not True:
                self.error(
                    f"{path}.residual_uncertainty_accepted",
                    "для complete требуется явное принятие остаточной неопределённости",
                )

    def walk_forbidden_keys(self, value: Any, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}"
                if key in FORBIDDEN_KEYS:
                    self.error(child_path, "скрытое ранжирование или финальный выбор запрещены в АТОМЕ-015")
                self.walk_forbidden_keys(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                self.walk_forbidden_keys(child, f"{path}[{index}]")

    def validate(self) -> list[Issue]:
        if not isinstance(self.data, dict):
            return [Issue("error", "$", "корень JSON должен быть объектом")]
        self.walk_forbidden_keys(self.data)
        self.validate_root()
        return self.issues

    def validate_root(self) -> None:
        root = self.data
        if root.get("schema_version") != "0.2":
            self.error("$.schema_version", "ожидается схема 0.2")
        if root.get("atom") != "015":
            self.error("$.atom", "ожидается АТОМ 015")
        self.check_enum(root.get("status"), ROOT_STATUSES, "$.status")
        self.check_enum(root.get("mode"), MODES, "$.mode")
        self.check_enum(root.get("execution_profile"), PROFILES, "$.execution_profile")

        context = self.require_dict(root, "execution_context", "$")
        art_129 = self.require_dict(root, "art_129", "$")
        art_130 = self.require_dict(root, "art_130", "$")
        art_131 = self.require_dict(root, "art_131", "$")

        self.validate_context(context)
        expected_assumption_refs = self.validate_art_129(art_129)
        self.validate_art_130(art_130)
        self.validate_art_131(art_131)

        for ref in sorted(expected_assumption_refs - self.assumption_ids):
            self.error("$.art_129.hypotheses[].assumption_refs", f"неизвестная ссылка на предпосылку {ref!r}")

    def validate_context(self, context: dict[str, Any]) -> None:
        path = "$.execution_context"
        for key in ("run_id", "analysis_date", "purpose", "supported_decision", "owner"):
            self.require_text(context, key, path)
        frame = self.require_dict(context, "frame", path)
        for key in ("id", "version"):
            self.require_text(frame, key, f"{path}.frame")
        approval = frame.get("approval_status")
        if approval not in {"approved", "approved_with_changes", "pending", "rejected"}:
            self.error(f"{path}.frame.approval_status", "недопустимый статус рамки")
        if self.complete and approval not in APPROVED:
            self.error(f"{path}.frame.approval_status", "для complete рамка должна быть утверждена")
        if approval in APPROVED:
            for key in ("approved_by", "approval_date"):
                if not nonempty(frame.get(key)):
                    self.error(f"{path}.frame.{key}", "обязательно для утверждённой рамки")

        inputs = self.require_list(context, "input_artifacts", path)
        for index, item in enumerate(inputs):
            item_path = f"{path}.input_artifacts[{index}]"
            if not isinstance(item, dict):
                self.error(item_path, "ожидается объект входного артефакта")
                continue
            for key in ("artifact_id", "version", "applicability", "usage", "source"):
                self.require_text(item, key, item_path)
            self.check_enum(item.get("applicability"), INPUT_APPLICABILITY, f"{item_path}.applicability")
            self.check_enum(item.get("usage"), INPUT_USAGE, f"{item_path}.usage")
            if item.get("usage") == "required" and item.get("artifact_id") in {
                "АРТ-116",
                "АРТ-119",
                "АРТ-123",
                "АРТ-128",
            }:
                self.error(f"{item_path}.usage", "предпочтительный вход 011–014 нельзя превращать в required")

        candidates = self.require_list(context, "preselected_candidates", path)
        if self.data.get("mode") == "preselected_hypothesis" and not candidates:
            self.incomplete(f"{path}.preselected_candidates", "в этом режиме нужен исходный кандидат")
        for index, candidate in enumerate(candidates):
            candidate_path = f"{path}.preselected_candidates[{index}]"
            if not isinstance(candidate, dict):
                self.error(candidate_path, "ожидается объект")
                continue
            for key in ("id", "author_or_source", "original_text"):
                self.require_text(candidate, key, candidate_path)

        for key in ("limitations", "open_questions"):
            self.require_list(context, key, path)

    def validate_art_129(self, art: dict[str, Any]) -> set[str]:
        path = "$.art_129"
        if art.get("artifact_id") != "АРТ-129":
            self.error(f"{path}.artifact_id", "ожидается АРТ-129")
        self.require_text(art, "version", path)
        self.require_text(art, "frame_ref", path)
        if art.get("mode") != self.data.get("mode"):
            self.error(f"{path}.mode", "должен совпадать с корневым mode")

        hypotheses = self.require_list(art, "hypotheses", path)
        if self.complete and not hypotheses:
            self.error(f"{path}.hypotheses", "для complete требуется хотя бы одна гипотеза")
        assumption_refs: set[str] = set()
        for index, hypothesis in enumerate(hypotheses):
            item_path = f"{path}.hypotheses[{index}]"
            if not isinstance(hypothesis, dict):
                self.error(item_path, "ожидается объект гипотезы")
                continue
            hypothesis_id = self.add_id(hypothesis.get("id"), f"{item_path}.id")
            if hypothesis_id:
                self.hypothesis_ids.add(hypothesis_id)
            self.require_text(hypothesis, "version", item_path)
            self.require_text(hypothesis, "frame_ref", item_path)
            self.require_text(hypothesis, "problem_or_desired_result", item_path)

            gaps_raw = self.require_list(hypothesis, "completeness_gaps", item_path)
            gaps = {gap for gap in gaps_raw if isinstance(gap, str)}
            for gap in gaps:
                self.check_enum(gap, COMPLETENESS_GAPS, f"{item_path}.completeness_gaps")
            component_rules = {
                "actor_or_side": "missing_actor_or_side",
                "job_or_progress": "missing_job_or_progress",
                "intervention_class": "missing_intervention",
                "mechanism": "missing_mechanism",
                "expected_result": "missing_expected_result",
            }
            for key, gap in component_rules.items():
                if not nonempty(hypothesis.get(key)) and gap not in gaps:
                    self.incomplete(f"{item_path}.{key}", f"требуется текст либо пробел {gap}")

            origin = self.require_dict(hypothesis, "origin", item_path)
            self.check_enum(origin.get("type"), ORIGIN_TYPES, f"{item_path}.origin.type")
            self.require_text(origin, "author_or_source", f"{item_path}.origin")
            if origin.get("type") == "input_evidence" and not nonempty(origin.get("source_ref")):
                self.error(f"{item_path}.origin.source_ref", "input_evidence требует ссылку на источник")

            basis_items = self.require_list(hypothesis, "basis_items", item_path)
            for basis_index, basis in enumerate(basis_items):
                basis_path = f"{item_path}.basis_items[{basis_index}]"
                if not isinstance(basis, dict):
                    self.error(basis_path, "ожидается объект основания")
                    continue
                self.add_id(basis.get("id"), f"{basis_path}.id")
                self.check_enum(basis.get("type"), ORIGIN_TYPES, f"{basis_path}.type")
                self.require_text(basis, "statement", basis_path)
                self.require_text(basis, "epistemic_note", basis_path)
                if basis.get("type") == "input_evidence" and not nonempty(basis.get("source_ref")):
                    self.error(f"{basis_path}.source_ref", "input_evidence требует ссылку")

            self.check_enum(hypothesis.get("criticality"), CRITICALITIES, f"{item_path}.criticality")
            self.check_enum(hypothesis.get("status"), HYPOTHESIS_STATUSES, f"{item_path}.status")
            if hypothesis_id and hypothesis.get("status") != "removed":
                self.active_hypothesis_ids.add(hypothesis_id)
            if hypothesis.get("criticality") == "critical":
                if not nonempty(hypothesis.get("alternative_mechanism_or_counterhypothesis")) and (
                    "missing_counterhypothesis" not in gaps
                ):
                    self.incomplete(
                        f"{item_path}.alternative_mechanism_or_counterhypothesis",
                        "критичная гипотеза требует альтернативный механизм либо явный пробел",
                    )

            for key in (
                "success_refs",
                "constraint_refs",
                "context_refs",
                "supporting_evidence_refs",
                "contradicting_evidence_refs",
                "unknowns",
                "assumption_refs",
                "side_effects",
                "conflicts",
            ):
                self.require_list(hypothesis, key, item_path)
            assumption_refs.update(ref for ref in as_list(hypothesis.get("assumption_refs")) if nonempty(ref))

            if hypothesis.get("status") == "removed":
                self.check_approval(hypothesis.get("human_decision"), f"{item_path}.human_decision", True)

            if self.data.get("execution_profile") == "pb001_disrupt" and hypothesis.get("status") != "removed":
                self.validate_disrupt_thesis(hypothesis.get("disrupt_thesis"), f"{item_path}.disrupt_thesis")

        dedup = self.require_list(art, "deduplication_log", path)
        for index, record in enumerate(dedup):
            item_path = f"{path}.deduplication_log[{index}]"
            if not isinstance(record, dict):
                self.error(item_path, "ожидается объект решения о дубле")
                continue
            self.add_id(record.get("id"), f"{item_path}.id")
            self.check_enum(record.get("decision"), DEDUP_DECISIONS, f"{item_path}.decision")
            refs = self.require_list(record, "source_hypothesis_refs", item_path)
            if len(refs) < 2:
                self.warn(f"{item_path}.source_hypothesis_refs", "решение о дубле обычно сравнивает минимум две записи")
            self.require_text(record, "mechanism_comparison", item_path)
            self.require_text(record, "rationale", item_path)
            if record.get("decision") in {"merged", "removed_as_duplicate"}:
                self.require_text(record, "result_hypothesis_ref", item_path)

        diversity = self.require_dict(art, "portfolio_diversity", path)
        if diversity.get("quota_policy") != "no_universal_quota":
            self.error(f"{path}.portfolio_diversity.quota_policy", "ожидается no_universal_quota")
        for key in ("dimensions_checked", "mechanism_groups", "gaps"):
            self.require_list(diversity, key, f"{path}.portfolio_diversity")
        self.require_text(diversity, "sufficiency_rationale", f"{path}.portfolio_diversity")
        self.check_approval(art.get("human_approval"), f"{path}.human_approval", True)
        return assumption_refs

    def validate_disrupt_thesis(self, thesis: Any, path: str) -> None:
        if not isinstance(thesis, dict):
            self.incomplete(path, "для pb001_disrupt требуется disrupt_thesis")
            return
        for key in ("segment_or_job", "enabling_mechanism", "incumbent_mismatch", "diffusion_or_adaptation_path"):
            self.require_text(thesis, key, path)
        self.require_list(thesis, "key_assumption_refs", path)
        self.check_enum(thesis.get("disruption_claim"), DISRUPTION_CLAIMS, f"{path}.disruption_claim")
        if thesis.get("disruption_claim") == "classical_disruption_hypothesis":
            check = self.require_dict(thesis, "classical_disruption_check", path)
            for key in ("status", "low_end_foothold", "new_market_foothold", "movement_to_mainstream"):
                self.require_text(check, key, f"{path}.classical_disruption_check")
            if check.get("status") != "assessed" and check.get("required_route") != "016":
                self.error(
                    f"{path}.classical_disruption_check.required_route",
                    "непроверенный классический claim должен маршрутизироваться через 016",
                )

    def validate_art_130(self, art: dict[str, Any]) -> None:
        path = "$.art_130"
        if art.get("artifact_id") != "АРТ-130":
            self.error(f"{path}.artifact_id", "ожидается АРТ-130")
        self.require_text(art, "version", path)
        self.require_text(art, "art_129_ref", path)
        records = self.require_list(art, "records", path)
        for index, record in enumerate(records):
            item_path = f"{path}.records[{index}]"
            if not isinstance(record, dict):
                self.error(item_path, "ожидается объект предпосылки")
                continue
            assumption_id = self.add_id(record.get("id"), f"{item_path}.id")
            if assumption_id:
                self.assumption_ids.add(assumption_id)
            refs = self.require_list(record, "hypothesis_refs", item_path)
            for ref in refs:
                if nonempty(ref) and ref not in self.hypothesis_ids:
                    self.error(f"{item_path}.hypothesis_refs", f"неизвестная гипотеза {ref!r}")
            self.require_text(record, "statement", item_path)
            self.check_enum(record.get("type"), ASSUMPTION_TYPES, f"{item_path}.type")
            self.check_enum(record.get("status"), ASSUMPTION_STATUSES, f"{item_path}.status")
            self.check_enum(record.get("blocking_level"), BLOCKING_LEVELS, f"{item_path}.blocking_level")
            if record.get("status") == "condition_from_art117" and not nonempty(record.get("condition_ref")):
                self.error(f"{item_path}.condition_ref", "условие АРТ-117/119 требует ссылку")
            for key in (
                "current_basis",
                "consequence_if_false",
                "supporting_indicator",
                "falsifying_indicator",
                "information_needed",
                "owner",
                "review_trigger",
            ):
                self.require_text(record, key, item_path)
            for key in (
                "depends_on",
                "supporting_evidence_refs",
                "contradicting_evidence_refs",
                "related_hypothesis_refs",
            ):
                self.require_list(record, key, item_path)
            route = self.require_dict(record, "recommended_route", item_path)
            if route.get("route_via") != "016":
                self.error(f"{item_path}.recommended_route.route_via", "новая работа должна маршрутизироваться через 016")
            self.require_list(route, "target_atoms", f"{item_path}.recommended_route")
            self.require_text(route, "required_result_or_evidence", f"{item_path}.recommended_route")

    def validate_art_131(self, art: dict[str, Any]) -> None:
        path = "$.art_131"
        if art.get("artifact_id") != "АРТ-131":
            self.error(f"{path}.artifact_id", "ожидается АРТ-131")
        for key in ("version", "frame_ref", "portfolio_logic", "mechanism_diversity", "deduplication_summary"):
            self.require_text(art, key, path)
        if art.get("mode") != self.data.get("mode"):
            self.error(f"{path}.mode", "должен совпадать с корневым mode")
        for key in (
            "input_versions",
            "hypothesis_refs",
            "assumption_refs",
            "critical_assumptions_and_unknowns",
            "constraint_conflicts",
            "counterevidence_and_alternatives",
            "side_effects",
            "reentry_requests",
            "routing_requests",
            "limitations",
            "explicit_nonclaims",
        ):
            self.require_list(art, key, path)

        for ref in as_list(art.get("hypothesis_refs")):
            if nonempty(ref) and ref not in self.hypothesis_ids:
                self.error(f"{path}.hypothesis_refs", f"неизвестная гипотеза {ref!r}")
        for ref in as_list(art.get("assumption_refs")):
            if nonempty(ref) and ref not in self.assumption_ids:
                self.error(f"{path}.assumption_refs", f"неизвестная предпосылка {ref!r}")

        if self.complete:
            package_hypotheses = {ref for ref in as_list(art.get("hypothesis_refs")) if nonempty(ref)}
            missing_hypotheses = self.active_hypothesis_ids - package_hypotheses
            if missing_hypotheses:
                self.error(f"{path}.hypothesis_refs", f"не включены активные гипотезы: {sorted(missing_hypotheses)}")
            package_assumptions = {ref for ref in as_list(art.get("assumption_refs")) if nonempty(ref)}
            missing_assumptions = self.assumption_ids - package_assumptions
            if missing_assumptions:
                self.error(f"{path}.assumption_refs", f"не включены предпосылки: {sorted(missing_assumptions)}")

        for index, request in enumerate(as_list(art.get("reentry_requests"))):
            item_path = f"{path}.reentry_requests[{index}]"
            if not isinstance(request, dict):
                self.error(item_path, "ожидается объект возврата")
                continue
            self.add_id(request.get("id"), f"{item_path}.id")
            target = request.get("target_atom")
            if target not in {f"{value:03d}" for value in range(8, 15)}:
                self.error(f"{item_path}.target_atom", "адресный возврат должен вести в 008–014")
            for key in ("defect_or_change", "why_material", "required_human_or_artifact_action", "current_work_status", "version_impact"):
                self.require_text(request, key, item_path)
            self.require_list(request, "affected_hypothesis_refs", item_path)

        for index, request in enumerate(as_list(art.get("routing_requests"))):
            item_path = f"{path}.routing_requests[{index}]"
            if not isinstance(request, dict):
                self.error(item_path, "ожидается объект маршрутизационного запроса")
                continue
            self.add_id(request.get("id"), f"{item_path}.id")
            for key in (
                "question_or_required_result",
                "why_needed",
                "decision_affected",
                "object_and_boundary",
                "required_evidence_or_output_class",
                "sufficiency_criterion",
                "owner",
            ):
                self.require_text(request, key, item_path)
            self.require_list(request, "source_refs", item_path)
            self.require_list(request, "candidate_target_atoms", item_path)
            if request.get("route_via") != "016":
                self.error(f"{item_path}.route_via", "ожидается маршрутизация через 016")
            self.check_enum(request.get("status"), ROUTING_STATUSES, f"{item_path}.status")

        if self.complete:
            present = {value for value in as_list(art.get("explicit_nonclaims")) if isinstance(value, str)}
            missing = NONCLAIMS - present
            if missing:
                self.error(f"{path}.explicit_nonclaims", f"не хватает обязательных оговорок: {sorted(missing)}")
        self.check_approval(art.get("human_approval"), f"{path}.human_approval", True)


def approved() -> dict[str, Any]:
    return {
        "status": "approved",
        "approver": "Владелец задачи",
        "role": "Владелец решения",
        "date": "2026-08-26",
        "rationale": "Портфель достаточен для выбора следующего маршрута.",
        "portfolio_boundary_decision": "Граница портфеля утверждена.",
        "sensitive_hypotheses_decisions": [],
        "removed_alternatives_decisions": [],
        "constraint_reconciliation_decisions": [],
        "residual_uncertainty_accepted": True,
    }


def build_example() -> dict[str, Any]:
    return {
        "schema_version": "0.2",
        "atom": "015",
        "status": "complete",
        "mode": "exploratory_hypothesis_formation",
        "execution_profile": "standalone",
        "execution_context": {
            "run_id": "RUN-015-001",
            "analysis_date": "2026-08-26",
            "purpose": "Подготовить направления решения к маршрутизации.",
            "supported_decision": "Какие неизвестности и методы нужны дальше.",
            "owner": "Владелец задачи",
            "frame": {
                "id": "АРТ-113",
                "version": "1.0",
                "approval_status": "approved",
                "approved_by": "Владелец задачи",
                "approval_date": "2026-08-26",
            },
            "input_artifacts": [
                {
                    "artifact_id": "АРТ-113",
                    "version": "1.0",
                    "applicability": "applicable",
                    "usage": "base_frame",
                    "source": "project",
                }
            ],
            "preselected_candidates": [],
            "tool_access": {"external_search": False},
            "limitations": ["Новые факты внутри 015 не собирались."],
            "open_questions": [],
        },
        "art_129": {
            "artifact_id": "АРТ-129",
            "version": "1.0",
            "frame_ref": "АРТ-113@1.0",
            "mode": "exploratory_hypothesis_formation",
            "hypotheses": [
                {
                    "id": "H-001",
                    "version": "1.0",
                    "origin": {
                        "type": "analytical_hypothesis",
                        "author_or_source": "АТОМ-015",
                        "source_ref": None,
                        "original_text": "Сократить ручной поиск статусов.",
                    },
                    "frame_ref": "АРТ-113@1.0",
                    "branch_ref": None,
                    "actor_or_side": "Операционный специалист",
                    "job_or_progress": "Быстро определить причину задержки.",
                    "problem_or_desired_result": "Сократить время устранения задержки.",
                    "intervention_class": "Сведение разрозненных статусов в одно объяснение.",
                    "mechanism": "Снижение затрат на поиск информации ускоряет выбор следующего действия.",
                    "expected_result": "Меньшее время до устранения задержки.",
                    "completeness_gaps": [],
                    "success_refs": [],
                    "constraint_refs": [],
                    "context_refs": [],
                    "basis_items": [
                        {
                            "id": "B-001",
                            "type": "analytical_hypothesis",
                            "statement": "Поиск информации может быть существенной частью задержки.",
                            "source_ref": None,
                            "epistemic_note": "Требует проверки; не является входным фактом.",
                        }
                    ],
                    "supporting_evidence_refs": [],
                    "contradicting_evidence_refs": [],
                    "alternative_mechanism_or_counterhypothesis": "Задержка определяется временем ответа другой стороны, а не поиском статуса.",
                    "unknowns": ["Доля задержек, обусловленных поиском информации."],
                    "assumption_refs": ["A-001"],
                    "side_effects": [],
                    "conflicts": [],
                    "criticality": "critical",
                    "status": "candidate",
                    "human_decision": {"status": "pending"},
                }
            ],
            "deduplication_log": [],
            "portfolio_diversity": {
                "quota_policy": "no_universal_quota",
                "dimensions_checked": ["mechanism", "intervention_point"],
                "mechanism_groups": [{"id": "MG-1", "hypothesis_refs": ["H-001"]}],
                "gaps": ["Нужна проверка альтернативных причин задержки."],
                "additional_iteration_performed": True,
                "sufficiency_rationale": "Портфель достаточен для формулировки доказательного запроса.",
            },
            "human_approval": approved(),
        },
        "art_130": {
            "artifact_id": "АРТ-130",
            "version": "1.0",
            "art_129_ref": "АРТ-129@1.0",
            "records": [
                {
                    "id": "A-001",
                    "hypothesis_refs": ["H-001"],
                    "statement": "Поиск статуса является существенной частью задержки.",
                    "type": "mechanism",
                    "status": "unknown",
                    "condition_ref": None,
                    "current_basis": "Аналитическая гипотеза без входного свидетельства.",
                    "depends_on": [],
                    "consequence_if_false": "Вмешательство не даст ожидаемого эффекта.",
                    "supporting_indicator": "Большая доля времени уходит на поиск статуса.",
                    "falsifying_indicator": "Поиск занимает незначительную долю задержки.",
                    "supporting_evidence_refs": [],
                    "contradicting_evidence_refs": [],
                    "related_hypothesis_refs": [],
                    "blocking_level": "blocking",
                    "information_needed": "Распределение причин и времени задержек.",
                    "recommended_route": {
                        "route_via": "016",
                        "target_atoms": ["017"],
                        "required_result_or_evidence": "Квалифицированные данные о причинах задержек.",
                    },
                    "owner": "Владелец исследования",
                    "review_trigger": "Получены данные о причинах задержек.",
                    "human_decision": {"status": "pending"},
                }
            ],
        },
        "art_131": {
            "artifact_id": "АРТ-131",
            "version": "1.0",
            "frame_ref": "АРТ-113@1.0",
            "input_versions": ["АРТ-113@1.0"],
            "mode": "exploratory_hypothesis_formation",
            "portfolio_logic": "Сформировано направление и альтернативное объяснение.",
            "hypothesis_refs": ["H-001"],
            "assumption_refs": ["A-001"],
            "mechanism_diversity": "Одна гипотеза сохранена для выбора доказательного маршрута, не как финальный портфель решений.",
            "deduplication_summary": "Дубли не обнаружены.",
            "critical_assumptions_and_unknowns": ["A-001"],
            "constraint_conflicts": [],
            "counterevidence_and_alternatives": ["Альтернативная причина — ожидание другой стороны."],
            "side_effects": [],
            "reentry_requests": [],
            "routing_requests": [
                {
                    "id": "RQ-001",
                    "source_refs": ["H-001", "A-001"],
                    "question_or_required_result": "Как распределяются причины и время задержек?",
                    "why_needed": "Различить основной и альтернативный механизмы.",
                    "decision_affected": "Продолжать ли детальную генерацию этого направления.",
                    "object_and_boundary": "Задержанные операции в утверждённой рамке.",
                    "required_evidence_or_output_class": "Квалифицированный эмпирический профиль причин.",
                    "route_via": "016",
                    "candidate_target_atoms": ["017"],
                    "blocking": True,
                    "sufficiency_criterion": "Причины покрывают материальную долю случаев и имеют происхождение.",
                    "owner": "Владелец задачи",
                    "status": "open",
                }
            ],
            "limitations": ["Механизм не проверен."],
            "explicit_nonclaims": sorted(NONCLAIMS),
            "human_approval": approved(),
        },
    }


def run_self_test() -> int:
    valid_issues = Validator(build_example()).validate()
    valid_errors = [issue for issue in valid_issues if issue.severity == "error"]
    if valid_errors:
        print("SELF-TEST FAIL: валидный пример отклонён", file=sys.stderr)
        for issue in valid_errors:
            print(issue.render(), file=sys.stderr)
        return 1

    invalid = copy.deepcopy(build_example())
    invalid["art_129"]["hypotheses"][0]["mechanism"] = ""
    invalid["art_129"]["hypotheses"][0]["overall_score"] = 9
    invalid_issues = Validator(invalid).validate()
    invalid_errors = [issue for issue in invalid_issues if issue.severity == "error"]
    if len(invalid_errors) < 2:
        print("SELF-TEST FAIL: невалидный пример не дал ожидаемых ошибок", file=sys.stderr)
        for issue in invalid_issues:
            print(issue.render(), file=sys.stderr)
        return 1
    print("SELF-TEST PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, help="Path to the JSON package")
    parser.add_argument("--strict-warnings", action="store_true", help="Treat warnings as failures")
    parser.add_argument("--self-test", action="store_true", help="Run built-in valid and invalid fixtures")
    parser.add_argument("--print-example", action="store_true", help="Print a valid example JSON")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if args.print_example:
        print(json.dumps(build_example(), ensure_ascii=False, indent=2))
        return 0
    if args.path is None:
        parser.error("path is required unless --self-test or --print-example is used")

    try:
        data = json.loads(args.path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR   $: не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2

    issues = Validator(data).validate()
    for issue in issues:
        print(issue.render())
    errors = sum(issue.severity == "error" for issue in issues)
    warnings = sum(issue.severity == "warning" for issue in issues)
    print(f"SUMMARY errors={errors} warnings={warnings}")
    if errors or (args.strict_warnings and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
