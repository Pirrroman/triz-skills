#!/usr/bin/env python3
"""Validate the structural contract of an ATOM-025 JSON package."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


ALLOWED_PROFILES = {
    "standalone",
    "pb002_quarterly_trends",
    "pb003_innovation_potential",
}
ALLOWED_STATUSES = {
    "blocked_inputs",
    "blocked_access",
    "scope_change_required",
    "not_applicable",
    "partial",
    "pending_human_approval",
    "complete",
}
ALLOWED_FORMATION_MODES = {"provided", "targeted_addition"}
ALLOWED_ACCESS = {"full_text", "abridged", "summary_only", "inaccessible"}
ALLOWED_INCLUSION = {"included", "limited", "excluded"}
ALLOWED_FITNESS = {"high", "medium", "low", "unknown"}
ALLOWED_ELEMENT_TYPES = {
    "observed_or_cited",
    "author_estimate",
    "forecast_or_scenario",
    "interpretation",
    "recommendation",
}
ALLOWED_CLASSIFICATION = {"clear", "ambiguous"}
ALLOWED_COMPARABILITY = {"high", "partial", "low", "incomparable", "not_assessed"}
ALLOWED_INDEPENDENCE = {"independent", "dependent", "unknown"}
ALLOWED_CONFIDENCE = {"high", "medium", "low", "not_assessable"}
ALLOWED_CONCLUSION_CLASSES = {
    "observed_evidence",
    "author_estimate_based",
    "forecast_based",
    "interpretive_synthesis",
    "researcher_recommendation",
}

QUALITY_FLAGS = (
    "question_scope_fixed",
    "corpus_rule_reproducible",
    "report_editions_registered",
    "access_limits_explicit",
    "methods_notes_appendices_reviewed_or_limit_explicit",
    "element_types_separated",
    "quantitative_context_complete",
    "origin_groups_traced",
    "raw_and_normalized_separated",
    "normalization_reproducible",
    "incomparable_not_averaged",
    "forecasts_not_facts",
    "historical_forecast_check_done_or_not_applicable",
    "conflicts_explained_or_disclosed",
    "claims_traceable",
    "publisher_reputation_not_substitute",
    "missing_method_not_reconstructed",
    "search_stop_rule_met_or_not_applicable",
    "residual_questions_routed",
    "human_gates_passed",
)

HUMAN_GATE_FLAGS = (
    "question_scope_approved",
    "corpus_or_inclusion_rule_approved",
    "disputed_comparability_resolved_or_disclosed",
    "critical_normalization_approved",
    "high_impact_conclusions_approved",
    "final_package_approved",
)


class Validator:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def mapping(self, value: Any, path: str) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            self.error(path, "must be an object")
            return None
        return value

    def array(self, value: Any, path: str) -> list[Any] | None:
        if not isinstance(value, list):
            self.error(path, "must be an array")
            return None
        return value

    def require_keys(self, obj: dict[str, Any], keys: tuple[str, ...], path: str) -> None:
        for key in keys:
            if key not in obj:
                self.error(f"{path}.{key}", "required key is missing")

    def require_nonempty(self, obj: dict[str, Any], key: str, path: str) -> None:
        if key not in obj:
            self.error(f"{path}.{key}", "required key is missing")
        elif obj.get(key) in (None, "", [], {}):
            self.error(f"{path}.{key}", "must not be empty")


def validate_art_001(v: Validator, value: Any, strict: bool) -> None:
    art = v.mapping(value, "$.art_001")
    if art is None:
        return
    required = (
        "artifact_id",
        "version",
        "target_atom",
        "question",
        "dependent_decision",
        "expected_output",
        "sufficiency_criterion",
        "domain_scope",
        "geography",
        "period_or_time_window",
        "as_of_date",
        "allowed_sources",
        "access_constraints",
        "human_decision_owner",
    )
    if strict:
        v.require_keys(art, required, "$.art_001")
        for key in required:
            v.require_nonempty(art, key, "$.art_001")
    if art.get("target_atom") not in {"025", 25}:
        v.error("$.art_001.target_atom", "must equal 025")


def validate_corpus_rule(v: Validator, value: Any, strict: bool) -> dict[str, Any] | None:
    rule = v.mapping(value, "$.corpus_rule")
    if rule is None:
        return None
    required = (
        "corpus_id",
        "formation_mode",
        "report_types",
        "publisher_classes",
        "domain_scope",
        "geography",
        "period_or_time_window",
        "cutoff_date",
        "minimum_access_status",
        "inclusion_criteria",
        "exclusion_criteria",
        "edition_policy",
        "sufficiency_rule",
        "search_stop_rule",
        "approved",
    )
    if strict:
        v.require_keys(rule, required, "$.corpus_rule")
        for key in ("corpus_id", "formation_mode", "domain_scope", "cutoff_date", "edition_policy", "sufficiency_rule", "search_stop_rule"):
            v.require_nonempty(rule, key, "$.corpus_rule")
    if rule.get("formation_mode") not in ALLOWED_FORMATION_MODES:
        v.error("$.corpus_rule.formation_mode", "invalid formation mode")
    if strict and rule.get("approved") is not True:
        v.error("$.corpus_rule.approved", "must be true for status=complete")
    for key in ("report_types", "publisher_classes", "geography", "inclusion_criteria", "exclusion_criteria"):
        if key in rule and not isinstance(rule.get(key), list):
            v.error(f"$.corpus_rule.{key}", "must be an array")
    return rule


def validate_fitness(v: Validator, value: Any, path: str) -> None:
    fitness = v.mapping(value, path)
    if fitness is None:
        return
    dimensions = (
        "authenticity",
        "credibility",
        "representativeness",
        "meaning",
        "method_transparency",
        "currency",
        "fitness_for_question",
    )
    v.require_keys(fitness, dimensions + ("notes",), path)
    for key in dimensions:
        if fitness.get(key) not in ALLOWED_FITNESS:
            v.error(f"{path}.{key}", "invalid fitness value")


def validate_art_015(
    v: Validator, value: Any, strict: bool, corpus_id: str | None
) -> dict[str, dict[str, Any]]:
    art = v.mapping(value, "$.art_015")
    if art is None:
        return {}
    if art.get("schema_version") != "0.1":
        v.error("$.art_015.schema_version", "must equal 0.1")
    if corpus_id and art.get("corpus_id") != corpus_id:
        v.error("$.art_015.corpus_id", "must reference corpus_rule.corpus_id")
    reports = v.array(art.get("reports"), "$.art_015.reports")
    if reports is None:
        return {}
    if strict and not reports:
        v.error("$.art_015.reports", "complete package needs at least one report")

    by_id: dict[str, dict[str, Any]] = {}
    required = (
        "report_id",
        "title",
        "publisher",
        "organization_type",
        "authors",
        "publication_date",
        "edition",
        "locator",
        "access_status",
        "purpose_and_audience",
        "sponsor_or_interest",
        "domain_scope",
        "geography",
        "actual_data_period",
        "forecast_horizon",
        "stated_methodology",
        "primary_data_and_sample",
        "secondary_sources",
        "market_and_segment_definitions",
        "units_currency_base_year",
        "key_assumptions_or_scenarios",
        "origin_group_id",
        "fitness",
        "inclusion_status",
        "decision_reason",
    )
    for index, raw in enumerate(reports):
        path = f"$.art_015.reports[{index}]"
        item = v.mapping(raw, path)
        if item is None:
            continue
        v.require_keys(item, required, path)
        report_id = item.get("report_id")
        if not isinstance(report_id, str) or not report_id:
            v.error(f"{path}.report_id", "must be a non-empty string")
            continue
        if report_id in by_id:
            v.error(f"{path}.report_id", "duplicate report_id")
        by_id[report_id] = item
        if item.get("access_status") not in ALLOWED_ACCESS:
            v.error(f"{path}.access_status", "invalid access status")
        inclusion = item.get("inclusion_status")
        if inclusion not in ALLOWED_INCLUSION:
            v.error(f"{path}.inclusion_status", "invalid inclusion status")
        if inclusion in {"limited", "excluded"} and not item.get("decision_reason"):
            v.error(f"{path}.decision_reason", "limited/excluded report needs a reason")
        for key in ("authors", "geography", "secondary_sources", "key_assumptions_or_scenarios"):
            if not isinstance(item.get(key), list):
                v.error(f"{path}.{key}", "must be an array")
        if not item.get("origin_group_id"):
            v.error(f"{path}.origin_group_id", "use an origin group or 'unknown'")
        validate_fitness(v, item.get("fitness"), f"{path}.fitness")
    return by_id


def validate_art_016(
    v: Validator,
    value: Any,
    strict: bool,
    corpus_id: str | None,
    reports: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], str | None]:
    art = v.mapping(value, "$.art_016")
    if art is None:
        return {}, None
    if art.get("schema_version") != "0.1":
        v.error("$.art_016.schema_version", "must equal 0.1")
    if corpus_id and art.get("corpus_id") != corpus_id:
        v.error("$.art_016.corpus_id", "must reference corpus_rule.corpus_id")
    extraction_id = art.get("extraction_id")
    if strict and not extraction_id:
        v.error("$.art_016.extraction_id", "required for status=complete")
    coding = art.get("coding_scheme")
    if not isinstance(coding, list) or (strict and not coding):
        v.error("$.art_016.coding_scheme", "must be a non-empty array for status=complete")
    elements = v.array(art.get("elements"), "$.art_016.elements")
    if elements is None:
        return {}, extraction_id
    if strict and not elements:
        v.error("$.art_016.elements", "complete package needs extracted elements")

    by_id: dict[str, dict[str, Any]] = {}
    origin_independence: dict[str, set[str]] = defaultdict(set)
    required = (
        "element_id",
        "report_id",
        "analytic_category",
        "statement_or_metric",
        "element_type",
        "classification_status",
        "value_or_claim",
        "raw_value",
        "unit",
        "currency",
        "base_year_or_period",
        "forecast_horizon",
        "geography",
        "segment",
        "exact_definition",
        "locator",
        "stated_primary_source",
        "origin_group_id",
        "key_assumptions",
        "normalized_value",
        "normalization_rule",
        "comparability",
        "independence_status",
        "confidence",
        "contradictions_and_notes",
    )
    for index, raw in enumerate(elements):
        path = f"$.art_016.elements[{index}]"
        item = v.mapping(raw, path)
        if item is None:
            continue
        v.require_keys(item, required, path)
        element_id = item.get("element_id")
        if not isinstance(element_id, str) or not element_id:
            v.error(f"{path}.element_id", "must be a non-empty string")
            continue
        if element_id in by_id:
            v.error(f"{path}.element_id", "duplicate element_id")
        by_id[element_id] = item
        if item.get("report_id") not in reports:
            v.error(f"{path}.report_id", "does not reference art_015.reports")
        element_type = item.get("element_type")
        if element_type not in ALLOWED_ELEMENT_TYPES:
            v.error(f"{path}.element_type", "invalid element type")
        if item.get("classification_status") not in ALLOWED_CLASSIFICATION:
            v.error(f"{path}.classification_status", "invalid classification status")
        if item.get("comparability") not in ALLOWED_COMPARABILITY:
            v.error(f"{path}.comparability", "invalid comparability")
        independence = item.get("independence_status")
        if independence not in ALLOWED_INDEPENDENCE:
            v.error(f"{path}.independence_status", "invalid independence status")
        if item.get("confidence") not in ALLOWED_CONFIDENCE:
            v.error(f"{path}.confidence", "invalid confidence")
        if not item.get("locator"):
            v.error(f"{path}.locator", "exact page/table/section locator is required")
        origin = item.get("origin_group_id")
        if not origin:
            v.error(f"{path}.origin_group_id", "use an origin group or 'unknown'")
        elif isinstance(independence, str):
            origin_independence[str(origin)].add(independence)
        if item.get("normalized_value") is not None and not item.get("normalization_rule"):
            v.error(f"{path}.normalization_rule", "normalized value needs a reproducible rule")
        if element_type == "forecast_or_scenario" and not item.get("forecast_horizon"):
            v.error(f"{path}.forecast_horizon", "forecast/scenario needs a horizon")
        if item.get("raw_value") is not None:
            for key in ("unit", "base_year_or_period", "geography", "segment", "exact_definition"):
                if item.get(key) in (None, ""):
                    v.error(f"{path}.{key}", "quantitative element needs context")
        if item.get("classification_status") == "ambiguous" and item.get("confidence") == "high":
            v.warn(path, "ambiguous classification should not normally have high confidence")

    for origin, statuses in origin_independence.items():
        if origin != "unknown" and "independent" in statuses and len(statuses) > 1:
            v.warn("$.art_016.elements", f"origin group {origin!r} mixes independent and dependent statuses")
    return by_id, extraction_id


def validate_art_017(
    v: Validator,
    value: Any,
    strict: bool,
    corpus_id: str | None,
    extraction_id: str | None,
    elements: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    art = v.mapping(value, "$.art_017")
    if art is None:
        return None
    if art.get("schema_version") != "0.1":
        v.error("$.art_017.schema_version", "must equal 0.1")
    required = (
        "purpose_and_decision",
        "scope",
        "corpus_rule_ref",
        "art_015_ref",
        "extraction_scheme_summary",
        "art_016_ref",
        "answer",
        "agreement_map",
        "comparable_quantitative_ranges",
        "origin_groups_and_primary_sources",
        "conclusions",
        "facts_estimates_forecasts_interpretations_recommendations_separated",
        "corpus_and_access_limitations",
        "verification_questions",
        "sources_and_search_log_refs",
        "handoff",
    )
    if strict:
        v.require_keys(art, required, "$.art_017")
        for key in ("purpose_and_decision", "scope", "corpus_rule_ref", "art_015_ref", "extraction_scheme_summary", "art_016_ref", "answer", "agreement_map", "conclusions"):
            v.require_nonempty(art, key, "$.art_017")
    if corpus_id:
        for key in ("corpus_rule_ref", "art_015_ref"):
            if art.get(key) != corpus_id:
                v.error(f"$.art_017.{key}", "must reference the active corpus")
    if extraction_id and art.get("art_016_ref") != extraction_id:
        v.error("$.art_017.art_016_ref", "must reference art_016.extraction_id")
    for key in (
        "comparable_quantitative_ranges",
        "origin_groups_and_primary_sources",
        "conclusions",
        "corpus_and_access_limitations",
        "verification_questions",
        "sources_and_search_log_refs",
        "handoff",
    ):
        if key in art and not isinstance(art.get(key), list):
            v.error(f"$.art_017.{key}", "must be an array")
    agreement = art.get("agreement_map")
    if isinstance(agreement, dict):
        for key in ("strong_consensus", "partial_consensus", "contradictions", "unique_claims", "blind_spots"):
            if key not in agreement:
                v.error(f"$.art_017.agreement_map.{key}", "required key is missing")
            elif not isinstance(agreement.get(key), list):
                v.error(f"$.art_017.agreement_map.{key}", "must be an array")
    elif agreement is not None:
        v.error("$.art_017.agreement_map", "must be an object")
    separated = art.get("facts_estimates_forecasts_interpretations_recommendations_separated")
    if not isinstance(separated, bool):
        v.error("$.art_017.facts_estimates_forecasts_interpretations_recommendations_separated", "must be boolean")
    elif strict and separated is not True:
        v.error("$.art_017.facts_estimates_forecasts_interpretations_recommendations_separated", "must be true for status=complete")

    conclusions = art.get("conclusions")
    if isinstance(conclusions, list):
        seen: set[str] = set()
        for index, raw in enumerate(conclusions):
            path = f"$.art_017.conclusions[{index}]"
            item = v.mapping(raw, path)
            if item is None:
                continue
            for key in ("conclusion_id", "text", "conclusion_class", "element_refs", "confidence", "decision_relevance"):
                v.require_nonempty(item, key, path)
            conclusion_id = item.get("conclusion_id")
            if isinstance(conclusion_id, str):
                if conclusion_id in seen:
                    v.error(f"{path}.conclusion_id", "duplicate conclusion_id")
                seen.add(conclusion_id)
            if item.get("conclusion_class") not in ALLOWED_CONCLUSION_CLASSES:
                v.error(f"{path}.conclusion_class", "invalid conclusion class")
            if item.get("confidence") not in ALLOWED_CONFIDENCE:
                v.error(f"{path}.confidence", "invalid confidence")
            refs = item.get("element_refs")
            if not isinstance(refs, list) or not refs:
                v.error(f"{path}.element_refs", "must contain at least one element reference")
            else:
                for ref in refs:
                    if ref not in elements:
                        v.error(f"{path}.element_refs", f"unknown element reference {ref!r}")
    return art


def validate_source_artifacts(v: Validator, root: dict[str, Any], strict: bool) -> None:
    performed = root.get("external_search_performed")
    if not isinstance(performed, bool):
        v.error("$.external_search_performed", "must be boolean")
        return
    if not performed:
        if root.get("art_004") not in (None, {}):
            v.warn("$.art_004", "external search is false; do not create a new source register")
        if root.get("art_005") not in (None, {}):
            v.warn("$.art_005", "external search is false; do not create a new search log")
        return
    art_004 = v.mapping(root.get("art_004"), "$.art_004")
    art_005 = v.mapping(root.get("art_005"), "$.art_005")
    if art_004 is not None:
        sources = v.array(art_004.get("sources"), "$.art_004.sources")
        if strict and sources is not None and not sources:
            v.error("$.art_004.sources", "external search needs at least one source")
    if art_005 is not None:
        iterations = v.array(art_005.get("search_iterations"), "$.art_005.search_iterations")
        if strict and iterations is not None and not iterations:
            v.error("$.art_005.search_iterations", "external search needs at least one iteration")


def validate_flags(
    v: Validator,
    value: Any,
    path: str,
    flags: tuple[str, ...],
    strict: bool,
) -> None:
    obj = v.mapping(value, path)
    if obj is None:
        return
    for flag in flags:
        if flag not in obj:
            v.error(f"{path}.{flag}", "required key is missing")
        elif not isinstance(obj.get(flag), bool):
            v.error(f"{path}.{flag}", "must be boolean")
        elif strict and obj.get(flag) is not True:
            v.error(f"{path}.{flag}", "must be true for status=complete")


def validate_package(data: Any, force_strict: bool = False) -> Validator:
    v = Validator()
    root = v.mapping(data, "$")
    if root is None:
        return v
    if root.get("atom_id") not in {"025", 25}:
        v.error("$.atom_id", "must equal 025")
    if root.get("atom_version") != "0.2":
        v.error("$.atom_version", "must equal 0.2")
    if root.get("profile") not in ALLOWED_PROFILES:
        v.error("$.profile", "invalid execution profile")
    status = root.get("status")
    if status not in ALLOWED_STATUSES:
        v.error("$.status", "invalid status")
    strict = force_strict or status == "complete"

    if strict:
        for key in (
            "art_001",
            "corpus_rule",
            "art_015",
            "art_016",
            "art_017",
            "quality_control",
            "human_gates",
            "external_search_performed",
        ):
            if key not in root:
                v.error(f"$.{key}", "required for strict validation")

    validate_art_001(v, root.get("art_001"), strict)
    corpus_rule = validate_corpus_rule(v, root.get("corpus_rule"), strict)
    corpus_id = corpus_rule.get("corpus_id") if isinstance(corpus_rule, dict) else None
    reports = validate_art_015(v, root.get("art_015"), strict, corpus_id)
    elements, extraction_id = validate_art_016(
        v, root.get("art_016"), strict, corpus_id, reports
    )
    validate_art_017(
        v,
        root.get("art_017"),
        strict,
        corpus_id,
        extraction_id,
        elements,
    )
    validate_source_artifacts(v, root, strict)
    validate_flags(v, root.get("quality_control"), "$.quality_control", QUALITY_FLAGS, strict)
    validate_flags(v, root.get("human_gates"), "$.human_gates", HUMAN_GATE_FLAGS, strict)

    gates = root.get("human_gates")
    if isinstance(gates, dict) and not isinstance(gates.get("decisions"), list):
        v.error("$.human_gates.decisions", "must be an array")
    if status == "pending_human_approval" and isinstance(gates, dict):
        if all(gates.get(flag) is True for flag in HUMAN_GATE_FLAGS):
            v.warn("$.status", "all human gates are true; verify whether status can advance")

    if isinstance(corpus_rule, dict):
        targeted = corpus_rule.get("formation_mode") == "targeted_addition"
        performed = root.get("external_search_performed") is True
        if targeted and not performed:
            v.error("$.external_search_performed", "targeted corpus addition requires a search log")
        if performed and corpus_rule.get("formation_mode") == "provided":
            v.warn("$.corpus_rule.formation_mode", "external search was performed; consider targeted_addition")

    if root.get("profile") == "pb002_quarterly_trends" and strict:
        art_017 = root.get("art_017")
        if isinstance(art_017, dict) and not art_017.get("handoff"):
            v.warn("$.art_017.handoff", "PB-002 should return to 016 DEEP_DIVE or its join")
    return v


def build_self_test_package() -> dict[str, Any]:
    quality = {flag: True for flag in QUALITY_FLAGS}
    gates = {flag: True for flag in HUMAN_GATE_FLAGS}
    gates["decisions"] = [
        {"role": "owner", "date": "2026-08-26", "subject": "final", "result": "approved"}
    ]
    return {
        "atom_id": "025",
        "atom_version": "0.2",
        "profile": "standalone",
        "status": "complete",
        "external_search_performed": False,
        "art_001": {
            "artifact_id": "TASK-001",
            "version": "1",
            "target_atom": "025",
            "question": "Почему оценки расходятся?",
            "dependent_decision": "Выбрать диапазон для планирования",
            "expected_output": "АРТ-015/016/017",
            "sufficiency_criterion": "Обработаны три отчёта",
            "domain_scope": "рынок X",
            "geography": ["RU"],
            "period_or_time_window": "2024-2026",
            "as_of_date": "2026-08-26",
            "allowed_sources": ["provided files"],
            "access_constraints": "lawful access only",
            "human_decision_owner": "owner",
        },
        "corpus_rule": {
            "corpus_id": "CORPUS-001",
            "formation_mode": "provided",
            "report_types": ["market"],
            "publisher_classes": ["consultancy"],
            "domain_scope": "рынок X",
            "geography": ["RU"],
            "period_or_time_window": "2024-2026",
            "cutoff_date": "2026-08-26",
            "minimum_access_status": "full_text",
            "inclusion_criteria": ["full report"],
            "exclusion_criteria": [],
            "edition_policy": "separate_record_per_edition",
            "sufficiency_rule": "all provided reports",
            "search_stop_rule": "provided corpus complete",
            "approved": True,
        },
        "art_015": {
            "schema_version": "0.1",
            "corpus_id": "CORPUS-001",
            "reports": [
                {
                    "report_id": "REP-001",
                    "title": "Report",
                    "publisher": "Publisher",
                    "organization_type": "consultancy",
                    "authors": ["Author"],
                    "publication_date": "2026-01-01",
                    "edition": "2026",
                    "locator": "file.pdf",
                    "access_status": "full_text",
                    "purpose_and_audience": "decision makers",
                    "sponsor_or_interest": "not disclosed",
                    "domain_scope": "market X",
                    "geography": ["RU"],
                    "actual_data_period": "2025",
                    "forecast_horizon": "2030",
                    "stated_methodology": "survey and model",
                    "primary_data_and_sample": "n=100",
                    "secondary_sources": [],
                    "market_and_segment_definitions": "defined",
                    "units_currency_base_year": "RUB 2025",
                    "key_assumptions_or_scenarios": ["base"],
                    "origin_group_id": "ORG-001",
                    "fitness": {
                        "authenticity": "high",
                        "credibility": "medium",
                        "representativeness": "medium",
                        "meaning": "high",
                        "method_transparency": "medium",
                        "currency": "high",
                        "fitness_for_question": "medium",
                        "notes": "",
                    },
                    "inclusion_status": "included",
                    "decision_reason": "relevant",
                }
            ],
        },
        "art_016": {
            "schema_version": "0.1",
            "extraction_id": "EXTRACT-001",
            "corpus_id": "CORPUS-001",
            "coding_scheme": ["market_size"],
            "elements": [
                {
                    "element_id": "EL-001",
                    "report_id": "REP-001",
                    "analytic_category": "market_size",
                    "statement_or_metric": "Market size",
                    "element_type": "author_estimate",
                    "classification_status": "clear",
                    "value_or_claim": "100",
                    "raw_value": 100,
                    "unit": "billion RUB",
                    "currency": "RUB",
                    "base_year_or_period": "2025",
                    "forecast_horizon": None,
                    "geography": "RU",
                    "segment": "all",
                    "exact_definition": "defined market X",
                    "locator": "p. 10, table 1",
                    "stated_primary_source": "publisher model",
                    "origin_group_id": "ORG-001",
                    "key_assumptions": ["base"],
                    "normalized_value": 100,
                    "normalization_rule": "identity",
                    "comparability": "high",
                    "independence_status": "dependent",
                    "confidence": "medium",
                    "contradictions_and_notes": "",
                }
            ],
        },
        "art_017": {
            "schema_version": "0.1",
            "purpose_and_decision": "planning",
            "scope": {"domain_scope": "market X", "geography": ["RU"], "period_or_time_window": "2025", "cutoff_date": "2026-08-26"},
            "corpus_rule_ref": "CORPUS-001",
            "art_015_ref": "CORPUS-001",
            "extraction_scheme_summary": "market size",
            "art_016_ref": "EXTRACT-001",
            "answer": "Estimate is method-dependent.",
            "agreement_map": {"strong_consensus": [], "partial_consensus": [], "contradictions": [], "unique_claims": ["EL-001"], "blind_spots": []},
            "comparable_quantitative_ranges": [],
            "origin_groups_and_primary_sources": ["ORG-001"],
            "conclusions": [{"conclusion_id": "CON-001", "text": "One estimate is available.", "conclusion_class": "author_estimate_based", "element_refs": ["EL-001"], "confidence": "medium", "decision_relevance": "Use as a scenario, not fact."}],
            "facts_estimates_forecasts_interpretations_recommendations_separated": True,
            "corpus_and_access_limitations": ["single report"],
            "verification_questions": ["find independent estimate"],
            "sources_and_search_log_refs": [],
            "handoff": [{"atom": "017", "reason": "independent evidence"}],
        },
        "art_004": None,
        "art_005": None,
        "quality_control": quality,
        "human_gates": gates,
    }


def run_self_test() -> int:
    valid = validate_package(build_self_test_package())
    if valid.errors:
        for error in valid.errors:
            print(f"SELFTEST ERROR: {error}")
        return 1
    invalid_package = build_self_test_package()
    invalid_package["art_016"]["elements"][0]["report_id"] = "MISSING"
    invalid = validate_package(invalid_package)
    if not any("does not reference art_015.reports" in item for item in invalid.errors):
        print("SELFTEST ERROR: broken report reference was not detected")
        return 1
    print("SELFTEST PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", type=Path, help="Path to package JSON")
    parser.add_argument("--strict", action="store_true", help="Require a complete package regardless of status")
    parser.add_argument("--self-test", action="store_true", help="Run built-in positive and negative tests")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    if args.package is None:
        parser.error("package is required unless --self-test is used")
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2
    result = validate_package(data, args.strict)
    for warning in result.warnings:
        print(f"WARNING: {warning}")
    for error in result.errors:
        print(f"ERROR: {error}")
    if result.errors:
        print(f"FAIL: {len(result.errors)} error(s), {len(result.warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(result.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
