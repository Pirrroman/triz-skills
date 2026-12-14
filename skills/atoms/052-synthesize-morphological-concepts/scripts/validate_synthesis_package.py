#!/usr/bin/env python3
"""Validate a machine-readable ATOM-052 morphological synthesis package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from enumerate_solution_space import validate_model


EXECUTION_STATUSES = {
    "qualifying",
    "field_modeling",
    "solving",
    "integrating",
    "draft_pending_human_validation",
    "complete",
    "complete_partial_materialization",
    "blocked",
}
HANDOFF_STATUSES = {"complete", "complete_partial_materialization"}
CONFIGURATION_STATUSES = {"admissible", "conditional", "unassessed", "incompatible"}
INTEGRATION_STATUSES = {
    "raw_tuple",
    "integration_planned",
    "integrated",
    "requires_repair",
    "rejected",
}
BRANCH_STATUSES = {
    "raw_tuple",
    "requires_repair",
    "integrated_concept",
    "needs_validation",
    "rejected",
}
PLACEHOLDER_MARKERS = {
    "placeholder",
    "not provided",
    "not_provided",
    "unknown",
    "tbd",
    "todo",
    "missing",
    "current-request",
    "equivalent",
    "заглуш",
    "не указан",
    "не передан",
    "неизвест",
}
FORBIDDEN_RANKING_KEYS = {"rank", "score", "final_score", "winner", "selected_as_best", "utility"}


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_placeholder_reference(value: str) -> bool:
    normalized = value.casefold().strip()
    return any(marker in normalized for marker in PLACEHOLDER_MARKERS)


def validate_package(package: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if package.get("atom") != "052":
        errors.append("atom must equal '052'")
    if package.get("schema_version") != "0.1":
        errors.append("schema_version must equal '0.1'")
    status = package.get("execution_status")
    if status not in EXECUTION_STATUSES:
        errors.append(f"execution_status must be one of {sorted(EXECUTION_STATUSES)}")

    model = package.get("model")
    if not isinstance(model, dict):
        errors.append("model must be an object")
        return errors, warnings
    errors.extend(validate_model(model, strict_artifact=True))

    dimensions = model.get("dimensions", []) if isinstance(model.get("dimensions"), list) else []
    valid_values: dict[str, set[str]] = {}
    cardinalities: dict[str, dict[str, Any]] = {}
    for dimension in dimensions:
        if not isinstance(dimension, dict) or not nonempty(dimension.get("id")):
            continue
        dimension_id = dimension["id"]
        values = dimension.get("values") if isinstance(dimension.get("values"), list) else []
        valid_values[dimension_id] = {
            value["id"]
            for value in values
            if isinstance(value, dict) and nonempty(value.get("id"))
        }
        cardinalities[dimension_id] = (
            dimension.get("cardinality") if isinstance(dimension.get("cardinality"), dict) else {}
        )

    configurations, configuration_by_id = validate_registry(
        package.get("registry"), model, valid_values, cardinalities, errors
    )
    branches, branch_by_id = validate_synthesis_map(
        package.get("synthesis_map"), configuration_by_id, model, errors
    )
    validate_config_branch_links(configurations, branch_by_id, errors)
    concepts = validate_concepts(
        package.get("concept_registry_updates"), branch_by_id, configuration_by_id, errors
    )
    validate_analysis(
        package.get("analysis"),
        status,
        model,
        package.get("registry"),
        configurations,
        branches,
        concepts,
        errors,
        warnings,
    )

    if status in HANDOFF_STATUSES:
        registry = package.get("registry")
        if isinstance(registry, dict) and registry.get("complete_evaluation") is not True:
            errors.append("handoff status requires registry.complete_evaluation=true")
        if not concepts:
            errors.append("handoff package requires at least one concept_registry_updates entry")
        if not any(branch.get("status") in {"integrated_concept", "needs_validation"} for branch in branches):
            errors.append("handoff package requires at least one integrated concept branch")
    registry = package.get("registry")
    if status == "complete" and isinstance(registry, dict) and registry.get("complete_enumeration") is not True:
        errors.append("execution_status complete requires registry.complete_enumeration=true")
    if (
        status == "complete_partial_materialization"
        and isinstance(registry, dict)
        and registry.get("complete_enumeration") is True
    ):
        warnings.append("registry is fully materialized; consider execution_status complete")
    return errors, warnings


def validate_registry(
    registry: Any,
    model: dict[str, Any],
    valid_values: dict[str, set[str]],
    cardinalities: dict[str, dict[str, Any]],
    errors: list[str],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    if not isinstance(registry, dict):
        errors.append("registry must be an object")
        return [], {}
    for field in ("complete_enumeration", "complete_evaluation"):
        if not isinstance(registry.get(field), bool):
            errors.append(f"registry.{field} must be boolean")
    if registry.get("complete_enumeration") is True and registry.get("complete_evaluation") is not True:
        errors.append("registry.complete_enumeration cannot be true when complete_evaluation is false")
    if not nonempty(registry.get("materialization_rule")):
        errors.append("registry.materialization_rule must be a non-empty string")

    raw = registry.get("configurations")
    if not isinstance(raw, list):
        errors.append("registry.configurations must be a list")
        raw = []
    count = registry.get("materialized_count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        errors.append("registry.materialized_count must be a non-negative integer")
    elif count != len(raw):
        errors.append("registry.materialized_count must equal len(registry.configurations)")

    configurations: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for index, configuration in enumerate(raw):
        prefix = f"registry.configurations[{index}]"
        if not isinstance(configuration, dict):
            errors.append(f"{prefix} must be an object")
            continue
        configurations.append(configuration)
        configuration_id = configuration.get("configuration_id")
        if not nonempty(configuration_id):
            errors.append(f"{prefix}.configuration_id must be a non-empty string")
        elif configuration_id in by_id:
            errors.append(f"duplicate configuration id: {configuration_id}")
        else:
            by_id[configuration_id] = configuration
        if configuration.get("status") not in CONFIGURATION_STATUSES:
            errors.append(f"{prefix}.status must be one of {sorted(CONFIGURATION_STATUSES)}")
        if configuration.get("integration_status") not in INTEGRATION_STATUSES:
            errors.append(f"{prefix}.integration_status must be one of {sorted(INTEGRATION_STATUSES)}")
        if not nonempty(configuration.get("generation_method")):
            errors.append(f"{prefix}.generation_method must be a non-empty string")
        for field in ("conditional_constraint_ids", "unassessed_pairs", "manual_adjustments"):
            if not isinstance(configuration.get(field), list):
                errors.append(f"{prefix}.{field} must be a list")
        if not nonempty(configuration.get("expert_status")):
            errors.append(f"{prefix}.expert_status must be a non-empty string")
        branch_ref = configuration.get("synthesis_branch_ref")
        if configuration.get("integration_status") == "raw_tuple":
            if branch_ref is not None:
                errors.append(f"{prefix}.synthesis_branch_ref must be null for raw_tuple")
        elif not nonempty(branch_ref):
            errors.append(f"{prefix}.synthesis_branch_ref is required after integration starts")
        target = configuration.get("target_next_atom")
        if target is not None and not nonempty(target):
            errors.append(f"{prefix}.target_next_atom must be null or a non-empty string")

        model_ref = configuration.get("model_ref")
        if not isinstance(model_ref, dict):
            errors.append(f"{prefix}.model_ref must be an object")
        else:
            for field in ("model_id", "version", "mode"):
                if model_ref.get(field) != model.get(field):
                    errors.append(f"{prefix}.model_ref.{field} must match model.{field}")

        selections = configuration.get("selections")
        if not isinstance(selections, dict):
            errors.append(f"{prefix}.selections must be an object")
            continue
        missing = set(valid_values) - set(selections)
        extra = set(selections) - set(valid_values)
        if missing:
            errors.append(f"{prefix} misses dimensions: {sorted(missing)}")
        if extra:
            errors.append(f"{prefix} has unknown dimensions: {sorted(extra)}")
        for dimension_id, selected in selections.items():
            if dimension_id not in valid_values:
                continue
            if not isinstance(selected, list):
                errors.append(f"{prefix}.selections.{dimension_id} must be a list")
                continue
            if any(not nonempty(value_id) for value_id in selected):
                errors.append(f"{prefix}.selections.{dimension_id} values must be non-empty strings")
            if len(selected) != len(set(selected)):
                errors.append(f"{prefix}.selections.{dimension_id} contains duplicates")
            card = cardinalities[dimension_id]
            minimum, maximum = card.get("min", 1), card.get("max", 1)
            if isinstance(minimum, int) and isinstance(maximum, int) and not minimum <= len(selected) <= maximum:
                errors.append(f"{prefix}.selections.{dimension_id} violates cardinality {minimum}..{maximum}")
            for value_id in selected:
                if isinstance(value_id, str) and value_id not in valid_values[dimension_id]:
                    errors.append(f"{prefix} references unknown value: {dimension_id}:{value_id}")
    return configurations, by_id


def validate_synthesis_map(
    synthesis_map: Any,
    configuration_by_id: dict[str, dict[str, Any]],
    model: dict[str, Any],
    errors: list[str],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    if not isinstance(synthesis_map, dict):
        errors.append("synthesis_map must be an object")
        return [], {}
    for field in ("map_id", "version"):
        if not nonempty(synthesis_map.get(field)):
            errors.append(f"synthesis_map.{field} must be a non-empty string")
    raw = synthesis_map.get("branches")
    if not isinstance(raw, list):
        errors.append("synthesis_map.branches must be a list")
        raw = []
    branches: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for index, branch in enumerate(raw):
        prefix = f"synthesis_map.branches[{index}]"
        if not isinstance(branch, dict):
            errors.append(f"{prefix} must be an object")
            continue
        branches.append(branch)
        forbidden = FORBIDDEN_RANKING_KEYS & set(branch)
        if forbidden:
            errors.append(f"{prefix} contains ranking fields forbidden in atom 052: {sorted(forbidden)}")
        branch_id = branch.get("branch_id")
        if not nonempty(branch_id):
            errors.append(f"{prefix}.branch_id must be a non-empty string")
        elif branch_id in by_id:
            errors.append(f"duplicate branch id: {branch_id}")
        else:
            by_id[branch_id] = branch
        configuration_ref = branch.get("configuration_ref")
        if configuration_ref not in configuration_by_id:
            errors.append(f"{prefix}.configuration_ref references unknown configuration")
        else:
            expected = configuration_by_id[configuration_ref].get("selections")
            if branch.get("selected_principles") != expected:
                errors.append(f"{prefix}.selected_principles must equal source configuration selections")
        expected_model_ref = f"{model.get('model_id')}@{model.get('version')}"
        if branch.get("model_ref") != expected_model_ref:
            errors.append(f"{prefix}.model_ref must equal {expected_model_ref!r}")
        for field in ("target_result", "architecture"):
            if not nonempty(branch.get(field)):
                errors.append(f"{prefix}.{field} must be a non-empty string")
        for field in (
            "interaction_sequence",
            "missing_interfaces",
            "bridging_functions",
            "added_resources",
            "arising_contradictions",
            "new_assumptions",
            "technical_claims",
            "human_decisions",
            "next_routes",
        ):
            if not isinstance(branch.get(field), list):
                errors.append(f"{prefix}.{field} must be a list")
        branch_status = branch.get("status")
        if branch_status not in BRANCH_STATUSES:
            errors.append(f"{prefix}.status must be one of {sorted(BRANCH_STATUSES)}")
        concept_ref = branch.get("concept_ref")
        if branch_status == "integrated_concept" and not nonempty(concept_ref):
            errors.append(f"{prefix}.concept_ref is required for integrated_concept")
        if branch_status in {"raw_tuple", "requires_repair", "rejected"} and concept_ref is not None:
            errors.append(f"{prefix}.concept_ref must be null before a coherent concept exists")
        if branch_status == "rejected" and not nonempty(branch.get("rejection_reason")):
            errors.append(f"{prefix}.rejection_reason is required for rejected branch")
        if branch_status != "rejected" and branch.get("rejection_reason") is not None:
            errors.append(f"{prefix}.rejection_reason must be null unless rejected")
        claims = branch.get("technical_claims") if isinstance(branch.get("technical_claims"), list) else []
        for claim_index, claim in enumerate(claims):
            claim_prefix = f"{prefix}.technical_claims[{claim_index}]"
            if not isinstance(claim, dict):
                errors.append(f"{claim_prefix} must be an object")
                continue
            if not nonempty(claim.get("claim")) or not nonempty(claim.get("evidence_status")):
                errors.append(f"{claim_prefix}.claim and evidence_status must be non-empty strings")
            if claim.get("evidence_status") not in {"confirmed", "verified"} and not nonempty(claim.get("verification_route")):
                errors.append(f"{claim_prefix}.verification_route is required for unverified claim")
    return branches, by_id


def validate_config_branch_links(
    configurations: list[dict[str, Any]],
    branch_by_id: dict[str, dict[str, Any]],
    errors: list[str],
) -> None:
    for index, configuration in enumerate(configurations):
        branch_ref = configuration.get("synthesis_branch_ref")
        if branch_ref is None:
            continue
        if branch_ref not in branch_by_id:
            errors.append(f"registry.configurations[{index}].synthesis_branch_ref is unknown")
        else:
            branch = branch_by_id[branch_ref]
            if branch.get("configuration_ref") != configuration.get("configuration_id"):
                errors.append(f"registry.configurations[{index}] and synthesis branch reference different configurations")
            expected_branch_statuses = {
                "integration_planned": {"raw_tuple", "requires_repair"},
                "integrated": {"integrated_concept", "needs_validation"},
                "requires_repair": {"requires_repair"},
                "rejected": {"rejected"},
            }
            integration_status = configuration.get("integration_status")
            if (
                integration_status in expected_branch_statuses
                and branch.get("status") not in expected_branch_statuses[integration_status]
            ):
                errors.append(
                    f"registry.configurations[{index}].integration_status is inconsistent "
                    "with synthesis branch status"
                )


def validate_concepts(
    raw: Any,
    branch_by_id: dict[str, dict[str, Any]],
    configuration_by_id: dict[str, dict[str, Any]],
    errors: list[str],
) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        errors.append("concept_registry_updates must be a list")
        return []
    concepts: list[dict[str, Any]] = []
    ids: set[str] = set()
    for index, concept in enumerate(raw):
        prefix = f"concept_registry_updates[{index}]"
        if not isinstance(concept, dict):
            errors.append(f"{prefix} must be an object")
            continue
        concepts.append(concept)
        forbidden = FORBIDDEN_RANKING_KEYS & set(concept)
        if forbidden:
            errors.append(f"{prefix} contains ranking fields forbidden in atom 052: {sorted(forbidden)}")
        for field in (
            "idea_id",
            "branch_ref",
            "configuration_ref",
            "original_statement",
            "normalized_statement",
            "idea_type",
            "mechanism",
            "target_result",
            "evidence_status",
        ):
            if not nonempty(concept.get(field)):
                errors.append(f"{prefix}.{field} must be a non-empty string")
        idea_id = concept.get("idea_id")
        if nonempty(idea_id):
            if idea_id in ids:
                errors.append(f"duplicate idea id: {idea_id}")
            ids.add(idea_id)
        branch_ref = concept.get("branch_ref")
        configuration_ref = concept.get("configuration_ref")
        if branch_ref not in branch_by_id:
            errors.append(f"{prefix}.branch_ref references unknown branch")
        else:
            branch = branch_by_id[branch_ref]
            if branch.get("status") not in {"integrated_concept", "needs_validation"}:
                errors.append(f"{prefix}.branch_ref must point to a coherent concept branch")
            if branch.get("concept_ref") != idea_id:
                errors.append(f"{prefix}.idea_id must match branch.concept_ref")
            if branch.get("configuration_ref") != configuration_ref:
                errors.append(f"{prefix}.configuration_ref must match branch.configuration_ref")
        if configuration_ref not in configuration_by_id:
            errors.append(f"{prefix}.configuration_ref references unknown configuration")
        origin = concept.get("origin")
        if not isinstance(origin, dict) or origin.get("atom") != "052":
            errors.append(f"{prefix}.origin.atom must equal '052'")
        for field in ("conditions", "unknowns", "next_routes"):
            if not isinstance(concept.get(field), list):
                errors.append(f"{prefix}.{field} must be a list")
    return concepts


def validate_analysis(
    analysis: Any,
    status: Any,
    model: dict[str, Any],
    registry: Any,
    configurations: list[dict[str, Any]],
    branches: list[dict[str, Any]],
    concepts: list[dict[str, Any]],
    errors: list[str],
    warnings: list[str],
) -> None:
    if not isinstance(analysis, dict):
        errors.append("analysis must be an object")
        return
    for field in ("limitations", "human_decisions", "next_routes"):
        if not isinstance(analysis.get(field), list):
            errors.append(f"analysis.{field} must be a list")
    next_routes = analysis.get("next_routes") if isinstance(analysis.get("next_routes"), list) else []
    if any(not nonempty(route) for route in next_routes):
        errors.append("analysis.next_routes entries must be non-empty strings")
    if not next_routes:
        warnings.append("no next route recorded")

    summary = analysis.get("space_summary")
    if not isinstance(summary, dict):
        errors.append("analysis.space_summary must be an object")
    else:
        if summary.get("nominal_size") != model.get("nominal_size"):
            errors.append("analysis.space_summary.nominal_size must match model.nominal_size")
        if not isinstance(summary.get("reduced_size_exact"), bool):
            errors.append("analysis.space_summary.reduced_size_exact must be boolean")
        count_fields = (
            "reduced_size",
            "admissible_count",
            "conditional_count",
            "unassessed_count",
            "incompatible_count",
        )
        for field in count_fields:
            value = summary.get(field)
            if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                errors.append(f"analysis.space_summary.{field} must be null or a non-negative integer")
        if status in HANDOFF_STATUSES:
            if summary.get("reduced_size_exact") is not True:
                errors.append("handoff requires analysis.space_summary.reduced_size_exact=true")
            if not all(isinstance(summary.get(field), int) and not isinstance(summary.get(field), bool) for field in count_fields):
                errors.append("handoff requires exact integer space counts")
            else:
                reduced = summary["admissible_count"] + summary["conditional_count"] + summary["unassessed_count"]
                if summary["reduced_size"] != reduced:
                    errors.append("reduced_size must equal admissible+conditional+unassessed")
                if reduced + summary["incompatible_count"] != model.get("nominal_size"):
                    errors.append("space counts must add up to model.nominal_size")
                if isinstance(registry, dict):
                    materialized = registry.get("materialized_count")
                    if isinstance(materialized, int) and materialized > reduced:
                        errors.append("registry.materialized_count cannot exceed reduced_size")
                    if registry.get("complete_enumeration") is True and materialized != reduced:
                        errors.append("complete enumeration requires materialized_count to equal reduced_size")

    quality = analysis.get("quality_checks")
    required_quality = {
        "axis_semantics",
        "origin_traceability",
        "coverage",
        "redundancy",
        "orphan_values",
        "constraint_pressure",
        "higher_order_constraints",
        "integration_traceability",
        "hidden_ranking_absent",
    }
    if not isinstance(quality, dict):
        errors.append("analysis.quality_checks must be an object")
    else:
        missing = required_quality - set(quality)
        if missing:
            errors.append(f"analysis.quality_checks missing fields: {sorted(missing)}")
        if "orphan_values" in quality and not isinstance(quality["orphan_values"], list):
            errors.append("analysis.quality_checks.orphan_values must be a list")
        for field in required_quality - {"orphan_values", "hidden_ranking_absent"}:
            if field in quality and not nonempty(quality[field]):
                errors.append(f"analysis.quality_checks.{field} must be a non-empty string")
        if "hidden_ranking_absent" in quality and not isinstance(quality["hidden_ranking_absent"], bool):
            errors.append("analysis.quality_checks.hidden_ranking_absent must be boolean")
        if status in HANDOFF_STATUSES and quality.get("hidden_ranking_absent") is not True:
            errors.append("handoff requires hidden_ranking_absent=true")

    if status in HANDOFF_STATUSES and not analysis.get("human_decisions"):
        errors.append("handoff package must record at least one human decision")
    for index, configuration in enumerate(configurations):
        target = configuration.get("target_next_atom")
        if target and target not in next_routes:
            errors.append(f"registry.configurations[{index}].target_next_atom must be in analysis.next_routes")
    for index, branch in enumerate(branches):
        for route in branch.get("next_routes", []) if isinstance(branch.get("next_routes"), list) else []:
            if route not in next_routes:
                errors.append(f"synthesis_map.branches[{index}].next_routes entry must be in analysis.next_routes")
    for index, concept in enumerate(concepts):
        for route in concept.get("next_routes", []) if isinstance(concept.get("next_routes"), list) else []:
            if route not in next_routes:
                errors.append(f"concept_registry_updates[{index}].next_routes entry must be in analysis.next_routes")

    playbook = analysis.get("playbook_context")
    if playbook is not None:
        validate_playbook(playbook, status, branches, errors)
    if status in HANDOFF_STATUSES and isinstance(registry, dict):
        for index, configuration in enumerate(configurations):
            if configuration.get("expert_status") in {"pending", "pending_review", "unreviewed"}:
                errors.append(f"registry.configurations[{index}].expert_status is still pending")


def validate_playbook(
    playbook: Any,
    status: Any,
    branches: list[dict[str, Any]],
    errors: list[str],
) -> None:
    if not isinstance(playbook, dict):
        errors.append("analysis.playbook_context must be an object")
        return
    expected = {"playbook_id": "PB-001", "playbook_version": "1.0", "node_id": "PB1-N041"}
    for field, value in expected.items():
        if playbook.get(field) != value:
            errors.append(f"analysis.playbook_context.{field} must equal {value!r}")
    if playbook.get("inclusion_decision") != "included":
        errors.append("analysis.playbook_context.inclusion_decision must equal 'included'")
    if not nonempty(playbook.get("inclusion_basis")):
        errors.append("analysis.playbook_context.inclusion_basis must be a non-empty string")
    ref = playbook.get("input_artifact_ref")
    if status in HANDOFF_STATUSES:
        if not nonempty(ref) or is_placeholder_reference(ref):
            errors.append("handoff playbook package requires an exact non-placeholder input_artifact_ref")
    elif ref is not None and (not nonempty(ref) or is_placeholder_reference(ref)):
        errors.append("draft input_artifact_ref must be null or an exact non-placeholder reference")
    prototypable = playbook.get("prototypable_idea_or_mechanism")
    if not isinstance(prototypable, bool):
        errors.append("analysis.playbook_context.prototypable_idea_or_mechanism must be boolean")
    if prototypable is True:
        if playbook.get("next_node") != "PB1-N042":
            errors.append("prototypable result requires next_node='PB1-N042'")
        if not any(branch.get("status") in {"integrated_concept", "needs_validation"} for branch in branches):
            errors.append("prototypable result requires an integrated concept branch")
    elif prototypable is False and playbook.get("next_node") is not None:
        errors.append("next_node must be null when no prototypable idea/mechanism exists")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        package = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(package, dict):
            raise ValueError("package must be a JSON object")
        errors, warnings = validate_package(package)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    report = {"valid": not errors, "errors": errors, "warnings": warnings}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
