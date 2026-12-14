#!/usr/bin/env python3
"""Validate a machine-readable ATOM-037 morphology package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from solve_morphology import validate_model


EXECUTION_STATUSES = {
    "qualifying",
    "modeling",
    "solving",
    "draft_pending_human_validation",
    "complete",
    "complete_partial_materialization",
    "blocked",
}
CONFIGURATION_STATUSES = {"admissible", "conditional", "unassessed", "incompatible"}
HANDOFF_STATUSES = {"complete", "complete_partial_materialization"}
PLACEHOLDER_MARKERS = {
    "placeholder",
    "not provided",
    "not_provided",
    "not supplied",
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


def is_placeholder_reference(value: str) -> bool:
    normalized = value.casefold().strip()
    return any(marker in normalized for marker in PLACEHOLDER_MARKERS)


def validate_package(package: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if package.get("atom") != "037":
        errors.append("atom must equal '037'")
    if package.get("schema_version") != "1.1":
        errors.append("schema_version must equal '1.1'")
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
        if not isinstance(dimension, dict) or not isinstance(dimension.get("id"), str):
            continue
        dimension_id = dimension["id"]
        values = dimension.get("values") if isinstance(dimension.get("values"), list) else []
        valid_values[dimension_id] = {
            value["id"]
            for value in values
            if isinstance(value, dict) and isinstance(value.get("id"), str)
        }
        cardinality = dimension.get("cardinality")
        cardinalities[dimension_id] = cardinality if isinstance(cardinality, dict) else {}

    registry = package.get("registry")
    if not isinstance(registry, dict):
        errors.append("registry must be an object")
    else:
        if not isinstance(registry.get("complete_enumeration"), bool):
            errors.append("registry.complete_enumeration must be boolean")
        if not isinstance(registry.get("complete_evaluation"), bool):
            errors.append("registry.complete_evaluation must be boolean")
        if registry.get("complete_enumeration") is True and registry.get("complete_evaluation") is not True:
            errors.append("registry.complete_enumeration cannot be true when complete_evaluation is not true")
        if not isinstance(registry.get("materialization_rule"), str) or not registry["materialization_rule"].strip():
            errors.append("registry.materialization_rule must be a non-empty string")
        configurations = registry.get("configurations")
        if not isinstance(configurations, list):
            errors.append("registry.configurations must be a list")
            configurations = []
        materialized_count = registry.get("materialized_count")
        if not isinstance(materialized_count, int) or isinstance(materialized_count, bool) or materialized_count < 0:
            errors.append("registry.materialized_count must be a non-negative integer")
        elif materialized_count != len(configurations):
            errors.append("registry.materialized_count must equal len(registry.configurations)")
        configuration_ids: set[str] = set()
        for index, configuration in enumerate(configurations):
            prefix = f"registry.configurations[{index}]"
            if not isinstance(configuration, dict):
                errors.append(f"{prefix} must be an object")
                continue
            configuration_id = configuration.get("configuration_id")
            if not isinstance(configuration_id, str) or not configuration_id.strip():
                errors.append(f"{prefix}.configuration_id must be a non-empty string")
            elif configuration_id in configuration_ids:
                errors.append(f"duplicate configuration id: {configuration_id}")
            else:
                configuration_ids.add(configuration_id)
            if configuration.get("status") not in CONFIGURATION_STATUSES:
                errors.append(f"{prefix}.status must be one of {sorted(CONFIGURATION_STATUSES)}")
            if not isinstance(configuration.get("generation_method"), str) or not configuration["generation_method"].strip():
                errors.append(f"{prefix}.generation_method must be a non-empty string")
            for field in ("conditional_constraint_ids", "unassessed_pairs", "manual_adjustments"):
                if not isinstance(configuration.get(field), list):
                    errors.append(f"{prefix}.{field} must be a list")
            if not isinstance(configuration.get("expert_status"), str) or not configuration["expert_status"].strip():
                errors.append(f"{prefix}.expert_status must be a non-empty string")
            target_next_atom = configuration.get("target_next_atom")
            if target_next_atom is not None and (
                not isinstance(target_next_atom, str) or not target_next_atom.strip()
            ):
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
            missing_dimensions = set(valid_values) - set(selections)
            extra_dimensions = set(selections) - set(valid_values)
            if missing_dimensions:
                errors.append(f"{prefix} misses dimensions: {sorted(missing_dimensions)}")
            if extra_dimensions:
                errors.append(f"{prefix} has unknown dimensions: {sorted(extra_dimensions)}")
            for dimension_id, selected_values in selections.items():
                if dimension_id not in valid_values:
                    errors.append(f"{prefix} references unknown dimension: {dimension_id}")
                    continue
                if not isinstance(selected_values, list):
                    errors.append(f"{prefix}.selections.{dimension_id} must be a list")
                    continue
                if any(not isinstance(value_id, str) for value_id in selected_values):
                    errors.append(f"{prefix}.selections.{dimension_id} values must be strings")
                elif len(selected_values) != len(set(selected_values)):
                    errors.append(f"{prefix}.selections.{dimension_id} contains duplicates")
                cardinality = cardinalities[dimension_id]
                minimum = cardinality.get("min", 1)
                maximum = cardinality.get("max", 1)
                if (
                    isinstance(minimum, int)
                    and not isinstance(minimum, bool)
                    and isinstance(maximum, int)
                    and not isinstance(maximum, bool)
                    and not minimum <= len(selected_values) <= maximum
                ):
                    errors.append(
                        f"{prefix}.selections.{dimension_id} violates cardinality "
                        f"{minimum}..{maximum}"
                    )
                for value_id in selected_values:
                    if isinstance(value_id, str) and value_id not in valid_values[dimension_id]:
                        errors.append(
                            f"{prefix} references unknown value: {dimension_id}:{value_id}"
                        )

    analysis = package.get("analysis")
    if not isinstance(analysis, dict):
        errors.append("analysis must be an object")
    else:
        for field in ("limitations", "human_decisions", "next_routes"):
            if not isinstance(analysis.get(field), list):
                errors.append(f"analysis.{field} must be a list")
        if isinstance(analysis.get("next_routes"), list) and any(
            not isinstance(route, str) or not route.strip() for route in analysis["next_routes"]
        ):
            errors.append("analysis.next_routes entries must be non-empty strings")
        space_summary = analysis.get("space_summary")
        if not isinstance(space_summary, dict):
            errors.append("analysis.space_summary must be an object")
        else:
            count_fields = (
                "reduced_size",
                "admissible_count",
                "conditional_count",
                "unassessed_count",
                "incompatible_count",
            )
            if space_summary.get("nominal_size") != model.get("nominal_size"):
                errors.append("analysis.space_summary.nominal_size must match model.nominal_size")
            if not isinstance(space_summary.get("reduced_size_exact"), bool):
                errors.append("analysis.space_summary.reduced_size_exact must be boolean")
            for field in count_fields:
                value = space_summary.get(field)
                if value is not None and (
                    not isinstance(value, int) or isinstance(value, bool) or value < 0
                ):
                    errors.append(f"analysis.space_summary.{field} must be null or a non-negative integer")
            if status in HANDOFF_STATUSES:
                for field in count_fields:
                    if not isinstance(space_summary.get(field), int) or isinstance(space_summary.get(field), bool):
                        errors.append(f"analysis.space_summary.{field} must be an integer for handoff")
                if all(
                    isinstance(space_summary.get(field), int)
                    and not isinstance(space_summary.get(field), bool)
                    for field in count_fields
                ):
                    reduced = (
                        space_summary["admissible_count"]
                        + space_summary["conditional_count"]
                        + space_summary["unassessed_count"]
                    )
                    if space_summary["reduced_size"] != reduced:
                        errors.append("analysis.space_summary.reduced_size must equal admissible+conditional+unassessed")
                    if reduced + space_summary["incompatible_count"] != model.get("nominal_size"):
                        errors.append("analysis.space_summary counts must add up to model.nominal_size")
                if space_summary.get("reduced_size_exact") is not True:
                    errors.append("handoff status requires analysis.space_summary.reduced_size_exact=true")
        quality_checks = analysis.get("quality_checks")
        if not isinstance(quality_checks, dict):
            errors.append("analysis.quality_checks must be an object")
        else:
            for field in ("coverage", "redundancy", "orphan_values", "constraint_pressure"):
                if field not in quality_checks:
                    errors.append(f"analysis.quality_checks.{field} is required")
            for field in ("coverage", "redundancy", "constraint_pressure"):
                if field in quality_checks and (
                    not isinstance(quality_checks[field], str) or not quality_checks[field].strip()
                ):
                    errors.append(f"analysis.quality_checks.{field} must be a non-empty string")
            if "orphan_values" in quality_checks and not isinstance(quality_checks["orphan_values"], list):
                errors.append("analysis.quality_checks.orphan_values must be a list")
        playbook_context = analysis.get("playbook_context")
        if playbook_context is not None:
            if not isinstance(playbook_context, dict):
                errors.append("analysis.playbook_context must be an object")
            else:
                expected = {
                    "playbook_id": "PB-001",
                    "playbook_version": "1.0",
                    "node_id": "PB1-N033",
                }
                for field, value in expected.items():
                    if playbook_context.get(field) != value:
                        errors.append(f"analysis.playbook_context.{field} must equal {value!r}")
                if playbook_context.get("inclusion_decision") != "included":
                    errors.append("analysis.playbook_context.inclusion_decision must equal 'included'")
                if not isinstance(playbook_context.get("inclusion_basis"), str) or not playbook_context["inclusion_basis"].strip():
                    errors.append("analysis.playbook_context.inclusion_basis must be a non-empty string")
                input_artifact_ref = playbook_context.get("input_artifact_ref")
                if status in HANDOFF_STATUSES:
                    if not isinstance(input_artifact_ref, str) or not input_artifact_ref.strip():
                        errors.append("handoff playbook package requires analysis.playbook_context.input_artifact_ref")
                    elif is_placeholder_reference(input_artifact_ref):
                        errors.append("analysis.playbook_context.input_artifact_ref must not be a placeholder")
                elif input_artifact_ref is not None and (
                    not isinstance(input_artifact_ref, str)
                    or not input_artifact_ref.strip()
                    or is_placeholder_reference(input_artifact_ref)
                ):
                    errors.append("draft input_artifact_ref must be null or an exact non-placeholder reference")
                if not isinstance(playbook_context.get("future_conditions_semantics"), bool):
                    errors.append("analysis.playbook_context.future_conditions_semantics must be boolean")
                transition_result = playbook_context.get("transition_result")
                if status in HANDOFF_STATUSES and transition_result != "EVIDENCE_STREAM":
                    errors.append("handoff PB1-N033 package requires transition_result='EVIDENCE_STREAM'")
                elif status not in HANDOFF_STATUSES and transition_result not in {None, "EVIDENCE_STREAM"}:
                    errors.append("draft transition_result must be null or 'EVIDENCE_STREAM'")
        if status in HANDOFF_STATUSES and not analysis.get("human_decisions"):
            errors.append("handoff package must record at least one human decision")
        if not analysis.get("next_routes"):
            warnings.append("no next route recorded")
        if status in HANDOFF_STATUSES:
            for index, configuration in enumerate(
                registry.get("configurations", []) if isinstance(registry, dict) else []
            ):
                if isinstance(configuration, dict) and not configuration.get("target_next_atom"):
                    errors.append(
                        f"registry.configurations[{index}].target_next_atom is required for handoff"
                    )
                if isinstance(configuration, dict) and configuration.get("expert_status") in {
                    "pending",
                    "pending_review",
                    "unreviewed",
                }:
                    errors.append(
                        f"registry.configurations[{index}].expert_status is still pending"
                    )
        next_routes = analysis.get("next_routes") if isinstance(analysis.get("next_routes"), list) else []
        if status in HANDOFF_STATUSES:
            for index, configuration in enumerate(
                registry.get("configurations", []) if isinstance(registry, dict) else []
            ):
                if (
                    isinstance(configuration, dict)
                    and configuration.get("target_next_atom")
                    and configuration["target_next_atom"] not in next_routes
                ):
                    errors.append(
                        f"registry.configurations[{index}].target_next_atom must be present in analysis.next_routes"
                    )
        if (
            isinstance(playbook_context, dict)
            and status in HANDOFF_STATUSES
            and "080" not in next_routes
        ):
            errors.append("PB1-N033 package must include '080' in analysis.next_routes")
        if (
            isinstance(playbook_context, dict)
            and playbook_context.get("future_conditions_semantics") is False
            and "036" in next_routes
        ):
            errors.append("route 036 requires future_conditions_semantics=true")

    if status in HANDOFF_STATUSES and isinstance(registry, dict):
        if registry.get("complete_evaluation") is not True:
            errors.append("handoff status requires registry.complete_evaluation=true")
    if status == "complete" and isinstance(registry, dict) and registry.get("complete_enumeration") is not True:
        errors.append("execution_status complete requires registry.complete_enumeration=true")
    if (
        status == "complete_partial_materialization"
        and isinstance(registry, dict)
        and registry.get("complete_enumeration") is True
    ):
        warnings.append("registry is fully materialized; consider execution_status complete")
    return errors, warnings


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
