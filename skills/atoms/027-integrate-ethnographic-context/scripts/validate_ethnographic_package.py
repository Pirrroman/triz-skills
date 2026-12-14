#!/usr/bin/env python3
"""Validate a machine-readable ATOM-027 ethnographic integration package."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


PACKAGE_STATUSES = {
    "qualifying",
    "blocked_no_human_field",
    "designing_framework",
    "awaiting_fieldwork",
    "integrating",
    "pending_sensitive_review",
    "validating",
    "ready_for_synthesis",
    "complete_no_supported_hypothesis",
    "skipped_not_applicable",
    "blocked",
}
MODES = {"local_field", "multi_sited_tracing"}
FIELD_ARTIFACTS = {"ART-054", "ART-055", "ART-058", "ART-059", "OTHER-HUMAN-FIELD"}
INTERVIEW_ARTIFACTS = {"ART-054", "ART-055"}
OBSERVATION_ARTIFACTS = {"ART-058", "ART-059"}
LAYERS = {
    "observed_episode",
    "participant_statement",
    "documentary_fact",
    "quantitative_fact",
    "reflexive_note",
    "ethnographic_interpretation",
}
PRIMARY_FIELD_LAYERS = {"observed_episode", "participant_statement"}
ORIGIN_TYPES = {"human_field", "document", "dataset", "researcher_reflexivity"}
PATTERN_TYPES = {
    "repeated_practice",
    "stable_contrast",
    "formal_actual_gap",
    "boundary_pattern",
    "sequence_or_transition",
    "candidate_context_mechanism",
    "critical_case",
    "other_explicit",
}
HYPOTHESIS_STATUSES = {"candidate", "strengthened", "weakened", "uncertain", "transferred"}
HUMAN_REVIEW_STATUSES = {"not_required", "pending", "approved", "revised", "rejected"}
ROUTE_ATOMS = {
    "017",
    "018",
    "019",
    "020",
    "028",
    "030",
    "034",
    "039",
    "040",
    "041",
    "042",
    "043",
    "044",
    "045",
    "049",
    "050",
    "051",
    "054",
    "055",
    "056",
    "058",
    "062",
    "080",
    "088",
}
FORBIDDEN_KEYS = {
    "synthetic_personas",
    "synthetic_field_episodes",
    "typical_quotes",
    "prevalence_percentages",
    "population_prevalence",
    "causal_effects",
    "proven_causes",
    "psychological_diagnoses",
    "business_recommendations",
    "final_management_decision",
    "universal_cultural_traits",
}


class Validator:
    def __init__(self, package: Any) -> None:
        self.package = package
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def require_mapping(self, value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            self.error(path, "ожидался объект")
            return {}
        return value

    def require_list(self, value: Any, path: str) -> list[Any]:
        if not isinstance(value, list):
            self.error(path, "ожидался массив")
            return []
        return value

    def require_keys(self, obj: dict[str, Any], path: str, fields: list[str]) -> None:
        for field in fields:
            if field not in obj:
                self.error(f"{path}.{field}", "обязательное поле отсутствует")

    def require_fields(self, obj: dict[str, Any], path: str, fields: list[str]) -> None:
        for field in fields:
            if field not in obj or obj[field] in (None, "", []):
                self.error(f"{path}.{field}", "обязательное поле отсутствует или пусто")

    def unique_ids(self, items: list[Any], path: str) -> set[str]:
        ids: set[str] = set()
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            identifier = item.get("id")
            if not identifier:
                self.error(f"{path}[{index}].id", "обязательный идентификатор отсутствует")
            elif str(identifier) in ids:
                self.error(f"{path}[{index}].id", f"дублирующийся идентификатор {identifier!r}")
            else:
                ids.add(str(identifier))
        return ids

    def scan_forbidden_keys(self, value: Any, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}"
                if key in FORBIDDEN_KEYS:
                    self.error(child_path, "поле нарушает эпистемическую границу АТОМА-027")
                self.scan_forbidden_keys(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                self.scan_forbidden_keys(child, f"{path}[{index}]")

    def validate(self) -> None:
        root = self.require_mapping(self.package, "$")
        if not root:
            return

        required_root = [
            "atom",
            "atom_version",
            "package_status",
            "mode",
            "research_assignment",
            "input_artifacts",
            "field_access",
            "framework",
            "evidence_items",
            "patterns",
            "hypotheses",
            "human_decisions",
            "routing",
            "playbook_context",
            "updated_artifacts",
            "artifacts",
            "guardrails",
            "limitations",
        ]
        self.require_keys(root, "$", required_root)
        self.scan_forbidden_keys(root)

        if str(root.get("atom")) != "027":
            self.error("$.atom", "ожидалось значение '027'")
        if str(root.get("atom_version")) != "0.3":
            self.error("$.atom_version", "валидатор рассчитан на версию '0.3'")

        status = root.get("package_status")
        if status not in PACKAGE_STATUSES:
            self.error("$.package_status", f"недопустимый статус {status!r}")
        ready = status == "ready_for_synthesis"
        completed_without_hypothesis = status == "complete_no_supported_hypothesis"
        released = ready or completed_without_hypothesis

        mode = root.get("mode")
        if mode not in MODES:
            self.error("$.mode", f"ожидался один из режимов {sorted(MODES)}")

        self.validate_assignment(root.get("research_assignment"))
        input_artifacts = self.require_list(root.get("input_artifacts"), "$.input_artifacts")
        artifact_types = self.validate_input_artifacts(input_artifacts, released)
        self.validate_field_access(root.get("field_access"), released)
        perspective_ids, lens_ids = self.validate_framework(root.get("framework"), mode, released)

        evidence = self.require_list(root.get("evidence_items"), "$.evidence_items")
        evidence_ids, field_evidence_ids, modalities, external_context_used = self.validate_evidence(
            evidence, artifact_types, released
        )
        hypotheses = self.require_list(root.get("hypotheses"), "$.hypotheses")
        hypothesis_ids = self.validate_hypotheses(hypotheses, evidence_ids, released)
        patterns = self.require_list(root.get("patterns"), "$.patterns")
        pattern_ids, sensitive_found = self.validate_patterns(
            patterns,
            evidence_ids,
            field_evidence_ids,
            perspective_ids,
            lens_ids,
            hypothesis_ids,
            released,
        )
        self.check_hypothesis_pattern_refs(hypotheses, pattern_ids)
        sensitive_found = sensitive_found or any(
            isinstance(h, dict) and h.get("sensitive") is True for h in hypotheses
        )

        decisions = self.require_list(root.get("human_decisions"), "$.human_decisions")
        self.validate_human_decisions(decisions, released, sensitive_found)
        routing = self.require_list(root.get("routing"), "$.routing")
        self.validate_routing(routing, hypothesis_ids, ready)
        self.validate_playbook(root.get("playbook_context"), modalities, status)
        updated = self.require_list(root.get("updated_artifacts"), "$.updated_artifacts")
        self.validate_updated_artifacts(updated, external_context_used, released)
        self.validate_artifacts(root.get("artifacts"), released)
        self.validate_guardrails(root.get("guardrails"))

        limitations = self.require_list(root.get("limitations"), "$.limitations")
        if released and not limitations:
            self.warn("$.limitations", "подтвердить, что ограничения действительно отсутствуют")

        if ready:
            if not field_evidence_ids:
                self.error("$.evidence_items", "готовый пакет требует фактического человеческого поля")
            if not patterns:
                self.error("$.patterns", "ready_for_synthesis требует хотя бы одну трассируемую закономерность")
            if not hypotheses:
                self.error("$.hypotheses", "ready_for_synthesis требует хотя бы одну проверяемую гипотезу")
            if not routing:
                self.error("$.routing", "готовая гипотеза должна иметь маршрут проверки/синтеза")

        if completed_without_hypothesis:
            if hypotheses:
                self.error("$.hypotheses", "статус complete_no_supported_hypothesis несовместим с непустым реестром")
            if not limitations:
                self.error("$.limitations", "нужно объяснить отсутствие поддержанной гипотезы")

        if status in {"blocked_no_human_field", "awaiting_fieldwork"} and (patterns or hypotheses):
            self.error("$", "при отсутствии поля нельзя выпускать содержательные АРТ-069/070")

    def validate_assignment(self, value: Any) -> None:
        obj = self.require_mapping(value, "$.research_assignment")
        self.require_fields(
            obj,
            "$.research_assignment",
            ["id", "version", "research_question", "dependent_decision", "scope", "why_context_integration"],
        )

    def validate_input_artifacts(self, items: list[Any], released: bool) -> set[str]:
        types: set[str] = set()
        for index, item in enumerate(items):
            path = f"$.input_artifacts[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["id", "artifact_type", "version", "status", "reference", "use_permitted"])
            artifact_type = str(obj.get("artifact_type"))
            types.add(artifact_type)
            if artifact_type in FIELD_ARTIFACTS and obj.get("use_permitted") is not True:
                self.error(f"{path}.use_permitted", "полевой материал должен быть разрешён для текущей цели")
            if artifact_type == "OTHER-HUMAN-FIELD" and not obj.get("authorization_ref"):
                self.error(path, "другой полевой материал требует authorization_ref")
        self.unique_ids(items, "$.input_artifacts")
        if released and "ART-001" not in types:
            self.error("$.input_artifacts", "для выпуска требуется АРТ-001")
        if released and not (types & FIELD_ARTIFACTS):
            self.error("$.input_artifacts", "для выпуска нужен АРТ-054/055/058/059 или разрешённый эквивалент")
        return types

    def validate_field_access(self, value: Any, released: bool) -> None:
        obj = self.require_mapping(value, "$.field_access")
        fields = [
            "real_human_field_present",
            "reuse_permitted",
            "consent_rules_known",
            "confidentiality_rules_known",
            "safety_rules_known",
            "human_researcher_or_owner_available",
        ]
        self.require_keys(obj, "$.field_access", fields)
        if released:
            for field in fields:
                if obj.get(field) is not True:
                    self.error(f"$.field_access.{field}", "для выпуска ожидалось true")

    def validate_framework(
        self, value: Any, mode: Any, released: bool
    ) -> tuple[set[str], set[str]]:
        obj = self.require_mapping(value, "$.framework")
        required = [
            "id",
            "version",
            "research_question",
            "dependent_decision",
            "unit_of_analysis",
            "field_boundary",
            "excluded_scope",
            "mode",
            "perspectives",
            "perspective_gaps",
            "context_lenses",
            "field_nodes",
            "trace_objects",
            "negative_case_plan",
            "sufficiency_criterion",
            "reflexivity",
            "human_checkpoints",
        ]
        self.require_fields(obj, "$.framework", required)
        if obj.get("mode") != mode:
            self.error("$.framework.mode", "режим должен совпадать с $.mode")

        perspectives = self.require_list(obj.get("perspectives"), "$.framework.perspectives")
        for index, item in enumerate(perspectives):
            p = self.require_mapping(item, f"$.framework.perspectives[{index}]")
            self.require_fields(p, f"$.framework.perspectives[{index}]", ["id", "role_or_position", "coverage_status"])
        perspective_ids = self.unique_ids(perspectives, "$.framework.perspectives")

        lenses = self.require_list(obj.get("context_lenses"), "$.framework.context_lenses")
        for index, item in enumerate(lenses):
            p = self.require_mapping(item, f"$.framework.context_lenses[{index}]")
            self.require_fields(p, f"$.framework.context_lenses[{index}]", ["id", "lens", "hypothesized_link", "evidence_class"])
        lens_ids = self.unique_ids(lenses, "$.framework.context_lenses")

        nodes = self.require_list(obj.get("field_nodes"), "$.framework.field_nodes")
        trace_objects = self.require_list(obj.get("trace_objects"), "$.framework.trace_objects")
        if mode == "multi_sited_tracing":
            if len(nodes) < 2:
                self.error("$.framework.field_nodes", "многоузловой режим требует минимум два обоснованных узла")
            if not trace_objects:
                self.error("$.framework.trace_objects", "многоузловой режим требует объект прослеживания")
        if released and not perspectives:
            self.error("$.framework.perspectives", "для выпуска нужна карта перспектив")
        if released and not lenses:
            self.error("$.framework.context_lenses", "для выпуска нужен хотя бы один обоснованный ракурс")
        return perspective_ids, lens_ids

    def validate_evidence(
        self, items: list[Any], artifact_types: set[str], released: bool
    ) -> tuple[set[str], set[str], set[str], bool]:
        field_ids: set[str] = set()
        modalities: set[str] = set()
        external_context_used = False
        for index, item in enumerate(items):
            path = f"$.evidence_items[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(
                obj,
                path,
                [
                    "id",
                    "layer",
                    "source_artifact_type",
                    "origin_type",
                    "reference",
                    "context",
                    "synthetic",
                    "use_permitted",
                    "external_context",
                ],
            )
            layer = obj.get("layer")
            if layer not in LAYERS:
                self.error(f"{path}.layer", f"недопустимый доказательный слой {layer!r}")
            origin = obj.get("origin_type")
            if origin not in ORIGIN_TYPES:
                self.error(f"{path}.origin_type", f"недопустимое происхождение {origin!r}")
            source_type = str(obj.get("source_artifact_type"))
            if source_type not in artifact_types and source_type not in {"ART-004", "EXTERNAL-SOURCE", "RESEARCHER-NOTE"}:
                self.warn(f"{path}.source_artifact_type", "тип отсутствует во входных артефактах")
            if obj.get("synthetic") is not False:
                self.error(f"{path}.synthetic", "синтетический материал нельзя считать свидетельством")
            if obj.get("use_permitted") is not True:
                self.error(f"{path}.use_permitted", "использование свидетельства не подтверждено")
            if layer in PRIMARY_FIELD_LAYERS:
                if origin != "human_field":
                    self.error(f"{path}.origin_type", "первичный эпизод/высказывание должен происходить из человеческого поля")
                if source_type not in FIELD_ARTIFACTS:
                    self.error(f"{path}.source_artifact_type", "нужен АРТ-054/055/058/059 или разрешённый эквивалент")
                if obj.get("id"):
                    field_ids.add(str(obj.get("id")))
            if source_type in INTERVIEW_ARTIFACTS:
                modalities.add("interview")
            if source_type in OBSERVATION_ARTIFACTS:
                modalities.add("observation")
            if obj.get("external_context") is True:
                external_context_used = True
                if layer not in {"documentary_fact", "quantitative_fact"}:
                    self.warn(path, "внешний контекст обычно хранится как документальный/количественный факт")
        evidence_ids = self.unique_ids(items, "$.evidence_items")
        if released and not field_ids:
            self.error("$.evidence_items", "для выпуска нужен хотя бы один трассируемый полевой эпизод/голос")
        return evidence_ids, field_ids, modalities, external_context_used

    def validate_patterns(
        self,
        items: list[Any],
        evidence_ids: set[str],
        field_evidence_ids: set[str],
        perspective_ids: set[str],
        lens_ids: set[str],
        hypothesis_ids: set[str],
        released: bool,
    ) -> tuple[set[str], bool]:
        sensitive_found = False
        for index, item in enumerate(items):
            path = f"$.patterns[{index}]"
            obj = self.require_mapping(item, path)
            required = [
                "id",
                "pattern_type",
                "unit_or_situation",
                "evidence_ids",
                "perspective_ids",
                "context_lens_ids",
                "interpretation",
                "counterexample_search",
                "conditions_present",
                "conditions_absent",
                "evidence_strength",
                "alternative_reading",
                "reflexive_limitations",
                "human_review_status",
                "hypothesis_ids",
                "prevalence_claimed",
                "causality_claimed",
                "sensitive",
            ]
            self.require_keys(obj, path, required)
            self.require_fields(
                obj,
                path,
                ["id", "pattern_type", "unit_or_situation", "evidence_ids", "interpretation", "counterexample_search", "evidence_strength", "alternative_reading", "human_review_status"],
            )
            if obj.get("pattern_type") not in PATTERN_TYPES:
                self.error(f"{path}.pattern_type", "неизвестный тип закономерности")
            refs = self.require_list(obj.get("evidence_ids"), f"{path}.evidence_ids")
            for ref in refs:
                if str(ref) not in evidence_ids:
                    self.error(f"{path}.evidence_ids", f"неизвестное свидетельство {ref!r}")
            if not ({str(x) for x in refs} & field_evidence_ids):
                self.error(f"{path}.evidence_ids", "закономерность должна опираться на фактическое человеческое поле")
            self.check_refs(obj.get("perspective_ids"), perspective_ids, f"{path}.perspective_ids", "перспектива")
            self.check_refs(obj.get("context_lens_ids"), lens_ids, f"{path}.context_lens_ids", "ракурс")
            self.check_refs(obj.get("hypothesis_ids"), hypothesis_ids, f"{path}.hypothesis_ids", "гипотеза")

            counter = self.require_mapping(obj.get("counterexample_search"), f"{path}.counterexample_search")
            self.require_fields(counter, f"{path}.counterexample_search", ["status", "searched_for", "result"])
            if released and counter.get("status") not in {"searched_found", "searched_none_found", "not_applicable_justified"}:
                self.error(f"{path}.counterexample_search.status", "поиск отрицательных случаев не завершён")
            if obj.get("prevalence_claimed") is not False:
                self.error(f"{path}.prevalence_claimed", "этнографическая закономерность не является распространённостью")
            if obj.get("causality_claimed") is not False:
                self.error(f"{path}.causality_claimed", "кандидатный механизм не является доказанной причиной")
            review = obj.get("human_review_status")
            if review not in HUMAN_REVIEW_STATUSES:
                self.error(f"{path}.human_review_status", "неизвестный статус человеческой проверки")
            if obj.get("sensitive") is True:
                sensitive_found = True
                if released and review not in {"approved", "revised"}:
                    self.error(f"{path}.human_review_status", "чувствительная интерпретация требует человека")
        return self.unique_ids(items, "$.patterns"), sensitive_found

    def validate_hypotheses(
        self, items: list[Any], evidence_ids: set[str], released: bool
    ) -> set[str]:
        for index, item in enumerate(items):
            path = f"$.hypotheses[{index}]"
            obj = self.require_mapping(item, path)
            required = [
                "id",
                "version",
                "source_pattern_ids",
                "statement",
                "mechanism",
                "supporting_evidence_ids",
                "counterevidence_ids",
                "alternative_explanations",
                "applicability_boundaries",
                "observable_implications",
                "falsifiers_or_weakeners",
                "additional_data",
                "route_atom",
                "status",
                "confidence_label",
                "sensitive",
                "human_review_status",
            ]
            self.require_keys(obj, path, required)
            self.require_fields(
                obj,
                path,
                ["id", "version", "source_pattern_ids", "statement", "mechanism", "supporting_evidence_ids", "alternative_explanations", "applicability_boundaries", "observable_implications", "falsifiers_or_weakeners", "route_atom", "status", "confidence_label", "human_review_status"],
            )
            self.check_refs(obj.get("supporting_evidence_ids"), evidence_ids, f"{path}.supporting_evidence_ids", "свидетельство")
            self.check_refs(obj.get("counterevidence_ids"), evidence_ids, f"{path}.counterevidence_ids", "свидетельство")
            alternatives = self.require_list(obj.get("alternative_explanations"), f"{path}.alternative_explanations")
            if not alternatives:
                self.error(f"{path}.alternative_explanations", "нужна минимум одна правдоподобная альтернатива")
            implications = self.require_list(obj.get("observable_implications"), f"{path}.observable_implications")
            if not implications:
                self.error(f"{path}.observable_implications", "нужны наблюдаемые следствия")
            falsifiers = self.require_list(obj.get("falsifiers_or_weakeners"), f"{path}.falsifiers_or_weakeners")
            if not falsifiers:
                self.error(f"{path}.falsifiers_or_weakeners", "нужно условие ослабления/опровержения")
            route = str(obj.get("route_atom")).zfill(3)
            if route not in ROUTE_ATOMS:
                self.error(f"{path}.route_atom", f"недопустимый маршрут {obj.get('route_atom')!r}")
            if obj.get("status") not in HYPOTHESIS_STATUSES:
                self.error(f"{path}.status", "неизвестный статус гипотезы")
            if isinstance(obj.get("confidence_label"), (int, float)):
                self.error(f"{path}.confidence_label", "не использовать псевдоточную числовую вероятность")
            review = obj.get("human_review_status")
            if review not in HUMAN_REVIEW_STATUSES:
                self.error(f"{path}.human_review_status", "неизвестный статус человеческой проверки")
            if released and obj.get("sensitive") is True and review not in {"approved", "revised"}:
                self.error(f"{path}.human_review_status", "чувствительная гипотеза требует человека")
        return self.unique_ids(items, "$.hypotheses")

    def check_hypothesis_pattern_refs(self, hypotheses: list[Any], pattern_ids: set[str]) -> None:
        for index, item in enumerate(hypotheses):
            if not isinstance(item, dict):
                continue
            self.check_refs(
                item.get("source_pattern_ids"),
                pattern_ids,
                f"$.hypotheses[{index}].source_pattern_ids",
                "закономерность",
            )

    def check_refs(self, value: Any, known: set[str], path: str, label: str) -> None:
        refs = self.require_list(value, path)
        for ref in refs:
            if str(ref) not in known:
                self.error(path, f"неизвестная {label}: {ref!r}")

    def validate_human_decisions(self, items: list[Any], released: bool, sensitive: bool) -> None:
        approved: set[str] = set()
        for index, item in enumerate(items):
            path = f"$.human_decisions[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["checkpoint", "actor", "status", "decision", "rationale"])
            if obj.get("status") in {"approved", "revised"}:
                approved.add(str(obj.get("checkpoint")))
        if released:
            for checkpoint in ("field_access", "framework", "release"):
                if checkpoint not in approved:
                    self.error("$.human_decisions", f"нет утверждённой контрольной точки {checkpoint!r}")
            if sensitive and "sensitive_interpretation" not in approved:
                self.error("$.human_decisions", "чувствительные трактовки требуют sensitive_interpretation")

    def validate_routing(self, items: list[Any], hypothesis_ids: set[str], ready: bool) -> None:
        for index, item in enumerate(items):
            path = f"$.routing[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["id", "target_atom", "purpose", "status"])
            route = str(obj.get("target_atom")).zfill(3)
            if route not in ROUTE_ATOMS:
                self.error(f"{path}.target_atom", f"неизвестный маршрут {obj.get('target_atom')!r}")
            hypothesis_id = obj.get("hypothesis_id")
            if hypothesis_id and str(hypothesis_id) not in hypothesis_ids:
                self.error(f"{path}.hypothesis_id", "ссылка на неизвестную гипотезу")
            if ready and route not in {"080", "088"} and not hypothesis_id:
                self.error(f"{path}.hypothesis_id", "проверочный маршрут должен ссылаться на гипотезу")
        self.unique_ids(items, "$.routing")

    def validate_playbook(self, value: Any, modalities: set[str], status: Any) -> None:
        obj = self.require_mapping(value, "$.playbook_context")
        self.require_keys(obj, "$.playbook_context", ["active"])
        if obj.get("active") is not True:
            if status == "skipped_not_applicable" and not obj.get("skipped_reason"):
                self.error("$.playbook_context.skipped_reason", "для пропуска узла нужна причина")
            return
        self.require_fields(
            obj,
            "$.playbook_context",
            ["playbook_id", "node_id", "qualified_stream_count", "next_node"],
        )
        if obj.get("playbook_id") != "PB-003" or obj.get("node_id") != "PB3-N032":
            self.error("$.playbook_context", "этот контракт рассчитан на PB-003 / PB3-N032")
        if not {"interview", "observation"}.issubset(modalities):
            self.error("$.playbook_context", "PB3-N032 требует одновременно интервью и наблюдение")
        count = obj.get("qualified_stream_count")
        if not isinstance(count, int) or count < 1:
            self.error("$.playbook_context.qualified_stream_count", "ожидалось целое число >= 1")
            return
        expected = "PB3-N033" if count >= 2 else "PB3-N034"
        if obj.get("next_node") != expected:
            self.error("$.playbook_context.next_node", f"при числе потоков {count} ожидался {expected}")

    def validate_updated_artifacts(self, items: list[Any], external: bool, released: bool) -> None:
        normalized = {
            str(item.get("artifact_type"))
            for item in items
            if isinstance(item, dict) and item.get("artifact_type")
        }
        for index, item in enumerate(items):
            path = f"$.updated_artifacts[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["artifact_type", "version", "reference"])
        if external and released and "ART-004" not in normalized:
            self.error("$.updated_artifacts", "внешний контекст требует обновлённый АРТ-004")

    def validate_artifacts(self, value: Any, released: bool) -> None:
        obj = self.require_mapping(value, "$.artifacts")
        for artifact in ("ART-068", "ART-069", "ART-070", "ART-071"):
            if artifact not in obj:
                self.error(f"$.artifacts.{artifact}", "обязательная оболочка отсутствует")
            elif released and not isinstance(obj.get(artifact), dict):
                self.error(f"$.artifacts.{artifact}", "ожидался объект")
            elif released and artifact != "ART-070" and not obj.get(artifact):
                self.error(f"$.artifacts.{artifact}", "для выпуска оболочка не должна быть пустой")

    def validate_guardrails(self, value: Any) -> None:
        obj = self.require_mapping(value, "$.guardrails")
        fields = [
            "synthetic_field_used",
            "statistical_prevalence_claimed",
            "causal_proof_claimed",
            "generic_text_analysis_performed",
            "management_decision_made",
            "full_ethnography_claimed",
        ]
        self.require_keys(obj, "$.guardrails", fields)
        for field in fields:
            if obj.get(field) is not False:
                self.error(f"$.guardrails.{field}", "должно быть false для АТОМА-027")


def load_package(argument: str) -> Any:
    if argument == "-":
        return json.load(sys.stdin)
    with Path(argument).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Использование: validate_ethnographic_package.py <package.json|->", file=sys.stderr)
        return 2
    try:
        package = load_package(argv[1])
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2

    validator = Validator(package)
    validator.validate()
    for warning in validator.warnings:
        print(f"WARNING: {warning}")
    for error in validator.errors:
        print(f"ERROR: {error}")
    if validator.errors:
        print(f"FAIL: {len(validator.errors)} error(s), {len(validator.warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(validator.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
