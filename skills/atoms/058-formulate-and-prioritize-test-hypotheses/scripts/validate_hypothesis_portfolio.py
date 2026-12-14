#!/usr/bin/env python3
"""Проверить машиночитаемый пакет АТОМА-058 версии 0.1."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


EXECUTION_CONTEXTS = {"system_project", "ad_hoc"}
EXECUTION_MODES = {"AI-led-hybrid"}
EXECUTION_STATUSES = {
    "qualifying",
    "extracting",
    "operationalizing",
    "mapping",
    "prioritizing",
    "draft_pending_human_gate",
    "complete_approved",
    "blocked",
}
HYPOTHESIS_TYPES = {
    "value-need",
    "behavior-adoption",
    "causal-mechanistic",
    "technical",
    "operational-organizational",
    "economic",
    "risk-safety",
    "legal-normative",
    "scale-load-time",
    "other",
}
HYPOTHESIS_STATUSES = {
    "draft",
    "needs-clarification",
    "ready-for-prioritization",
    "prioritized",
    "transferred-for-testing",
    "deferred",
    "archived",
}
MEASUREMENT_STATUSES = {"linked", "gap", "not_applicable"}
UNCERTAINTY_CLASSES = {"high", "medium", "low", "unknown"}
EVIDENCE_STATUSES = {
    "fact",
    "qualified-result",
    "model",
    "expert-opinion",
    "prototype-observation",
    "idea",
    "assumption",
}
DEPENDENCY_RELATIONS = {
    "blocks",
    "requires",
    "shares-test",
    "correlates",
    "duplicates",
    "conflicts",
}
PRIORITY_CLASSES = {"blocking", "high", "normal", "deferred"}
ROUTE_ATOMS = {"016", "059", "060", "061", "062", "063", "064", "065", "066", "085"}
SOURCE_UPDATE_STATUSES = {
    "linked-to-validation-portfolio",
    "transferred-for-testing",
    "deferred",
}
HUMAN_APPROVAL_STATUSES = {"pending", "approved", "rejected"}
FORBIDDEN_KEYS = {
    "winner",
    "ranking",
    "rank",
    "score",
    "total_score",
    "confidence_multiplier",
    "confirmed",
    "disproved",
    "validation_result",
    "evidence_result",
    "final_recommendation",
    "experiment_protocol",
    "test_protocol",
    "randomization_plan",
    "sample_size",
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
        if str(root.get("atom_id")) != "058":
            self.error("$.atom_id", "ожидалось значение '058'")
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

        art_178 = self.require_dict(root.get("art_178"), "$.art_178")
        portfolio_id, hypotheses, action_sets, measurement_gap_ids = self._validate_art_178(art_178)

        art_179 = self.require_dict(root.get("art_179"), "$.art_179")
        final_order, effective_classes = self._validate_art_179(
            art_179, portfolio_id, hypotheses, action_sets, status
        )

        root_routes = self.require_list(root.get("routes"), "$.routes")
        route_pairs = self._validate_routes(root_routes, "$.routes", hypotheses)
        self.require_list(root.get("limitations"), "$.limitations")

        art_180 = self.require_dict(root.get("art_180"), "$.art_180")
        self._validate_art_180(
            art_180,
            portfolio_id,
            hypotheses,
            final_order,
            effective_classes,
            measurement_gap_ids,
            route_pairs,
            status,
        )

        self._scan_forbidden_keys(root, "$")

    def _validate_task(self, task: dict[str, Any], context: Any) -> None:
        self.require_text(task, "context_id", "$.task_context")
        self.require_text(task, "dependent_decision", "$.task_context")
        self.require_text(task, "decision_owner", "$.task_context")
        idea_refs = self.require_list(task.get("idea_refs"), "$.task_context.idea_refs")
        input_refs = self.require_list(task.get("input_refs"), "$.task_context.input_refs")
        playbook_id = task.get("playbook_id")
        if playbook_id is not None and not isinstance(playbook_id, str):
            self.error("$.task_context.playbook_id", "ожидалась строка или null")
        self.require_list(task.get("known_facts"), "$.task_context.known_facts")
        self.require_list(task.get("assumptions"), "$.task_context.assumptions")
        self.require_list(task.get("constraints"), "$.task_context.constraints")
        self.require_dict(task.get("test_budget"), "$.task_context.test_budget")
        if not idea_refs:
            self.error("$.task_context.idea_refs", "нужна хотя бы одна конкретная идея/версия")
        if not input_refs:
            self.error("$.task_context.input_refs", "нужна хотя бы одна входная ссылка")
        if context == "system_project":
            refs = {str(value).upper().replace("АРТ", "ART") for value in input_refs}
            has_art_137 = any("ART-137" in value for value in refs)
            has_early_hypothesis = any(any(required in value for required in ("ART-129", "ART-130")) for value in refs)
            if not (has_art_137 or has_early_hypothesis):
                self.error("$.task_context.input_refs", "system_project требует ART-137 либо достаточно конкретный ART-129/130")
            if playbook_id == "PB-001" and not has_art_137:
                self.error("$.task_context.input_refs", "PB-001 после 057 требует ART-137")
            if not any(any(required in value for required in ("ART-001", "ART-133", "ART-134")) for value in refs):
                self.error("$.task_context.input_refs", "system_project требует один из ART-001/133/134")
            for required in ("ART-117", "ART-118", "ART-119", "ART-120", "ART-121", "ART-122", "ART-123"):
                if not any(required in value for value in refs):
                    self.error("$.task_context.input_refs", f"system_project требует существенный {required}")

    def _validate_art_178(
        self, art: dict[str, Any]
    ) -> tuple[str, dict[str, dict[str, Any]], dict[str, tuple[str, str, str]], set[str]]:
        if art.get("artifact_id") != "ART-178":
            self.error("$.art_178.artifact_id", "ожидалось 'ART-178'")
        if str(art.get("schema_version")) != "0.1":
            self.error("$.art_178.schema_version", "ожидалась версия '0.1'")
        portfolio_id = self.require_text(art, "portfolio_id", "$.art_178")
        values = self.require_list(art.get("hypotheses"), "$.art_178.hypotheses")
        if not values:
            self.error("$.art_178.hypotheses", "нужна хотя бы одна гипотеза")

        hypotheses: dict[str, dict[str, Any]] = {}
        action_sets: dict[str, tuple[str, str, str]] = {}
        measurement_gap_ids: set[str] = set()

        for idx, value in enumerate(values):
            path = f"$.art_178.hypotheses[{idx}]"
            item = self.require_dict(value, path)
            hypothesis_id = self.require_text(item, "hypothesis_id", path)
            self.require_text(item, "hypothesis_version", path)
            if hypothesis_id in hypotheses:
                self.error(f"{path}.hypothesis_id", "дублирующийся ИД гипотезы")
            hypotheses[hypothesis_id] = item

            if not self.require_list(item.get("source_refs"), f"{path}.source_refs"):
                self.error(f"{path}.source_refs", "нужно прослеживаемое происхождение")
            if not self.require_list(item.get("idea_refs"), f"{path}.idea_refs"):
                self.error(f"{path}.idea_refs", "нужна связь с конкретной идеей/версией")

            primary_type = item.get("primary_type")
            secondary_types = self.require_list(item.get("secondary_types"), f"{path}.secondary_types")
            if primary_type not in HYPOTHESIS_TYPES:
                self.error(f"{path}.primary_type", f"допустимо: {sorted(HYPOTHESIS_TYPES)}")
            for type_index, type_name in enumerate(secondary_types):
                if type_name not in HYPOTHESIS_TYPES:
                    self.error(f"{path}.secondary_types[{type_index}]", "неизвестный тип")
            if primary_type == "other" and not item.get("other_type_reason"):
                self.error(f"{path}.other_type_reason", "тип other требует объяснения")

            statement = self.require_text(item, "statement", path)
            if statement.endswith("?"):
                self.warn(f"{path}.statement", "гипотеза выглядит вопросом, а не утверждением")
            self.require_text(item, "subject_or_system", path)
            if not self.require_list(item.get("context_conditions"), f"{path}.context_conditions"):
                self.warn(f"{path}.context_conditions", "контекст не задан")
            self.require_text(item, "condition_intervention_or_property", path)
            self.require_text(item, "observable_outcome", path)
            self.require_text(item, "time_window", path)
            self.require_text(item, "comparison_or_threshold", path)
            self.require_text(item, "dependent_decision_ref", path)
            self.require_text(item, "decision_owner", path)
            self.require_list(item.get("dependencies"), f"{path}.dependencies")
            self.require_list(item.get("constraints"), f"{path}.constraints")
            self.require_dict(item.get("provenance"), f"{path}.provenance")

            status = item.get("status")
            if status not in HYPOTHESIS_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(HYPOTHESIS_STATUSES)}")

            measurement = self.require_dict(item.get("measurement_contract"), f"{path}.measurement_contract")
            measurement_status = measurement.get("status")
            if measurement_status not in MEASUREMENT_STATUSES:
                self.error(f"{path}.measurement_contract.status", f"допустимо: {sorted(MEASUREMENT_STATUSES)}")
            refs = self.require_list(measurement.get("refs"), f"{path}.measurement_contract.refs")
            if measurement_status == "linked" and not refs:
                self.error(f"{path}.measurement_contract.refs", "linked требует ссылку на измерительный контракт")
            if measurement_status == "gap":
                measurement_gap_ids.add(hypothesis_id)
                self.require_text(measurement, "gap_description", f"{path}.measurement_contract")
                if str(measurement.get("gap_route_atom")) not in {"013", "016"}:
                    self.error(f"{path}.measurement_contract.gap_route_atom", "пробел метрики требует 013 или 016")
            if measurement_status == "not_applicable":
                self.require_text(measurement, "not_applicable_reason", f"{path}.measurement_contract")

            evidence = self.require_list(item.get("existing_evidence"), f"{path}.existing_evidence")
            for evidence_index, evidence_value in enumerate(evidence):
                evidence_path = f"{path}.existing_evidence[{evidence_index}]"
                evidence_item = self.require_dict(evidence_value, evidence_path)
                self.require_text(evidence_item, "ref", evidence_path)
                if evidence_item.get("epistemic_status") not in EVIDENCE_STATUSES:
                    self.error(f"{evidence_path}.epistemic_status", f"допустимо: {sorted(EVIDENCE_STATUSES)}")
                self.require_text(evidence_item, "note", evidence_path)

            uncertainty = self.require_dict(item.get("uncertainty"), f"{path}.uncertainty")
            if uncertainty.get("class") not in UNCERTAINTY_CLASSES:
                self.error(f"{path}.uncertainty.class", f"допустимо: {sorted(UNCERTAINTY_CLASSES)}")
            self.require_text(uncertainty, "rationale", f"{path}.uncertainty")
            numeric_estimate = uncertainty.get("numeric_estimate")
            if numeric_estimate is not None:
                numeric = self.require_dict(numeric_estimate, f"{path}.uncertainty.numeric_estimate")
                if not isinstance(numeric.get("value"), (int, float)):
                    self.error(f"{path}.uncertainty.numeric_estimate.value", "ожидалось число")
                self.require_text(numeric, "scale", f"{path}.uncertainty.numeric_estimate")
                self.require_text(numeric, "source_ref", f"{path}.uncertainty.numeric_estimate")
                self.require_text(numeric, "date", f"{path}.uncertainty.numeric_estimate")

            interpretation = self.require_dict(item.get("outcome_interpretation"), f"{path}.outcome_interpretation")
            for key in (
                "support_observation",
                "contradiction_observation",
                "insufficient_data_condition",
                "decision_if_support",
                "decision_if_contradiction",
                "decision_if_insufficient",
            ):
                self.require_text(interpretation, key, f"{path}.outcome_interpretation")
            actions = (
                str(interpretation.get("decision_if_support", "")).strip(),
                str(interpretation.get("decision_if_contradiction", "")).strip(),
                str(interpretation.get("decision_if_insufficient", "")).strip(),
            )
            action_sets[hypothesis_id] = actions

            alternatives = self.require_list(item.get("alternative_explanations"), f"{path}.alternative_explanations")
            causal = primary_type == "causal-mechanistic" or "causal-mechanistic" in secondary_types
            if causal and not alternatives:
                self.error(f"{path}.alternative_explanations", "причинная гипотеза требует конкурирующее объяснение")
            if not alternatives and not item.get("alternatives_not_applicable_reason"):
                self.error(f"{path}.alternatives_not_applicable_reason", "объяснить отсутствие альтернатив")

            route = self.require_dict(item.get("proposed_route"), f"{path}.proposed_route")
            self._validate_route(route, f"{path}.proposed_route", hypothesis_id)
            if measurement_status == "gap" and route.get("target_atom") != "016":
                self.error(f"{path}.proposed_route.target_atom", "измерительный пробел маршрутизировать через 016")

        return portfolio_id, hypotheses, action_sets, measurement_gap_ids

    def _validate_art_179(
        self,
        art: dict[str, Any],
        portfolio_id: str,
        hypotheses: dict[str, dict[str, Any]],
        action_sets: dict[str, tuple[str, str, str]],
        execution_status: Any,
    ) -> tuple[list[str], dict[str, str]]:
        if art.get("artifact_id") != "ART-179":
            self.error("$.art_179.artifact_id", "ожидалось 'ART-179'")
        if str(art.get("schema_version")) != "0.1":
            self.error("$.art_179.schema_version", "ожидалась версия '0.1'")
        if art.get("portfolio_id") != portfolio_id:
            self.error("$.art_179.portfolio_id", "не совпадает с ART-178")

        dependencies = self.require_list(art.get("dependencies"), "$.art_179.dependencies")
        blocking_edges: list[tuple[str, str]] = []
        for idx, value in enumerate(dependencies):
            path = f"$.art_179.dependencies[{idx}]"
            item = self.require_dict(value, path)
            predecessor = self.require_text(item, "predecessor_hypothesis_id", path)
            dependent = self.require_text(item, "dependent_hypothesis_id", path)
            relation = item.get("relation")
            if predecessor not in hypotheses:
                self.error(f"{path}.predecessor_hypothesis_id", "неизвестная гипотеза")
            if dependent not in hypotheses:
                self.error(f"{path}.dependent_hypothesis_id", "неизвестная гипотеза")
            if predecessor == dependent:
                self.error(path, "самозависимость недопустима")
            if relation not in DEPENDENCY_RELATIONS:
                self.error(f"{path}.relation", f"допустимо: {sorted(DEPENDENCY_RELATIONS)}")
            self.require_text(item, "reason", path)
            if relation in {"blocks", "requires"}:
                blocking_edges.append((predecessor, dependent))
        self._check_cycles(blocking_edges)

        entries = self.require_list(art.get("priority_entries"), "$.art_179.priority_entries")
        effective_classes: dict[str, str] = {}
        seen: set[str] = set()
        for idx, value in enumerate(entries):
            path = f"$.art_179.priority_entries[{idx}]"
            item = self.require_dict(value, path)
            hypothesis_id = self.require_text(item, "hypothesis_id", path)
            if hypothesis_id not in hypotheses:
                self.error(f"{path}.hypothesis_id", "неизвестная гипотеза")
            if hypothesis_id in seen:
                self.error(f"{path}.hypothesis_id", "дублирующий профиль приоритета")
            seen.add(hypothesis_id)
            for key in (
                "criticality",
                "error_cost",
                "uncertainty",
                "unlocking",
                "information_value",
                "test_cost",
                "test_time",
                "accessibility",
                "redundancy",
            ):
                self.require_text(item, key, path)
            hard_gate = self.require_dict(item.get("hard_gate"), f"{path}.hard_gate")
            if not isinstance(hard_gate.get("applies"), bool):
                self.error(f"{path}.hard_gate.applies", "ожидалось логическое значение")
            self.require_text(hard_gate, "reason", f"{path}.hard_gate")

            ai_class = item.get("ai_proposed_class")
            human_class = item.get("human_approved_class")
            if ai_class not in PRIORITY_CLASSES:
                self.error(f"{path}.ai_proposed_class", f"допустимо: {sorted(PRIORITY_CLASSES)}")
            if human_class is not None and human_class not in PRIORITY_CLASSES:
                self.error(f"{path}.human_approved_class", f"допустимо: {sorted(PRIORITY_CLASSES)} или null")
            if execution_status == "complete_approved" and human_class not in PRIORITY_CLASSES:
                self.error(f"{path}.human_approved_class", "complete_approved требует человеческий класс")
            if human_class is not None:
                self.require_text(item, "human_rationale", path)
            effective = str(human_class or ai_class)
            effective_classes[hypothesis_id] = effective
            if effective in {"blocking", "high"} and len(set(action_sets.get(hypothesis_id, ()))) < 2:
                self.error(path, "высокий приоритет требует хотя бы двух различающихся действий по исходам")

            formal_voi = self.require_dict(item.get("formal_voi"), f"{path}.formal_voi")
            self._validate_formal_voi(formal_voi, f"{path}.formal_voi")

        missing_entries = set(hypotheses) - seen
        if missing_entries:
            self.error("$.art_179.priority_entries", f"нет профиля для: {sorted(missing_entries)}")

        bundles = self.require_list(art.get("test_bundles"), "$.art_179.test_bundles")
        for idx, value in enumerate(bundles):
            path = f"$.art_179.test_bundles[{idx}]"
            item = self.require_dict(value, path)
            self.require_text(item, "bundle_id", path)
            refs = self.require_list(item.get("hypothesis_ids"), f"{path}.hypothesis_ids")
            if len(refs) < 2:
                self.error(f"{path}.hypothesis_ids", "пакет должен объединять минимум две отдельные гипотезы")
            for ref in refs:
                if ref not in hypotheses:
                    self.error(f"{path}.hypothesis_ids", f"неизвестная гипотеза {ref}")
            self.require_text(item, "reason", path)

        final_order_raw = self.require_list(art.get("final_order"), "$.art_179.final_order")
        final_order = [str(value) for value in final_order_raw]
        if len(final_order) != len(set(final_order)):
            self.error("$.art_179.final_order", "очередь содержит дубли")
        for hypothesis_id in final_order:
            if hypothesis_id not in hypotheses:
                self.error("$.art_179.final_order", f"неизвестная гипотеза {hypothesis_id}")
        required_order = {hypothesis_id for hypothesis_id, priority in effective_classes.items() if priority != "deferred"}
        if set(final_order) != required_order:
            self.error("$.art_179.final_order", "очередь должна содержать все и только неотложенные гипотезы")
        order_index = {hypothesis_id: idx for idx, hypothesis_id in enumerate(final_order)}
        for predecessor, dependent in blocking_edges:
            if predecessor in order_index and dependent in order_index and order_index[predecessor] > order_index[dependent]:
                self.error("$.art_179.final_order", f"{predecessor} должен предшествовать {dependent}")

        return final_order, effective_classes

    def _validate_formal_voi(self, formal: dict[str, Any], path: str) -> None:
        used = formal.get("used")
        if not isinstance(used, bool):
            self.error(f"{path}.used", "ожидалось логическое значение")
            return
        if not used:
            self.require_text(formal, "reason", path)
            return
        options = self.require_list(formal.get("decision_options"), f"{path}.decision_options")
        probabilities = self.require_list(formal.get("state_probabilities"), f"{path}.state_probabilities")
        consequences = self.require_list(formal.get("consequences_or_utilities"), f"{path}.consequences_or_utilities")
        if len(options) < 2:
            self.error(f"{path}.decision_options", "формальный VOI требует минимум два варианта решения")
        if not probabilities or not consequences:
            self.error(path, "формальный VOI требует вероятности и последствия/полезности")
        total = 0.0
        for idx, value in enumerate(probabilities):
            item_path = f"{path}.state_probabilities[{idx}]"
            item = self.require_dict(value, item_path)
            self.require_text(item, "state", item_path)
            probability = item.get("probability")
            if not isinstance(probability, (int, float)) or not 0 <= probability <= 1:
                self.error(f"{item_path}.probability", "ожидалась вероятность от 0 до 1")
            else:
                total += float(probability)
            self.require_text(item, "source_ref", item_path)
        if probabilities and abs(total - 1.0) > 0.001:
            self.error(f"{path}.state_probabilities", f"сумма вероятностей {total:.6f}, ожидалось 1")
        if not isinstance(formal.get("information_cost"), (int, float)):
            self.error(f"{path}.information_cost", "ожидалось число")
        self.require_text(formal, "formula", path)
        self.require_text(formal, "calculation_ref", path)

    def _validate_routes(
        self, routes: list[Any], path: str, hypotheses: dict[str, dict[str, Any]]
    ) -> set[tuple[str, str]]:
        pairs: set[tuple[str, str]] = set()
        for idx, value in enumerate(routes):
            route_path = f"{path}[{idx}]"
            item = self.require_dict(value, route_path)
            hypothesis_id = self.require_text(item, "hypothesis_id", route_path)
            if hypothesis_id not in hypotheses:
                self.error(f"{route_path}.hypothesis_id", "неизвестная гипотеза")
            self._validate_route(item, route_path, hypothesis_id)
            pairs.add((hypothesis_id, str(item.get("target_atom"))))
        return pairs

    def _validate_route(self, item: dict[str, Any], path: str, hypothesis_id: str) -> None:
        target = str(item.get("target_atom"))
        if target not in ROUTE_ATOMS:
            self.error(f"{path}.target_atom", f"для 058 допустимо: {sorted(ROUTE_ATOMS)}")
        self.require_text(item, "reason", path)
        self.require_text(item, "handoff_question", path)
        self.require_list(item.get("required_inputs_or_gaps"), f"{path}.required_inputs_or_gaps")
        followups = item.get("anticipated_followup_atoms", [])
        followup_atoms = self.require_list(followups, f"{path}.anticipated_followup_atoms")
        for idx, followup in enumerate(followup_atoms):
            if str(followup) not in ROUTE_ATOMS:
                self.error(f"{path}.anticipated_followup_atoms[{idx}]", f"допустимо: {sorted(ROUTE_ATOMS)}")
        if target in {"067", "068", "069", "080"}:
            self.error(f"{path}.target_atom", f"{target} не является первичным доказательным маршрутом 058")

    def _validate_art_180(
        self,
        art: dict[str, Any],
        portfolio_id: str,
        hypotheses: dict[str, dict[str, Any]],
        final_order: list[str],
        effective_classes: dict[str, str],
        measurement_gap_ids: set[str],
        root_route_pairs: set[tuple[str, str]],
        execution_status: Any,
    ) -> None:
        if art.get("artifact_id") != "ART-180":
            self.error("$.art_180.artifact_id", "ожидалось 'ART-180'")
        if str(art.get("schema_version")) != "0.1":
            self.error("$.art_180.schema_version", "ожидалась версия '0.1'")
        if art.get("portfolio_id") != portfolio_id:
            self.error("$.art_180.portfolio_id", "не совпадает с ART-178/179")
        self.require_text(art, "dependent_decision", "$.art_180")
        self.require_text(art, "summary", "$.art_180")
        self.require_text(art, "art_178_ref", "$.art_180")
        self.require_text(art, "art_179_ref", "$.art_180")
        self.require_text(art, "stop_reason", "$.art_180")
        limitations = self.require_list(art.get("limitations"), "$.art_180.limitations")
        if not limitations:
            self.warn("$.art_180.limitations", "ограничения не указаны")
        disclaimer = self.require_text(art, "epistemic_disclaimer", "$.art_180")
        if disclaimer and "не доказатель" not in disclaimer.lower() and "not evidence" not in disclaimer.lower():
            self.error("$.art_180.epistemic_disclaimer", "нужно явно указать, что пакет не является доказательством")

        blocking = {str(value) for value in self.require_list(art.get("blocking_hypothesis_ids"), "$.art_180.blocking_hypothesis_ids")}
        high = {str(value) for value in self.require_list(art.get("high_priority_hypothesis_ids"), "$.art_180.high_priority_hypothesis_ids")}
        expected_blocking = {hypothesis_id for hypothesis_id, priority in effective_classes.items() if priority == "blocking"}
        expected_high = {hypothesis_id for hypothesis_id, priority in effective_classes.items() if priority == "high"}
        if blocking != expected_blocking:
            self.error("$.art_180.blocking_hypothesis_ids", "не совпадает с ART-179")
        if high != expected_high:
            self.error("$.art_180.high_priority_hypothesis_ids", "не совпадает с ART-179")

        deferred_values = self.require_list(art.get("deferred_hypotheses"), "$.art_180.deferred_hypotheses")
        deferred_ids: set[str] = set()
        for idx, value in enumerate(deferred_values):
            path = f"$.art_180.deferred_hypotheses[{idx}]"
            item = self.require_dict(value, path)
            hypothesis_id = self.require_text(item, "hypothesis_id", path)
            if hypothesis_id not in hypotheses:
                self.error(f"{path}.hypothesis_id", "неизвестная гипотеза")
            deferred_ids.add(hypothesis_id)
            self.require_text(item, "reason", path)
        expected_deferred = {hypothesis_id for hypothesis_id, priority in effective_classes.items() if priority == "deferred"}
        if deferred_ids != expected_deferred:
            self.error("$.art_180.deferred_hypotheses", "не совпадает с ART-179")

        gaps = self.require_list(art.get("measurement_gaps"), "$.art_180.measurement_gaps")
        gap_ids: set[str] = set()
        for idx, value in enumerate(gaps):
            path = f"$.art_180.measurement_gaps[{idx}]"
            item = self.require_dict(value, path)
            hypothesis_id = self.require_text(item, "hypothesis_id", path)
            gap_ids.add(hypothesis_id)
            self.require_text(item, "gap", path)
            if str(item.get("target_atom")) not in {"013", "016"}:
                self.error(f"{path}.target_atom", "измерительный пробел требует 013 или 016")
        if gap_ids != measurement_gap_ids:
            self.error("$.art_180.measurement_gaps", "не покрывает все measurement_contract.status=gap")

        self.require_list(art.get("hard_gates"), "$.art_180.hard_gates")
        art_routes = self.require_list(art.get("routes"), "$.art_180.routes")
        art_route_pairs = self._validate_routes(art_routes, "$.art_180.routes", hypotheses)
        if art_route_pairs != root_route_pairs:
            self.error("$.art_180.routes", "не совпадает с корневыми routes")

        updates = self.require_list(art.get("source_status_updates"), "$.art_180.source_status_updates")
        for idx, value in enumerate(updates):
            path = f"$.art_180.source_status_updates[{idx}]"
            item = self.require_dict(value, path)
            self.require_text(item, "source_ref", path)
            if item.get("status") not in SOURCE_UPDATE_STATUSES:
                self.error(f"{path}.status", f"допустимо: {sorted(SOURCE_UPDATE_STATUSES)}")

        approval = self.require_dict(art.get("human_approval"), "$.art_180.human_approval")
        if approval.get("required") is not True:
            self.error("$.art_180.human_approval.required", "human gate обязателен")
        approval_status = approval.get("status")
        if approval_status not in HUMAN_APPROVAL_STATUSES:
            self.error("$.art_180.human_approval.status", f"допустимо: {sorted(HUMAN_APPROVAL_STATUSES)}")
        self.require_text(approval, "decision_owner", "$.art_180.human_approval")
        self.require_text(approval, "rationale", "$.art_180.human_approval")
        approved_order = [str(value) for value in self.require_list(approval.get("approved_order"), "$.art_180.human_approval.approved_order")]
        if execution_status == "complete_approved":
            if approval_status != "approved":
                self.error("$.art_180.human_approval.status", "complete_approved требует approved")
            self.require_text(approval, "decision_source", "$.art_180.human_approval")
            if approved_order != final_order:
                self.error("$.art_180.human_approval.approved_order", "не совпадает с финальной очередью")
        if execution_status == "draft_pending_human_gate" and approval_status != "pending":
            self.error("$.art_180.human_approval.status", "draft_pending_human_gate требует pending")

    def _check_cycles(self, edges: list[tuple[str, str]]) -> None:
        graph: dict[str, list[str]] = defaultdict(list)
        nodes: set[str] = set()
        for source, target in edges:
            graph[source].append(target)
            nodes.update((source, target))
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node: str) -> bool:
            if node in visiting:
                return True
            if node in visited:
                return False
            visiting.add(node)
            if any(visit(child) for child in graph[node]):
                return True
            visiting.remove(node)
            visited.add(node)
            return False

        if any(visit(node) for node in nodes if node not in visited):
            self.error("$.art_179.dependencies", "циклическая блокировка требует явного разрыва")

    def _scan_forbidden_keys(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                key_norm = str(key).lower()
                if key_norm in FORBIDDEN_KEYS:
                    self.error(f"{path}.{key}", "поле относится к проверке/рейтингу вне границы АТОМА-058")
                self._scan_forbidden_keys(child, f"{path}.{key}")
        elif isinstance(value, list):
            for idx, child in enumerate(value):
                self._scan_forbidden_keys(child, f"{path}[{idx}]")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path, help="Путь к JSON-пакету АТОМА-058")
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
    print(f"OK: пакет АТОМА-058 валиден; предупреждений: {len(validator.warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
