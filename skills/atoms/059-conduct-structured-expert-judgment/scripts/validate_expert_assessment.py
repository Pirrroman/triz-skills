#!/usr/bin/env python3
"""Проверить машиночитаемый пакет АТОМА-059 версии 0.1."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any


EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
EXECUTION_MODES = {"human-led-field-ai-supported"}
EXECUTION_STATUSES = {
    "qualifying",
    "designing_specification",
    "awaiting_pre_field_human_gate",
    "field_collection_pending",
    "field_collection_in_progress",
    "processing",
    "review_pending_human_gate",
    "complete_approved",
    "blocked",
}
APPROVAL_STATUSES = {"pending", "approved", "rejected"}
FIELD_STATUSES = {"pending", "in_progress", "completed", "blocked"}
PROCEDURE_MODES = {"independent_only", "independent_discuss_private_reestimate"}
RESPONSE_TYPES = {"categorical", "ordinal", "numeric", "probability", "text"}
RESPONSE_STATUSES = {
    "answered",
    "dont_know",
    "outside_competence",
    "missing",
    "technical_error",
}
RESPONSE_STAGES = {"first_independent", "post_discussion_private"}
AGGREGATION_METHODS = {
    "categorical_distribution",
    "ordinal_distribution_with_median",
    "equal_weight_mean",
    "equal_weight_median",
    "linear_pool",
    "log_pool",
    "calibration_weighted",
    "qualitative_synthesis",
    "custom_predeclared",
}
HYPOTHESIS_RESULTS = {
    "expert_supports",
    "expert_contradicts",
    "mixed",
    "insufficient_data",
}
ROUTE_ATOMS = {"016", "060", "061", "062", "063", "064", "065", "066", "067", "068", "069", "080"}
FORBIDDEN_PERSONAL_KEYS = {
    "name",
    "full_name",
    "email",
    "phone",
    "address",
    "contact",
    "contact_list",
    "direct_identifier",
}
FORBIDDEN_OUTCOME_KEYS = {
    "winner",
    "winning_option",
    "proven",
    "truth",
    "bias_free",
    "unbiased_certification",
    "expert_rank",
    "expert_score",
    "synthetic_expert",
    "synthetic_response",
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

    def validate(self, payload: Any) -> None:
        root = self.require_dict(payload, "$")
        if str(root.get("atom_id")) != "059":
            self.error("$.atom_id", "ожидалось значение '059'")
        if str(root.get("atom_version")) != "0.1":
            self.error("$.atom_version", "ожидалась версия '0.1'")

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

        art_181_value = root.get("art_181")
        questions: dict[str, dict[str, Any]] = {}
        aggregation_plan: dict[str, str] = {}
        assessment_id = ""
        if status not in {"qualifying", "blocked"} or art_181_value is not None:
            art_181 = self.require_dict(art_181_value, "$.art_181")
            assessment_id, questions, aggregation_plan = self._validate_art_181(
                art_181, task, gates, status
            )

        art_182_value = root.get("art_182")
        response_keys: set[tuple[str, str, str]] = set()
        response_entries: list[dict[str, Any]] = []
        if art_182_value is not None:
            art_182 = self.require_dict(art_182_value, "$.art_182")
            response_keys, response_entries = self._validate_art_182(
                art_182, assessment_id, questions
            )
        elif status in {"processing", "review_pending_human_gate", "complete_approved"}:
            self.error("$.art_182", f"статус {status} требует фактический ART-182")

        art_183_value = root.get("art_183")
        if art_183_value is not None:
            art_183 = self.require_dict(art_183_value, "$.art_183")
            self._validate_art_183(
                art_183,
                assessment_id,
                questions,
                aggregation_plan,
                response_keys,
                response_entries,
            )
        elif status in {"review_pending_human_gate", "complete_approved"}:
            self.error("$.art_183", f"статус {status} требует ART-183")

        art_184_value = root.get("art_184")
        if art_184_value is not None:
            art_184 = self.require_dict(art_184_value, "$.art_184")
            self._validate_art_184(art_184, assessment_id, task, gates, status)
        elif status in {"review_pending_human_gate", "complete_approved"}:
            self.error("$.art_184", f"статус {status} требует ART-184")

        routes = self.require_list(root.get("planned_routes"), "$.planned_routes")
        self._validate_routes(routes, "$.planned_routes")
        limitations = self.require_list(root.get("limitations"), "$.limitations")
        if not limitations:
            self.warn("$.limitations", "ограничения не указаны")

        self._scan_forbidden(root, "$")

    def _validate_task(self, task: dict[str, Any], context: Any) -> None:
        self.require_text(task, "context_id", "$.task_context")
        self.require_text(task, "dependent_decision", "$.task_context")
        self.require_text(task, "decision_owner_role", "$.task_context")
        self.require_text(task, "human_coordinator_role", "$.task_context")
        input_refs = self.require_list(task.get("input_refs"), "$.task_context.input_refs")
        hypothesis_refs = self.require_list(task.get("hypothesis_refs"), "$.task_context.hypothesis_refs")
        self.require_list(task.get("confidentiality_constraints"), "$.task_context.confidentiality_constraints")
        self.require_list(task.get("legal_ethics_constraints"), "$.task_context.legal_ethics_constraints")
        if not input_refs:
            self.error("$.task_context.input_refs", "нужна хотя бы одна входная ссылка")
        if not hypothesis_refs:
            self.error("$.task_context.hypothesis_refs", "нужна хотя бы одна конкретная гипотеза")
        if context == "system_project":
            refs = {str(value).upper().replace("АРТ", "ART") for value in input_refs}
            if not any(any(required in value for required in ("ART-001", "ART-133", "ART-134")) for value in refs):
                self.error("$.task_context.input_refs", "system_project требует один из ART-001/133/134")
            if not any("ART-178" in value for value in refs):
                self.error("$.task_context.input_refs", "system_project требует ART-178")

    def _validate_gates(self, gates: dict[str, Any], status: Any) -> None:
        pre = self.require_dict(gates.get("pre_field_approval"), "$.human_gates.pre_field_approval")
        field = self.require_dict(gates.get("field_execution"), "$.human_gates.field_execution")
        final = self.require_dict(gates.get("final_review"), "$.human_gates.final_review")

        if pre.get("status") not in APPROVAL_STATUSES:
            self.error("$.human_gates.pre_field_approval.status", f"допустимо: {sorted(APPROVAL_STATUSES)}")
        self.require_text(pre, "approver_role", "$.human_gates.pre_field_approval")
        if pre.get("status") == "approved":
            self.require_text(pre, "decision_source", "$.human_gates.pre_field_approval")

        if field.get("status") not in FIELD_STATUSES:
            self.error("$.human_gates.field_execution.status", f"допустимо: {sorted(FIELD_STATUSES)}")
        if not isinstance(field.get("conducted_by_human"), bool):
            self.error("$.human_gates.field_execution.conducted_by_human", "ожидалось логическое значение")
        if field.get("status") == "completed":
            if field.get("conducted_by_human") is not True:
                self.error("$.human_gates.field_execution.conducted_by_human", "completed требует true")
            self.require_text(field, "evidence_ref", "$.human_gates.field_execution")

        if final.get("status") not in APPROVAL_STATUSES:
            self.error("$.human_gates.final_review.status", f"допустимо: {sorted(APPROVAL_STATUSES)}")
        self.require_text(final, "approver_role", "$.human_gates.final_review")
        if final.get("status") == "approved":
            self.require_text(final, "decision_source", "$.human_gates.final_review")

        if status in {"field_collection_pending", "field_collection_in_progress", "processing", "review_pending_human_gate", "complete_approved"} and pre.get("status") != "approved":
            self.error("$.human_gates.pre_field_approval.status", f"статус {status} требует approved")
        if status in {"processing", "review_pending_human_gate", "complete_approved"} and field.get("status") != "completed":
            self.error("$.human_gates.field_execution.status", f"статус {status} требует completed")
        if status == "complete_approved" and final.get("status") != "approved":
            self.error("$.human_gates.final_review.status", "complete_approved требует approved")
        if status == "review_pending_human_gate" and final.get("status") != "pending":
            self.error("$.human_gates.final_review.status", "review_pending_human_gate требует pending")

    def _validate_art_181(
        self,
        art: dict[str, Any],
        task: dict[str, Any],
        gates: dict[str, Any],
        status: Any,
    ) -> tuple[str, dict[str, dict[str, Any]], dict[str, str]]:
        if art.get("artifact_id") != "ART-181":
            self.error("$.art_181.artifact_id", "ожидалось 'ART-181'")
        if str(art.get("schema_version")) != "0.1":
            self.error("$.art_181.schema_version", "ожидалась версия '0.1'")
        assessment_id = self.require_text(art, "assessment_id", "$.art_181")
        self.require_text(art, "task_ref", "$.art_181")
        self.require_text(art, "dependent_decision", "$.art_181")
        self.require_text(art, "purpose", "$.art_181")
        self.require_text(art, "scope_boundary", "$.art_181")
        hypotheses = {str(value) for value in self.require_list(art.get("evaluated_hypothesis_refs"), "$.art_181.evaluated_hypothesis_refs")}
        task_hypotheses = {str(value) for value in task.get("hypothesis_refs", [])}
        if not hypotheses:
            self.error("$.art_181.evaluated_hypothesis_refs", "нужна хотя бы одна гипотеза")
        if hypotheses != task_hypotheses:
            self.error("$.art_181.evaluated_hypothesis_refs", "не совпадает с task_context.hypothesis_refs")

        expertise_values = self.require_list(art.get("expertise_requirements"), "$.art_181.expertise_requirements")
        expertise_ids: set[str] = set()
        for idx, value in enumerate(expertise_values):
            path = f"$.art_181.expertise_requirements[{idx}]"
            item = self.require_dict(value, path)
            expertise_id = self.require_text(item, "expertise_area_id", path)
            if expertise_id in expertise_ids:
                self.error(f"{path}.expertise_area_id", "дублирующийся ИД")
            expertise_ids.add(expertise_id)
            self.require_text(item, "area", path)
            if not self.require_list(item.get("inclusion_criteria"), f"{path}.inclusion_criteria"):
                self.error(f"{path}.inclusion_criteria", "нужен наблюдаемый критерий включения")
            self.require_list(item.get("exclusion_criteria"), f"{path}.exclusion_criteria")
            self.require_list(item.get("required_perspectives"), f"{path}.required_perspectives")
        if not expertise_ids:
            self.error("$.art_181.expertise_requirements", "нужна хотя бы одна область экспертности")

        panel = self.require_dict(art.get("panel_design"), "$.art_181.panel_design")
        self.require_text(panel, "candidate_pool_owner", "$.art_181.panel_design")
        self.require_text(panel, "selection_rule", "$.art_181.panel_design")
        self.require_text(panel, "conflict_policy", "$.art_181.panel_design")
        self.require_list(panel.get("dependency_types"), "$.art_181.panel_design.dependency_types")
        if panel.get("contact_key_storage") != "human_coordinator_separate":
            self.error("$.art_181.panel_design.contact_key_storage", "контактный ключ должен храниться отдельно человеком")

        if art.get("procedure_mode") not in PROCEDURE_MODES:
            self.error("$.art_181.procedure_mode", f"допустимо: {sorted(PROCEDURE_MODES)}")
        info = self.require_dict(art.get("information_package"), "$.art_181.information_package")
        self.require_list(info.get("facts"), "$.art_181.information_package.facts")
        self.require_list(info.get("models_or_estimates"), "$.art_181.information_package.models_or_estimates")
        self.require_list(info.get("hypotheses"), "$.art_181.information_package.hypotheses")
        self.require_text(info, "desired_decision", "$.art_181.information_package")
        self.require_text(info, "presentation_rule", "$.art_181.information_package")

        question_values = self.require_list(art.get("questions"), "$.art_181.questions")
        questions: dict[str, dict[str, Any]] = {}
        for idx, value in enumerate(question_values):
            path = f"$.art_181.questions[{idx}]"
            item = self.require_dict(value, path)
            question_id = self.require_text(item, "question_id", path)
            if question_id in questions:
                self.error(f"{path}.question_id", "дублирующийся ИД вопроса")
            questions[question_id] = item
            self.require_text(item, "question_version", path)
            question_hypotheses = {str(value) for value in self.require_list(item.get("hypothesis_refs"), f"{path}.hypothesis_refs")}
            if not question_hypotheses or not question_hypotheses.issubset(hypotheses):
                self.error(f"{path}.hypothesis_refs", "нужны известные оценяемые гипотезы")
            question_expertise = {str(value) for value in self.require_list(item.get("expertise_area_ids"), f"{path}.expertise_area_ids")}
            if not question_expertise or not question_expertise.issubset(expertise_ids):
                self.error(f"{path}.expertise_area_ids", "нужна известная область экспертности")
            self.require_text(item, "wording", path)
            if item.get("response_type") not in RESPONSE_TYPES:
                self.error(f"{path}.response_type", f"допустимо: {sorted(RESPONSE_TYPES)}")
            self.require_text(item, "unit_or_scale", path)
            self.require_text(item, "time_horizon", path)
            if item.get("allow_dont_know") is not True:
                self.error(f"{path}.allow_dont_know", "должно быть true")
            self.require_text(item, "uncertainty_collection", path)
            if not isinstance(item.get("rationale_required"), bool):
                self.error(f"{path}.rationale_required", "ожидалось логическое значение")
            self.require_text(item, "randomization_or_order_rule", path)
        if not questions:
            self.error("$.art_181.questions", "нужен хотя бы один вопрос")

        plans = self.require_list(art.get("aggregation_plan"), "$.art_181.aggregation_plan")
        planned_questions: set[str] = set()
        plan_by_question: dict[str, str] = {}
        for idx, value in enumerate(plans):
            path = f"$.art_181.aggregation_plan[{idx}]"
            item = self.require_dict(value, path)
            question_id = self.require_text(item, "question_id", path)
            if question_id in planned_questions:
                self.error(f"{path}.question_id", "дублирующийся план агрегации")
            planned_questions.add(question_id)
            if question_id not in questions:
                self.error(f"{path}.question_id", "неизвестный вопрос")
            if item.get("primary_method") not in AGGREGATION_METHODS:
                self.error(f"{path}.primary_method", f"допустимо: {sorted(AGGREGATION_METHODS)}")
            else:
                plan_by_question[question_id] = str(item.get("primary_method"))
            weighting = item.get("weighting")
            if weighting not in {"equal", "prevalidated_calibration"}:
                self.error(f"{path}.weighting", "допустимо equal или prevalidated_calibration")
            if weighting == "prevalidated_calibration" and not item.get("calibration_ref"):
                self.error(f"{path}.calibration_ref", "калибровочные веса требуют ссылки на валидную калибровку")
            self.require_text(item, "missing_policy", path)
            self.require_text(item, "outlier_policy", path)
            self.require_list(item.get("sensitivity_tests"), f"{path}.sensitivity_tests")
        if planned_questions != set(questions):
            self.error("$.art_181.aggregation_plan", "план должен покрывать каждый вопрос ровно один раз")

        self.require_text(art, "change_control", "$.art_181")
        self.require_text(art, "human_communication_script", "$.art_181")
        approval = self.require_dict(art.get("human_approval"), "$.art_181.human_approval")
        if approval.get("status") not in APPROVAL_STATUSES:
            self.error("$.art_181.human_approval.status", f"допустимо: {sorted(APPROVAL_STATUSES)}")
        self.require_text(approval, "approver_role", "$.art_181.human_approval")
        if approval.get("status") == "approved":
            self.require_text(approval, "decision_source", "$.art_181.human_approval")
        if status in {"field_collection_pending", "field_collection_in_progress", "processing", "review_pending_human_gate", "complete_approved"} and approval.get("status") != "approved":
            self.error("$.art_181.human_approval.status", f"статус {status} требует approved")
        if approval.get("status") != gates.get("pre_field_approval", {}).get("status"):
            self.error("$.art_181.human_approval.status", "не совпадает с human_gates.pre_field_approval")

        return assessment_id, questions, plan_by_question

    def _validate_art_182(
        self,
        art: dict[str, Any],
        assessment_id: str,
        questions: dict[str, dict[str, Any]],
    ) -> tuple[set[tuple[str, str, str]], list[dict[str, Any]]]:
        if art.get("artifact_id") != "ART-182":
            self.error("$.art_182.artifact_id", "ожидалось 'ART-182'")
        if str(art.get("schema_version")) != "0.1":
            self.error("$.art_182.schema_version", "ожидалась версия '0.1'")
        if art.get("assessment_id") != assessment_id:
            self.error("$.art_182.assessment_id", "не совпадает с ART-181")
        values = self.require_list(art.get("entries"), "$.art_182.entries")
        if not values:
            self.error("$.art_182.entries", "нужен хотя бы один фактически полученный ответ")

        keys: set[tuple[str, str, str]] = set()
        first_keys: set[tuple[str, str]] = set()
        post_keys: list[tuple[str, str, str]] = []
        for idx, value in enumerate(values):
            path = f"$.art_182.entries[{idx}]"
            item = self.require_dict(value, path)
            expert = self.require_text(item, "expert_pseudonym", path)
            self.require_list(item.get("expertise_area_ids"), f"{path}.expertise_area_ids")
            self.require_text(item, "dependency_cluster", path)
            self.require_text(item, "declared_conflict", path)
            question_id = self.require_text(item, "question_id", path)
            if question_id not in questions:
                self.error(f"{path}.question_id", "неизвестный вопрос")
            question_version = self.require_text(item, "question_version", path)
            if question_id in questions and question_version != str(questions[question_id].get("question_version")):
                self.error(f"{path}.question_version", "не совпадает с ART-181")
            self.require_list(item.get("hypothesis_refs"), f"{path}.hypothesis_refs")
            stage = item.get("stage")
            if stage not in RESPONSE_STAGES:
                self.error(f"{path}.stage", f"допустимо: {sorted(RESPONSE_STAGES)}")
            status = item.get("response_status")
            if status not in RESPONSE_STATUSES:
                self.error(f"{path}.response_status", f"допустимо: {sorted(RESPONSE_STATUSES)}")
            if status == "answered" and item.get("raw_response") is None:
                self.error(f"{path}.raw_response", "answered требует сырой ответ")
            self.require_text(item, "unit_or_scale", path)
            self.require_text(item, "uncertainty", path)
            if status == "answered" and not str(item.get("rationale", "")).strip():
                self.warn(f"{path}.rationale", "ответ без обоснования")
            self.require_list(item.get("provided_sources"), f"{path}.provided_sources")
            self.require_text(item, "recorded_at", path)
            self.require_text(item, "instrument_version", path)
            self.require_list(item.get("transformations"), f"{path}.transformations")
            self.require_list(item.get("quality_flags"), f"{path}.quality_flags")
            if item.get("origin") != "human_expert":
                self.error(f"{path}.origin", "должно быть human_expert")
            if item.get("recorded_by_human") is not True:
                self.error(f"{path}.recorded_by_human", "должно быть true")

            key = (expert, question_id, str(stage))
            if key in keys:
                self.error(path, "дублирующаяся запись эксперт × вопрос × стадия")
            keys.add(key)
            if stage == "first_independent":
                first_keys.add((expert, question_id))
            elif stage == "post_discussion_private":
                post_keys.append(key)

        if not first_keys:
            self.error("$.art_182.entries", "нужна хотя бы одна первая независимая оценка")
        for expert, question_id, _ in post_keys:
            if (expert, question_id) not in first_keys:
                self.error("$.art_182.entries", f"переоценка {expert}/{question_id} не имеет первой независимой оценки")
        return keys, [value for value in values if isinstance(value, dict)]

    def _validate_art_183(
        self,
        art: dict[str, Any],
        assessment_id: str,
        questions: dict[str, dict[str, Any]],
        aggregation_plan: dict[str, str],
        response_keys: set[tuple[str, str, str]],
        response_entries: list[dict[str, Any]],
    ) -> None:
        if art.get("artifact_id") != "ART-183":
            self.error("$.art_183.artifact_id", "ожидалось 'ART-183'")
        if str(art.get("schema_version")) != "0.1":
            self.error("$.art_183.schema_version", "ожидалась версия '0.1'")
        if art.get("assessment_id") != assessment_id:
            self.error("$.art_183.assessment_id", "не совпадает с ART-181")
        if not response_keys:
            self.error("$.art_183", "ART-183 нельзя строить без фактического ART-182")
        self.require_list(art.get("expertise_coverage"), "$.art_183.expertise_coverage")
        counts = self.require_dict(art.get("response_counts"), "$.art_183.response_counts")
        for key in ("invited", "responded", "dependency_cluster_count"):
            if not isinstance(counts.get(key), int) or counts.get(key) < 0:
                self.error(f"$.art_183.response_counts.{key}", "ожидалось неотрицательное целое")
        actual_experts = {
            str(entry.get("expert_pseudonym"))
            for entry in response_entries
            if entry.get("expert_pseudonym")
        }
        actual_clusters = {
            str(entry.get("dependency_cluster"))
            for entry in response_entries
            if entry.get("dependency_cluster")
        }
        if isinstance(counts.get("responded"), int) and counts.get("responded") != len(actual_experts):
            self.error("$.art_183.response_counts.responded", "не совпадает с числом псевдонимов в ART-182")
        if isinstance(counts.get("invited"), int) and counts.get("invited") < len(actual_experts):
            self.error("$.art_183.response_counts.invited", "не может быть меньше числа ответивших")
        if isinstance(counts.get("dependency_cluster_count"), int) and counts.get("dependency_cluster_count") != len(actual_clusters):
            self.error("$.art_183.response_counts.dependency_cluster_count", "не совпадает с ART-182")
        flags = self.require_list(art.get("quality_flags"), "$.art_183.quality_flags")
        for idx, value in enumerate(flags):
            path = f"$.art_183.quality_flags[{idx}]"
            item = self.require_dict(value, path)
            self.require_text(item, "flag_type", path)
            self.require_text(item, "observation", path)
            self.require_text(item, "human_status", path)
            if item.get("automatic_exclusion") is True:
                self.error(f"{path}.automatic_exclusion", "автоматическое исключение запрещено")

        results = self.require_list(art.get("aggregation_results"), "$.art_183.aggregation_results")
        result_questions: set[str] = set()
        final_responses = self._final_responses(response_entries)
        for idx, value in enumerate(results):
            path = f"$.art_183.aggregation_results[{idx}]"
            item = self.require_dict(value, path)
            question_id = self.require_text(item, "question_id", path)
            result_questions.add(question_id)
            if question_id not in questions:
                self.error(f"{path}.question_id", "неизвестный вопрос")
            self.require_text(item, "question_version", path)
            if item.get("primary_method") not in AGGREGATION_METHODS:
                self.error(f"{path}.primary_method", "неизвестный агрегатор")
            elif item.get("primary_method") != aggregation_plan.get(question_id):
                self.error(f"{path}.primary_method", "не совпадает с заранее заданным ART-181")
            if not isinstance(item.get("effective_n"), int) or item.get("effective_n") < 0:
                self.error(f"{path}.effective_n", "ожидалось неотрицательное целое")
            distribution = self.require_dict(item.get("distribution"), f"{path}.distribution")
            if not isinstance(item.get("dont_know_count"), int):
                self.error(f"{path}.dont_know_count", "ожидалось целое")
            if not isinstance(item.get("excluded_count"), int):
                self.error(f"{path}.excluded_count", "ожидалось целое")

            question_responses = [
                entry for entry in final_responses if str(entry.get("question_id")) == question_id
            ]
            answered = [entry for entry in question_responses if entry.get("response_status") == "answered"]
            dont_know = [entry for entry in question_responses if entry.get("response_status") == "dont_know"]
            if isinstance(item.get("effective_n"), int) and item.get("effective_n") != len(answered):
                self.error(f"{path}.effective_n", "не совпадает с финальными answered в ART-182")
            if isinstance(item.get("dont_know_count"), int) and item.get("dont_know_count") != len(dont_know):
                self.error(f"{path}.dont_know_count", "не совпадает с финальными dont_know в ART-182")

            expected_distribution: dict[str, int] = {}
            for entry in answered:
                normalized = entry.get("normalized_response")
                key = str(normalized)
                expected_distribution[key] = expected_distribution.get(key, 0) + 1
            if distribution != expected_distribution:
                self.error(f"{path}.distribution", "не совпадает с normalized_response в ART-182")

            numeric_values = [
                float(entry.get("normalized_response"))
                for entry in answered
                if isinstance(entry.get("normalized_response"), (int, float))
                and not isinstance(entry.get("normalized_response"), bool)
            ]
            method = item.get("primary_method")
            expected_center: float | None = None
            if numeric_values and method in {"ordinal_distribution_with_median", "equal_weight_median"}:
                expected_center = float(statistics.median(numeric_values))
            elif numeric_values and method == "equal_weight_mean":
                expected_center = float(statistics.fmean(numeric_values))
            if expected_center is not None:
                center = item.get("center")
                if not isinstance(center, (int, float)) or isinstance(center, bool) or abs(float(center) - expected_center) > 1e-9:
                    self.error(f"{path}.center", "не совпадает с детерминированным расчётом")
        if result_questions != set(questions):
            self.error("$.art_183.aggregation_results", "результат должен покрывать каждый вопрос")

        sensitivity = self.require_list(art.get("sensitivity_results"), "$.art_183.sensitivity_results")
        if not sensitivity:
            self.warn("$.art_183.sensitivity_results", "чувствительность не представлена")
        self.require_list(art.get("persistent_disagreements"), "$.art_183.persistent_disagreements")
        if not self.require_list(art.get("limitations"), "$.art_183.limitations"):
            self.warn("$.art_183.limitations", "ограничения не указаны")
        review = self.require_dict(art.get("human_flag_review"), "$.art_183.human_flag_review")
        if review.get("status") not in APPROVAL_STATUSES:
            self.error("$.art_183.human_flag_review.status", f"допустимо: {sorted(APPROVAL_STATUSES)}")
        self.require_text(review, "reviewer_role", "$.art_183.human_flag_review")
        if review.get("status") == "approved":
            self.require_text(review, "decision_source", "$.art_183.human_flag_review")

    @staticmethod
    def _final_responses(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        grouped: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        for entry in entries:
            key = (str(entry.get("expert_pseudonym")), str(entry.get("question_id")))
            grouped.setdefault(key, {})[str(entry.get("stage"))] = entry
        final: list[dict[str, Any]] = []
        for stages in grouped.values():
            final.append(stages.get("post_discussion_private", stages.get("first_independent", {})))
        return [entry for entry in final if entry]

    def _validate_art_184(
        self,
        art: dict[str, Any],
        assessment_id: str,
        task: dict[str, Any],
        gates: dict[str, Any],
        status: Any,
    ) -> None:
        if art.get("artifact_id") != "ART-184":
            self.error("$.art_184.artifact_id", "ожидалось 'ART-184'")
        if str(art.get("schema_version")) != "0.1":
            self.error("$.art_184.schema_version", "ожидалась версия '0.1'")
        if art.get("assessment_id") != assessment_id:
            self.error("$.art_184.assessment_id", "не совпадает с ART-181")
        self.require_text(art, "dependent_decision", "$.art_184")
        hypotheses = {str(value) for value in self.require_list(art.get("evaluated_hypothesis_refs"), "$.art_184.evaluated_hypothesis_refs")}
        if hypotheses != {str(value) for value in task.get("hypothesis_refs", [])}:
            self.error("$.art_184.evaluated_hypothesis_refs", "не совпадает с task_context")
        if art.get("procedure_mode") not in PROCEDURE_MODES:
            self.error("$.art_184.procedure_mode", "неизвестный режим")
        for key in ("invited_count", "responded_count"):
            if not isinstance(art.get(key), int) or art.get(key) < 0:
                self.error(f"$.art_184.{key}", "ожидалось неотрицательное целое")
        refs = {str(value) for value in self.require_list(art.get("artifact_refs"), "$.art_184.artifact_refs")}
        for required in ("ART-181", "ART-182", "ART-183"):
            if not any(required in value for value in refs):
                self.error("$.art_184.artifact_refs", f"нужна ссылка на {required}")

        assessments = self.require_list(art.get("hypothesis_assessments"), "$.art_184.hypothesis_assessments")
        assessed: set[str] = set()
        for idx, value in enumerate(assessments):
            path = f"$.art_184.hypothesis_assessments[{idx}]"
            item = self.require_dict(value, path)
            hypothesis_ref = self.require_text(item, "hypothesis_ref", path)
            assessed.add(hypothesis_ref)
            if item.get("status") not in HYPOTHESIS_RESULTS:
                self.error(f"{path}.status", f"допустимо: {sorted(HYPOTHESIS_RESULTS)}")
            if item.get("epistemic_label") != "expert_judgment":
                self.error(f"{path}.epistemic_label", "должно быть expert_judgment")
            self.require_text(item, "summary", path)
            self.require_list(item.get("supporting_entry_refs"), f"{path}.supporting_entry_refs")
            self.require_list(item.get("contradicting_entry_refs"), f"{path}.contradicting_entry_refs")
            self.require_list(item.get("limitations"), f"{path}.limitations")
        if assessed != hypotheses:
            self.error("$.art_184.hypothesis_assessments", "нужно оценить каждую гипотезу ровно один раз")

        self.require_list(art.get("persistent_disagreements"), "$.art_184.persistent_disagreements")
        claims = self.require_list(art.get("fact_claims_for_verification"), "$.art_184.fact_claims_for_verification")
        for idx, value in enumerate(claims):
            path = f"$.art_184.fact_claims_for_verification[{idx}]"
            item = self.require_dict(value, path)
            self.require_text(item, "claim", path)
            self.require_text(item, "source_entry_ref", path)
            if str(item.get("target_atom")) != "016":
                self.error(f"{path}.target_atom", "проверяемый факт маршрутизируется через 016")
        routes = self.require_list(art.get("downstream_routes"), "$.art_184.downstream_routes")
        self._validate_routes(routes, "$.art_184.downstream_routes")
        self.require_text(art, "management_interpretation", "$.art_184")
        if not self.require_list(art.get("limitations"), "$.art_184.limitations"):
            self.error("$.art_184.limitations", "нужны ограничения")
        warning = self.require_text(art, "epistemic_warning", "$.art_184")
        if warning and not any(token in warning.lower() for token in ("эксперт", "expert")):
            self.error("$.art_184.epistemic_warning", "нужно явно указать класс экспертного суждения")

        approval = self.require_dict(art.get("human_approval"), "$.art_184.human_approval")
        if approval.get("status") not in APPROVAL_STATUSES:
            self.error("$.art_184.human_approval.status", f"допустимо: {sorted(APPROVAL_STATUSES)}")
        self.require_text(approval, "approver_role", "$.art_184.human_approval")
        if approval.get("status") == "approved":
            self.require_text(approval, "decision_source", "$.art_184.human_approval")
        if status == "complete_approved" and approval.get("status") != "approved":
            self.error("$.art_184.human_approval.status", "complete_approved требует approved")
        if approval.get("status") != gates.get("final_review", {}).get("status"):
            self.error("$.art_184.human_approval.status", "не совпадает с human_gates.final_review")

    def _validate_routes(self, routes: list[Any], path: str) -> None:
        for idx, value in enumerate(routes):
            item_path = f"{path}[{idx}]"
            item = self.require_dict(value, item_path)
            target = str(item.get("target_atom"))
            if target not in ROUTE_ATOMS:
                self.error(f"{item_path}.target_atom", f"допустимо: {sorted(ROUTE_ATOMS)}")
            self.require_text(item, "reason", item_path)
            self.require_text(item, "handoff_question", item_path)

    def _scan_forbidden(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                key_norm = str(key).lower()
                if key_norm in FORBIDDEN_PERSONAL_KEYS:
                    self.error(f"{path}.{key}", "прямые идентификаторы/контакты запрещены в аналитическом пакете")
                if key_norm in FORBIDDEN_OUTCOME_KEYS:
                    self.error(f"{path}.{key}", "поле нарушает эпистемическую границу АТОМА-059")
                self._scan_forbidden(child, f"{path}.{key}")
        elif isinstance(value, list):
            for idx, child in enumerate(value):
                self._scan_forbidden(child, f"{path}[{idx}]")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path, help="Путь к JSON-пакету АТОМА-059")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        payload = json.loads(args.json_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: файл не найден: {args.json_file}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: некорректный JSON: {exc}", file=sys.stderr)
        return 2

    validator = Validator()
    validator.validate(payload)
    for warning in validator.warnings:
        print(f"WARNING: {warning}")
    for error in validator.errors:
        print(f"ERROR: {error}")
    if validator.errors:
        print(f"FAILED: {len(validator.errors)} error(s), {len(validator.warnings)} warning(s)")
        return 1
    print(f"OK: пакет АТОМА-059 валиден; предупреждений: {len(validator.warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
