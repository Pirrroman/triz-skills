#!/usr/bin/env python3
"""Validate an ATOM-014 external-context JSON package.

The validator checks structure and internal consistency. It cannot verify that
external claims are true, that a source is authoritative, or that a human had
the stated authority.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


LENSES = {
    "political",
    "economic",
    "social",
    "technological",
    "environmental",
    "legal",
}
TEMPORAL_STATUSES = {
    "current_condition",
    "persistent_trend",
    "emerging_signal",
    "potential_disruption",
    "context_hypothesis",
}
AXES = (
    "materiality",
    "evidence_strength",
    "future_uncertainty",
    "time_proximity",
    "change_velocity",
)
AXIS_LEVELS = {"low", "medium", "high", "unknown", "not_applicable"}
DELTA_STATUSES = {
    "new",
    "strengthened",
    "weakened",
    "confirmed",
    "refuted",
    "retired",
    "unchanged",
}
RELATIONSHIP_TYPES = {
    "co_occurs",
    "amplifies",
    "weakens",
    "transmits_influence",
    "creates_dependency",
    "conflicts_with",
    "possible_causal_hypothesis",
    "other_defined",
}
EVIDENCE_STATUSES = {
    "observed_association",
    "analytical_interaction",
    "hypothesis",
    "requires_verification",
}
CONSEQUENCE_TYPES = {
    "confirms",
    "challenges",
    "expands_scope",
    "creates_constraint_candidate",
    "makes_assumption_critical",
    "requires_metric",
    "opens_future_option",
    "creates_risk",
    "requires_monitoring",
}
ROOT_STATUSES = {
    "qualifying",
    "scoping",
    "scanning",
    "normalizing",
    "mapping_interactions",
    "deriving_implications",
    "pending_human_approval",
    "blocked_inputs",
    "research_gap",
    "reentry_required",
    "scope_rebase_required",
    "not_applicable",
    "blocked",
    "complete",
}
PROFILES = {
    "standalone",
    "pb001_disrupt",
    "pb002_quarterly_trends",
    "pb003_innovation_potential",
}
APPROVAL_STATUSES = {
    "pending",
    "approved",
    "approved_with_changes",
    "rejected",
    "not_required",
}
APPROVED = {"approved", "approved_with_changes"}
COMPARABILITY = {"compatible", "partially_compatible", "incompatible"}
COVERAGE_STATUSES = {
    "material_factors_found",
    "no_material_factors_found",
    "insufficient_evidence",
    "out_of_scope_with_approval",
}
USAGE_SEMANTICS = {
    "direct_input",
    "conditional_input",
    "optional_context",
    "context_only",
    "reentry_request",
}
SOURCE_TYPES = {
    "official_law",
    "official_statistics",
    "primary_document",
    "regulatory_registry",
    "peer_reviewed",
    "industry_data",
    "news_signal",
    "secondary_review",
    "internal_qualified",
    "other_defined",
}
FORBIDDEN_SCORE_KEYS = {
    "overall_score",
    "integrated_score",
    "composite_score",
    "universal_score",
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


def approval_status(value: Any) -> str | None:
    if isinstance(value, dict):
        status = value.get("status")
        return status if isinstance(status, str) else None
    return None


class Validator:
    def __init__(self, data: Any) -> None:
        self.data = data
        self.issues: list[Issue] = []
        self.complete = isinstance(data, dict) and data.get("status") == "complete"
        self.ids: dict[str, str] = {}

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

    def add_id(self, value: Any, path: str) -> None:
        if not nonempty(value):
            self.error(path, "требуется устойчивый ИД")
            return
        if value in self.ids:
            self.error(path, f"дублирует ИД из {self.ids[value]}")
            return
        self.ids[value] = path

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

    def walk_forbidden_scores(self, value: Any, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}"
                if key in FORBIDDEN_SCORE_KEYS:
                    self.error(child_path, "универсальный интегральный балл запрещён по умолчанию")
                self.walk_forbidden_scores(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                self.walk_forbidden_scores(child, f"{path}[{index}]")

    def validate(self) -> list[Issue]:
        if not isinstance(self.data, dict):
            return [Issue("error", "$", "корень JSON должен быть объектом")]

        self.walk_forbidden_scores(self.data)
        self.validate_root()
        return self.issues

    def validate_root(self) -> None:
        d = self.data
        if d.get("schema_version") != "0.4":
            self.error("$.schema_version", "ожидается схема 0.4")
        if d.get("atom") != "014":
            self.error("$.atom", "ожидается АТОМ 014")
        self.check_enum(d.get("status"), ROOT_STATUSES, "$.status")
        self.check_enum(d.get("mode"), {"BASELINE", "PERIODIC_DELTA"}, "$.mode")
        self.check_enum(d.get("execution_profile"), PROFILES, "$.execution_profile")

        context = self.require_dict(d, "execution_context", "$")
        art_124 = self.require_dict(d, "art_124", "$")
        art_125 = self.require_dict(d, "art_125", "$")
        art_126 = self.require_dict(d, "art_126", "$")
        art_127 = self.require_dict(d, "art_127", "$")
        art_128 = self.require_dict(d, "art_128", "$")

        self.validate_context(context)
        geo_ids, horizon_ids, extra_tags = self.validate_art_124(art_124)
        source_ids, factor_ids, high_material_factors, hypothesis_routes = self.validate_art_125(
            art_125, geo_ids, horizon_ids, extra_tags
        )
        relationship_ids = self.validate_art_126(art_126, factor_ids, source_ids)
        implication_ids, research_ids, reentry_ids, monitoring_ids = self.validate_art_127(
            art_127, factor_ids, relationship_ids
        )
        self.validate_cross_factor_requirements(
            high_material_factors,
            hypothesis_routes,
            art_127,
            implication_ids,
            research_ids,
        )
        self.validate_art_128(
            art_128,
            factor_ids,
            relationship_ids,
            implication_ids,
            research_ids,
            reentry_ids,
            monitoring_ids,
        )

    def validate_context(self, ctx: dict[str, Any]) -> None:
        path = "$.execution_context"
        for key in ("run_id", "analysis_date", "purpose", "supported_decision", "owner"):
            self.require_text(ctx, key, path)
        frame = self.require_dict(ctx, "frame", path)
        for key in ("id", "version", "approval_status"):
            self.require_text(frame, key, f"{path}.frame")
        if self.complete and frame.get("approval_status") not in APPROVED:
            self.error(f"{path}.frame.approval_status", "для complete рамка должна быть утверждена")
        for key in ("input_artifacts", "limitations"):
            self.require_list(ctx, key, path)
        self.require_text(ctx, "current_fact_policy", path)
        self.require_dict(ctx, "tool_access", path)

    def validate_artifact_header(self, art: dict[str, Any], expected_id: str, path: str) -> None:
        if art.get("artifact_id") != expected_id:
            self.error(f"{path}.artifact_id", f"ожидается {expected_id}")
        self.require_text(art, "version", path)

    def validate_art_124(self, art: dict[str, Any]) -> tuple[set[str], set[str], set[str]]:
        path = "$.art_124"
        self.validate_artifact_header(art, "АРТ-124", path)
        for key in (
            "frame_ref",
            "purpose",
            "decision_question",
            "relevance_rule",
            "materiality_rule",
            "contradiction_policy",
            "sufficiency_rule",
            "owner",
        ):
            self.require_text(art, key, path)
        focus = self.require_dict(art, "focus_system", path)
        for key in ("id", "name", "included", "excluded", "rationale"):
            self.require_text(focus, key, f"{path}.focus_system")

        geographies = self.require_list(art, "geographies", path)
        horizons = self.require_list(art, "horizons", path)
        if not geographies:
            self.incomplete(f"{path}.geographies", "нужна хотя бы одна география")
        if not horizons:
            self.incomplete(f"{path}.horizons", "нужен хотя бы один горизонт")
        geo_ids: set[str] = set()
        for i, item in enumerate(geographies):
            p = f"{path}.geographies[{i}]"
            if not isinstance(item, dict):
                self.error(p, "ожидается объект")
                continue
            gid = self.require_text(item, "id", p)
            if gid in geo_ids:
                self.error(f"{p}.id", "дублирующийся ИД географии")
            geo_ids.add(gid)
            for key in ("level", "name", "rationale"):
                self.require_text(item, key, p)

        horizon_ids: set[str] = set()
        for i, item in enumerate(horizons):
            p = f"{path}.horizons[{i}]"
            if not isinstance(item, dict):
                self.error(p, "ожидается объект")
                continue
            hid = self.require_text(item, "id", p)
            if hid in horizon_ids:
                self.error(f"{p}.id", "дублирующийся ИД горизонта")
            horizon_ids.add(hid)
            for key in ("label", "rationale"):
                self.require_text(item, key, p)
            if not nonempty(item.get("start")) and not nonempty(item.get("end")):
                self.incomplete(p, "требуется start или end/относительное описание горизонта")

        lenses = self.require_list(art, "required_lenses", path)
        if set(lenses) != LENSES or len(lenses) != len(LENSES):
            self.error(f"{path}.required_lenses", "должны присутствовать ровно шесть канонических линз")
        extra_tags_raw = self.require_list(art, "additional_tags", path)
        extra_tags = {tag for tag in extra_tags_raw if nonempty(tag)}
        if len(extra_tags) != len(extra_tags_raw):
            self.error(f"{path}.additional_tags", "дополнительные теги должны быть непустыми строками без дублей")

        policy = self.require_dict(art, "evidence_policy", path)
        for key in ("preferred_source_types", "required_source_fields"):
            self.require_list(policy, key, f"{path}.evidence_policy")
        for key in ("critical_claim_standard", "conflict_handling", "unverified_status"):
            self.require_text(policy, key, f"{path}.evidence_policy")
        if policy.get("no_model_memory_for_current_facts") is not True:
            self.error(
                f"{path}.evidence_policy.no_model_memory_for_current_facts",
                "должно быть true",
            )
        self.require_dict(art, "research_boundary", path)
        boundary = art.get("research_boundary", {})
        if isinstance(boundary, dict):
            if not isinstance(boundary.get("light_fact_check_allowed"), bool):
                self.error(
                    f"{path}.research_boundary.light_fact_check_allowed",
                    "ожидается boolean",
                )
            self.require_text(boundary, "route_atom", f"{path}.research_boundary")
        self.require_list(art, "human_gates", path)

        if self.data.get("mode") == "PERIODIC_DELTA":
            previous = art.get("previous_snapshot")
            comparable = art.get("comparability")
            if not isinstance(previous, dict):
                self.error(f"{path}.previous_snapshot", "обязателен для PERIODIC_DELTA")
            else:
                self.require_text(previous, "snapshot_date", f"{path}.previous_snapshot")
                refs = self.require_list(previous, "artifact_refs", f"{path}.previous_snapshot")
                expected = {"АРТ-124", "АРТ-125", "АРТ-126", "АРТ-127", "АРТ-128"}
                present = {str(ref).split("@")[0] for ref in refs}
                if present != expected:
                    self.error(f"{path}.previous_snapshot.artifact_refs", "нужны ссылки на предыдущие АРТ-124–128")
                if previous.get("approval_status") not in APPROVED:
                    self.error(f"{path}.previous_snapshot.approval_status", "предыдущий срез должен быть утверждён")
            if not isinstance(comparable, dict):
                self.error(f"{path}.comparability", "обязателен для PERIODIC_DELTA")
            else:
                self.check_enum(comparable.get("status"), COMPARABILITY, f"{path}.comparability.status")
                self.require_list(comparable, "dimensions_checked", f"{path}.comparability")
                if comparable.get("status") == "incompatible" and self.complete:
                    self.error(f"{path}.comparability.status", "несопоставимый срез нельзя завершить как delta")
        return geo_ids, horizon_ids, extra_tags

    def validate_art_125(
        self,
        art: dict[str, Any],
        geo_ids: set[str],
        horizon_ids: set[str],
        extra_tags: set[str],
    ) -> tuple[set[str], set[str], set[str], dict[str, str]]:
        path = "$.art_125"
        self.validate_artifact_header(art, "АРТ-125", path)
        self.require_text(art, "art_124_ref", path)
        sources = self.require_list(art, "sources", path)
        records = self.require_list(art, "records", path)
        source_ids: set[str] = set()
        for i, source in enumerate(sources):
            p = f"{path}.sources[{i}]"
            if not isinstance(source, dict):
                self.error(p, "ожидается объект")
                continue
            sid = self.require_text(source, "id", p)
            if sid in source_ids:
                self.error(f"{p}.id", "дублирующийся ИД источника")
            source_ids.add(sid)
            self.add_id(sid, f"{p}.id")
            self.check_enum(source.get("source_type"), SOURCE_TYPES, f"{p}.source_type")
            for key in (
                "title",
                "publisher_or_owner",
                "url_or_locator",
                "geography",
                "checked_at",
                "supports_claim",
                "method_or_definition",
                "quality_note",
                "access_status",
            ):
                self.require_text(source, key, p)
            if not nonempty(source.get("published_at")) and not nonempty(source.get("period_covered")):
                self.incomplete(p, "требуется published_at или period_covered")

        factor_ids: set[str] = set()
        high_material: set[str] = set()
        hypothesis_routes: dict[str, str] = {}
        allowed_tags = LENSES | extra_tags
        for i, factor in enumerate(records):
            p = f"{path}.records[{i}]"
            if not isinstance(factor, dict):
                self.error(p, "ожидается объект")
                continue
            fid = self.require_text(factor, "id", p)
            if fid in factor_ids:
                self.error(f"{p}.id", "дублирующийся ИД фактора")
            factor_ids.add(fid)
            self.add_id(fid, f"{p}.id")
            for key in ("version", "statement", "observation_period", "relevance_mechanism"):
                self.require_text(factor, key, p)
            tags = self.require_list(factor, "tags", p)
            if not tags:
                self.incomplete(f"{p}.tags", "требуется хотя бы один тег")
            unknown_tags = set(tags) - allowed_tags
            if unknown_tags:
                self.error(f"{p}.tags", f"теги не объявлены в АРТ-124: {sorted(unknown_tags)}")
            if factor.get("primary_tag") not in tags:
                self.error(f"{p}.primary_tag", "primary_tag должен входить в tags")
            temporal = factor.get("temporal_status")
            self.check_enum(temporal, TEMPORAL_STATUSES, f"{p}.temporal_status")

            geos = self.require_list(factor, "geography_refs", p)
            horizons = self.require_list(factor, "horizon_refs", p)
            if not geos or not set(geos).issubset(geo_ids):
                self.error(f"{p}.geography_refs", "нужны существующие ссылки на географии АРТ-124")
            if not horizons or not set(horizons).issubset(horizon_ids):
                self.error(f"{p}.horizon_refs", "нужны существующие ссылки на горизонты АРТ-124")

            evidence = self.require_list(factor, "evidence_refs", p)
            contradictory = self.require_list(factor, "contradicting_evidence_refs", p)
            for ref in evidence + contradictory:
                if ref not in source_ids:
                    self.error(p, f"неразрешённая ссылка на источник {ref!r}")

            for axis in AXES:
                axis_obj = self.require_dict(factor, axis, p)
                self.check_enum(axis_obj.get("level"), AXIS_LEVELS, f"{p}.{axis}.level")
                self.require_text(axis_obj, "rationale", f"{p}.{axis}")
            if isinstance(factor.get("materiality"), dict) and factor["materiality"].get("level") == "high":
                high_material.add(fid)

            self.require_list(factor, "affected_refs", p)
            alternatives = self.require_list(factor, "alternative_interpretations", p)
            if "opportunity" in factor or "threat" in factor:
                self.error(p, "opportunity/threat нельзя хранить как внутреннее свойство фактора")
            if temporal in {"current_condition", "persistent_trend"} and not evidence:
                self.incomplete(f"{p}.evidence_refs", "текущее условие/тенденция требуют доказательства")
            if temporal == "emerging_signal":
                if not evidence:
                    self.incomplete(f"{p}.evidence_refs", "слабый сигнал требует источник сигнала")
                if not alternatives:
                    self.incomplete(f"{p}.alternative_interpretations", "нужна альтернативная трактовка")
                self.require_text(factor, "monitoring_trigger", p)
            if temporal == "potential_disruption" and "probability" in factor and not nonempty(factor.get("probability_model_ref")):
                self.error(f"{p}.probability", "вероятность разрыва требует ссылки на профильную модель")
            if temporal == "context_hypothesis":
                self.require_text(factor, "verification_question", p)
                request_ref = self.require_text(factor, "research_request_ref", p)
                hypothesis_routes[fid] = request_ref
            if self.data.get("mode") == "PERIODIC_DELTA":
                delta = factor.get("delta")
                if not isinstance(delta, dict):
                    self.error(f"{p}.delta", "обязателен в PERIODIC_DELTA")
                else:
                    status = delta.get("status")
                    self.check_enum(status, DELTA_STATUSES, f"{p}.delta.status")
                    self.require_text(delta, "change_basis", f"{p}.delta")
                    if status != "new" and not nonempty(delta.get("previous_factor_ref")):
                        self.error(f"{p}.delta.previous_factor_ref", "обязателен кроме статуса new")
            self.check_approval(
                factor.get("human_review"),
                f"{p}.human_review",
                required_for_complete=fid in high_material,
            )
        if not records:
            self.incomplete(f"{path}.records", "реестр факторов пуст")
        return source_ids, factor_ids, high_material, hypothesis_routes

    def validate_art_126(
        self, art: dict[str, Any], factor_ids: set[str], source_ids: set[str]
    ) -> set[str]:
        path = "$.art_126"
        self.validate_artifact_header(art, "АРТ-126", path)
        self.require_text(art, "art_125_ref", path)
        relationships = self.require_list(art, "relationships", path)
        ids: set[str] = set()
        for i, rel in enumerate(relationships):
            p = f"{path}.relationships[{i}]"
            if not isinstance(rel, dict):
                self.error(p, "ожидается объект")
                continue
            rid = self.require_text(rel, "id", p)
            if rid in ids:
                self.error(f"{p}.id", "дублирующийся ИД связи")
            ids.add(rid)
            self.add_id(rid, f"{p}.id")
            for key in ("from_factor_ref", "to_factor_ref"):
                ref = self.require_text(rel, key, p)
                if ref not in factor_ids:
                    self.error(f"{p}.{key}", "ссылка на неизвестный фактор")
            if rel.get("from_factor_ref") == rel.get("to_factor_ref"):
                self.warn(p, "самосвязь требует явного обоснования")
            self.check_enum(rel.get("relationship_type"), RELATIONSHIP_TYPES, f"{p}.relationship_type")
            self.check_enum(rel.get("direction"), {"directed", "bidirectional", "undirected"}, f"{p}.direction")
            self.check_enum(rel.get("evidence_status"), EVIDENCE_STATUSES, f"{p}.evidence_status")
            for key in ("rationale", "lag_or_horizon", "conditions", "alternative_interpretation"):
                self.require_text(rel, key, p)
            evidence_refs = self.require_list(rel, "evidence_refs", p)
            for ref in evidence_refs:
                if ref not in source_ids:
                    self.error(f"{p}.evidence_refs", f"неизвестный источник {ref!r}")
            self.require_list(rel, "affected_refs", p)
            flags = self.require_list(rel, "route_flags", p)
            if rel.get("relationship_type") == "possible_causal_hypothesis" and "requires_034" not in flags:
                self.warn(f"{p}.route_flags", "кандидатная причинная связь обычно требует передачи в 034")
            self.check_approval(rel.get("human_review"), f"{p}.human_review")
        return ids

    def validate_art_127(
        self,
        art: dict[str, Any],
        factor_ids: set[str],
        relationship_ids: set[str],
    ) -> tuple[set[str], set[str], set[str], set[str]]:
        path = "$.art_127"
        self.validate_artifact_header(art, "АРТ-127", path)
        for key in ("art_125_ref", "art_126_ref"):
            self.require_text(art, key, path)
        implications = self.require_list(art, "implications", path)
        research = self.require_list(art, "research_requests", path)
        reentries = self.require_list(art, "reentry_requests", path)
        monitoring = self.require_list(art, "monitoring_items", path)

        implication_ids: set[str] = set()
        for i, item in enumerate(implications):
            p = f"{path}.implications[{i}]"
            if not isinstance(item, dict):
                self.error(p, "ожидается объект")
                continue
            iid = self.require_text(item, "id", p)
            if iid in implication_ids:
                self.error(f"{p}.id", "дублирующийся ИД последствия")
            implication_ids.add(iid)
            self.add_id(iid, f"{p}.id")
            factor_refs = self.require_list(item, "source_factor_refs", p)
            rel_refs = self.require_list(item, "source_relationship_refs", p)
            if not factor_refs and not rel_refs:
                self.error(p, "последствие требует фактор или связь-основание")
            for ref in factor_refs:
                if ref not in factor_ids:
                    self.error(f"{p}.source_factor_refs", f"неизвестный фактор {ref!r}")
            for ref in rel_refs:
                if ref not in relationship_ids:
                    self.error(f"{p}.source_relationship_refs", f"неизвестная связь {ref!r}")
            affected = self.require_dict(item, "affected_object", p)
            for key in ("type", "ref"):
                self.require_text(affected, key, f"{p}.affected_object")
            self.check_enum(item.get("consequence_type"), CONSEQUENCE_TYPES, f"{p}.consequence_type")
            for key in ("statement", "mechanism", "confidence", "review_trigger", "required_information", "recommended_atom_or_owner"):
                self.require_text(item, key, p)
            self.require_list(item, "unknowns", p)
            if not isinstance(item.get("blocks_progress"), bool):
                self.error(f"{p}.blocks_progress", "ожидается boolean")
            self.check_approval(item.get("human_decision"), f"{p}.human_decision")

        research_ids = self.validate_requests(research, factor_ids, f"{path}.research_requests")
        reentry_ids = self.validate_reentries(reentries, factor_ids, f"{path}.reentry_requests")
        monitoring_ids = self.validate_monitoring(monitoring, factor_ids, f"{path}.monitoring_items")
        return implication_ids, research_ids, reentry_ids, monitoring_ids

    def validate_requests(self, rows: list[Any], factor_ids: set[str], path: str) -> set[str]:
        ids: set[str] = set()
        for i, item in enumerate(rows):
            p = f"{path}[{i}]"
            if not isinstance(item, dict):
                self.error(p, "ожидается объект")
                continue
            rid = self.require_text(item, "id", p)
            if rid in ids:
                self.error(f"{p}.id", "дублирующийся ИД запроса")
            ids.add(rid)
            self.add_id(rid, f"{p}.id")
            for key in ("question", "why_material", "required_evidence", "selection_or_quality_requirements", "route_atom_or_owner", "status"):
                self.require_text(item, key, p)
            refs = self.require_list(item, "source_factor_refs", p)
            for ref in refs:
                if ref not in factor_ids:
                    self.error(f"{p}.source_factor_refs", f"неизвестный фактор {ref!r}")
            if not isinstance(item.get("blocks_progress"), bool):
                self.error(f"{p}.blocks_progress", "ожидается boolean")
        return ids

    def validate_reentries(self, rows: list[Any], factor_ids: set[str], path: str) -> set[str]:
        ids: set[str] = set()
        for i, item in enumerate(rows):
            p = f"{path}[{i}]"
            if not isinstance(item, dict):
                self.error(p, "ожидается объект")
                continue
            rid = self.require_text(item, "id", p)
            if rid in ids:
                self.error(f"{p}.id", "дублирующийся ИД возврата")
            ids.add(rid)
            self.add_id(rid, f"{p}.id")
            self.check_enum(item.get("target_atom"), {f"{n:03d}" for n in range(8, 14)}, f"{p}.target_atom")
            for key in ("reason", "proposed_change", "status"):
                self.require_text(item, key, p)
            refs = self.require_list(item, "source_factor_refs", p)
            for ref in refs:
                if ref not in factor_ids:
                    self.error(f"{p}.source_factor_refs", f"неизвестный фактор {ref!r}")
            self.require_list(item, "affected_artifact_refs", p)
            self.check_approval(item.get("human_decision"), f"{p}.human_decision", required_for_complete=True)
        return ids

    def validate_monitoring(self, rows: list[Any], factor_ids: set[str], path: str) -> set[str]:
        ids: set[str] = set()
        for i, item in enumerate(rows):
            p = f"{path}[{i}]"
            if not isinstance(item, dict):
                self.error(p, "ожидается объект")
                continue
            mid = self.require_text(item, "id", p)
            if mid in ids:
                self.error(f"{p}.id", "дублирующийся ИД наблюдения")
            ids.add(mid)
            self.add_id(mid, f"{p}.id")
            if item.get("factor_ref") not in factor_ids:
                self.error(f"{p}.factor_ref", "неизвестный фактор")
            for key in ("trigger", "owner", "review_date_or_cadence", "action_if_triggered", "status"):
                self.require_text(item, key, p)
        return ids

    def validate_cross_factor_requirements(
        self,
        high_material: set[str],
        hypothesis_routes: dict[str, str],
        art_127: dict[str, Any],
        implication_ids: set[str],
        research_ids: set[str],
    ) -> None:
        del implication_ids
        covered: set[str] = set()
        for item in as_list(art_127.get("implications")):
            if isinstance(item, dict):
                covered.update(ref for ref in as_list(item.get("source_factor_refs")) if isinstance(ref, str))
        missing = high_material - covered
        if missing:
            self.incomplete("$.art_127.implications", f"нет последствий для факторов высокой материальности: {sorted(missing)}")
        for factor_id, request_ref in hypothesis_routes.items():
            if request_ref not in research_ids:
                self.error(
                    "$.art_125.records",
                    f"гипотеза {factor_id} ссылается на отсутствующий исследовательский запрос {request_ref}",
                )

    def validate_art_128(
        self,
        art: dict[str, Any],
        factor_ids: set[str],
        relationship_ids: set[str],
        implication_ids: set[str],
        research_ids: set[str],
        reentry_ids: set[str],
        monitoring_ids: set[str],
    ) -> None:
        path = "$.art_128"
        self.validate_artifact_header(art, "АРТ-128", path)
        for key in ("frame_ref", "art_124_ref", "art_125_ref", "art_126_ref", "art_127_ref", "summary"):
            self.require_text(art, key, path)

        coverage = self.require_list(art, "coverage", path)
        coverage_lenses: list[str] = []
        for i, row in enumerate(coverage):
            p = f"{path}.coverage[{i}]"
            if not isinstance(row, dict):
                self.error(p, "ожидается объект")
                continue
            lens = row.get("lens")
            coverage_lenses.append(lens)
            self.check_enum(lens, LENSES, f"{p}.lens")
            self.check_enum(row.get("status"), COVERAGE_STATUSES, f"{p}.status")
            self.require_list(row, "questions_checked", p)
            self.require_list(row, "source_refs", p)
            refs = self.require_list(row, "factor_refs", p)
            for ref in refs:
                if ref not in factor_ids:
                    self.error(f"{p}.factor_refs", f"неизвестный фактор {ref!r}")
            self.require_text(row, "note", p)
        if set(coverage_lenses) != LENSES or len(coverage_lenses) != len(LENSES):
            self.error(f"{path}.coverage", "нужно ровно по одной строке на каждую из шести линз")

        ref_specs = (
            ("key_factor_refs", factor_ids),
            ("key_relationship_refs", relationship_ids),
            ("key_implication_refs", implication_ids),
            ("research_request_refs", research_ids),
            ("reentry_request_refs", reentry_ids),
            ("monitoring_item_refs", monitoring_ids),
        )
        for key, allowed in ref_specs:
            refs = self.require_list(art, key, path)
            for ref in refs:
                if ref not in allowed:
                    self.error(f"{path}.{key}", f"неразрешённая ссылка {ref!r}")
        for key in ("contradictions", "gaps", "human_decisions", "limitations"):
            self.require_list(art, key, path)

        non_claims = self.require_list(art, "non_claims", path)
        joined = " ".join(str(x).lower() for x in non_claims)
        required_markers = {
            "прогноз/forecast": ("прогноз", "forecast"),
            "сценарий/scenario": ("сценар", "scenario"),
            "причинность/causality": ("причин", "causal"),
            "SWOT": ("swot",),
            "граница исследования": ("017", "исследован"),
        }
        for label, markers in required_markers.items():
            if not any(marker in joined for marker in markers):
                self.incomplete(f"{path}.non_claims", f"нет явной оговорки: {label}")

        self.check_approval(art.get("human_approval"), f"{path}.human_approval", required_for_complete=True)
        handoffs = self.require_list(art, "handoffs", path)
        for i, handoff in enumerate(handoffs):
            p = f"{path}.handoffs[{i}]"
            if not isinstance(handoff, dict):
                self.error(p, "ожидается объект")
                continue
            for key in ("atom_or_owner", "purpose", "required_decision_or_evidence", "status"):
                self.require_text(handoff, key, p)
            self.require_list(handoff, "artifact_refs", p)
            self.check_enum(handoff.get("usage_semantics"), USAGE_SEMANTICS, f"{p}.usage_semantics")

        expected_research = {x for x in research_ids}
        expected_reentries = {x for x in reentry_ids}
        expected_monitoring = {x for x in monitoring_ids}
        if self.complete:
            if set(as_list(art.get("research_request_refs"))) != expected_research:
                self.error(f"{path}.research_request_refs", "АРТ-128 должен передавать все исследовательские запросы")
            if set(as_list(art.get("reentry_request_refs"))) != expected_reentries:
                self.error(f"{path}.reentry_request_refs", "АРТ-128 должен передавать все возвраты")
            if set(as_list(art.get("monitoring_item_refs"))) != expected_monitoring:
                self.error(f"{path}.monitoring_item_refs", "АРТ-128 должен передавать все элементы наблюдения")


def validate(data: Any) -> list[Issue]:
    return Validator(data).validate()


def minimal_valid_fixture() -> dict[str, Any]:
    approval = {
        "status": "approved",
        "approver": "HUMAN-1",
        "role": "Владелец решения",
        "date": "2026-08-26",
        "rationale": "Утверждён контрольный пример",
        "changes": [],
    }
    axes = {
        axis: {"level": "high" if axis == "materiality" else "medium", "rationale": "Основание"}
        for axis in AXES
    }
    coverage = [
        {
            "lens": lens,
            "status": "material_factors_found" if lens in {"technological", "legal"} else "no_material_factors_found",
            "questions_checked": ["Контрольный вопрос"],
            "source_refs": ["SRC-1"],
            "factor_refs": ["F-1"] if lens in {"technological", "legal"} else [],
            "note": "Охват зафиксирован",
        }
        for lens in sorted(LENSES)
    ]
    return {
        "schema_version": "0.4",
        "atom": "014",
        "status": "complete",
        "mode": "BASELINE",
        "execution_profile": "standalone",
        "execution_context": {
            "run_id": "RUN-1",
            "analysis_date": "2026-08-26",
            "purpose": "Проверить внешний контекст",
            "supported_decision": "Определить дальнейший маршрут",
            "owner": "HUMAN-1",
            "frame": {
                "id": "FRAME-1",
                "version": "1.0",
                "approval_status": "approved",
                "approved_by": "HUMAN-1",
                "approval_date": "2026-08-26",
            },
            "input_artifacts": ["АРТ-113@1.0"],
            "current_fact_policy": "Проверять изменчивые факты по актуальным источникам",
            "tool_access": {"web": True},
            "limitations": [],
        },
        "art_124": {
            "artifact_id": "АРТ-124",
            "version": "1.0",
            "frame_ref": "FRAME-1@1.0",
            "purpose": "Контекстный анализ",
            "decision_question": "Что меняет постановку?",
            "focus_system": {
                "id": "SYS-1",
                "name": "Система",
                "included": "Продукт",
                "excluded": "Нерелевантные рынки",
                "rationale": "Решенческая граница",
            },
            "geographies": [{"id": "GEO-1", "level": "national", "name": "Страна", "rationale": "Рынок"}],
            "horizons": [{"id": "H-1", "label": "12 месяцев", "start": "2026-08-26", "end": "2027-08-26", "rationale": "Цикл решения"}],
            "required_lenses": sorted(LENSES),
            "additional_tags": [],
            "relevance_rule": "Есть объяснимый путь влияния",
            "materiality_rule": "Меняет постановку или решение",
            "evidence_policy": {
                "preferred_source_types": ["official_law"],
                "critical_claim_standard": "Первичный источник",
                "required_source_fields": ["period", "geography", "checked_at"],
                "conflict_handling": "Сохранять расхождения",
                "no_model_memory_for_current_facts": True,
                "unverified_status": "requires_verification",
            },
            "contradiction_policy": "Не усреднять несовместимое",
            "research_boundary": {"light_fact_check_allowed": True, "route_atom": "017"},
            "sufficiency_rule": "Новые факторы не меняют последствия",
            "owner": "HUMAN-1",
            "human_gates": ["Критические правовые трактовки"],
            "previous_snapshot": None,
            "comparability": None,
        },
        "art_125": {
            "artifact_id": "АРТ-125",
            "version": "1.0",
            "art_124_ref": "АРТ-124@1.0",
            "sources": [{
                "id": "SRC-1",
                "source_type": "official_law",
                "title": "Первичный источник",
                "publisher_or_owner": "Орган",
                "url_or_locator": "https://example.invalid/source",
                "published_at": "2026-08-01",
                "period_covered": "2026",
                "geography": "GEO-1",
                "checked_at": "2026-08-26",
                "supports_claim": "Наблюдается изменение",
                "method_or_definition": "Официальный текст",
                "quality_note": "Контрольный пример",
                "access_status": "available",
            }],
            "records": [{
                "id": "F-1",
                "version": "1.0",
                "statement": "Изменяется внешний режим",
                "tags": ["technological", "legal"],
                "primary_tag": "legal",
                "temporal_status": "current_condition",
                "geography_refs": ["GEO-1"],
                "observation_period": "2026",
                "horizon_refs": ["H-1"],
                "evidence_refs": ["SRC-1"],
                "contradicting_evidence_refs": [],
                **axes,
                "relevance_mechanism": "Меняет допустимое действие",
                "affected_refs": ["АРТ-119@1.0"],
                "alternative_interpretations": [],
                "monitoring_trigger": "Изменение нормы",
                "verification_question": "",
                "research_request_ref": "",
                "delta": None,
                "human_review": copy.deepcopy(approval),
            }],
        },
        "art_126": {
            "artifact_id": "АРТ-126",
            "version": "1.0",
            "art_125_ref": "АРТ-125@1.0",
            "relationships": [],
        },
        "art_127": {
            "artifact_id": "АРТ-127",
            "version": "1.0",
            "art_125_ref": "АРТ-125@1.0",
            "art_126_ref": "АРТ-126@1.0",
            "implications": [{
                "id": "I-1",
                "source_factor_refs": ["F-1"],
                "source_relationship_refs": [],
                "affected_object": {"type": "condition", "ref": "АРТ-119@1.0"},
                "consequence_type": "creates_constraint_candidate",
                "statement": "Нужно проверить ограничение",
                "mechanism": "Внешняя норма меняет допустимость",
                "confidence": "medium",
                "unknowns": [],
                "review_trigger": "Подтверждение владельцем",
                "required_information": "Статус обязательности",
                "recommended_atom_or_owner": "012",
                "blocks_progress": False,
                "human_decision": copy.deepcopy(approval),
            }],
            "research_requests": [],
            "reentry_requests": [],
            "monitoring_items": [],
        },
        "art_128": {
            "artifact_id": "АРТ-128",
            "version": "1.0",
            "frame_ref": "FRAME-1@1.0",
            "art_124_ref": "АРТ-124@1.0",
            "art_125_ref": "АРТ-125@1.0",
            "art_126_ref": "АРТ-126@1.0",
            "art_127_ref": "АРТ-127@1.0",
            "summary": "Внешний режим требует проверки условия",
            "coverage": coverage,
            "key_factor_refs": ["F-1"],
            "key_relationship_refs": [],
            "key_implication_refs": ["I-1"],
            "contradictions": [],
            "gaps": [],
            "research_request_refs": [],
            "reentry_request_refs": [],
            "monitoring_item_refs": [],
            "human_decisions": [copy.deepcopy(approval)],
            "limitations": [],
            "non_claims": [
                "Не является прогнозом/forecast",
                "Не является сценарием/scenario",
                "Связи не являются доказанной причинностью/causality",
                "Не является SWOT",
                "Не заменяет исследование 017",
            ],
            "human_approval": copy.deepcopy(approval),
            "handoffs": [{
                "atom_or_owner": "012",
                "purpose": "Проверить кандидатное ограничение",
                "artifact_refs": ["АРТ-127@1.0", "АРТ-128@1.0"],
                "required_decision_or_evidence": "Источник полномочия",
                "usage_semantics": "reentry_request",
                "status": "ready",
            }],
        },
    }


def run_self_test() -> int:
    valid = minimal_valid_fixture()
    valid_errors = [issue for issue in validate(valid) if issue.severity == "error"]
    if valid_errors:
        print("SELF-TEST FAIL: valid fixture rejected", file=sys.stderr)
        for issue in valid_errors:
            print(issue.render(), file=sys.stderr)
        return 1

    valid_delta = copy.deepcopy(valid)
    valid_delta["mode"] = "PERIODIC_DELTA"
    valid_delta["execution_profile"] = "pb002_quarterly_trends"
    valid_delta["art_124"]["previous_snapshot"] = {
        "snapshot_date": "2026-05-26",
        "approval_status": "approved",
        "artifact_refs": [f"АРТ-{number}@0.9" for number in range(124, 129)],
    }
    valid_delta["art_124"]["comparability"] = {
        "status": "compatible",
        "dimensions_checked": [
            "focus_system",
            "geographies",
            "horizons",
            "classification_rules",
        ],
        "differences": [],
        "decision": "delta",
    }
    valid_delta["art_125"]["records"][0]["delta"] = {
        "status": "confirmed",
        "previous_factor_ref": "F-1@0.9",
        "change_basis": "Новое свидетельство подтверждает прежний фактор",
        "changed_evidence_refs": ["SRC-1"],
    }
    delta_errors = [issue for issue in validate(valid_delta) if issue.severity == "error"]
    if delta_errors:
        print("SELF-TEST FAIL: valid delta fixture rejected", file=sys.stderr)
        for issue in delta_errors:
            print(issue.render(), file=sys.stderr)
        return 1

    invalid = copy.deepcopy(valid)
    invalid["atom"] = "999"
    invalid["art_125"]["records"][0]["evidence_refs"] = ["MISSING"]
    invalid["art_128"]["coverage"] = invalid["art_128"]["coverage"][:-1]
    invalid_errors = [issue for issue in validate(invalid) if issue.severity == "error"]
    if len(invalid_errors) < 3:
        print("SELF-TEST FAIL: invalid fixture produced too few errors", file=sys.stderr)
        return 1
    print(
        "SELF-TEST PASS: baseline=0 errors, delta=0 errors, "
        f"invalid={len(invalid_errors)} errors"
    )
    return 0


def validate_path(path: Path, strict: bool) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR   {path}: файл не найден")
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR   {path}:{exc.lineno}:{exc.colno}: некорректный JSON: {exc.msg}")
        return 2

    issues = validate(data)
    errors = [issue for issue in issues if issue.severity == "error"]
    warnings = [issue for issue in issues if issue.severity == "warning"]
    for issue in issues:
        print(issue.render())
    print(f"SUMMARY {path}: errors={len(errors)} warnings={len(warnings)}")
    if errors or (strict and warnings):
        return 1
    return 0


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Проверить машинный пакет АТОМА-014")
    parser.add_argument("paths", nargs="*", type=Path, help="JSON-файлы АРТ-124–128")
    parser.add_argument("--strict", action="store_true", help="считать предупреждения ошибками")
    parser.add_argument("--self-test", action="store_true", help="проверить сам валидатор")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.self_test:
        return run_self_test()
    if not args.paths:
        parser.error("укажите JSON-файл или --self-test")
    result = 0
    for path in args.paths:
        result = max(result, validate_path(path, args.strict))
    return result


if __name__ == "__main__":
    raise SystemExit(main())
