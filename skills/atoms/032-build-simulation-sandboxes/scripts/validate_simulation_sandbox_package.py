#!/usr/bin/env python3
"""Validate a machine-readable ATOM-032 simulation sandbox package."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_scope_missing",
    "conceptualizing",
    "draft_pending_human_scope_approval",
    "implementing",
    "verifying",
    "calibrating",
    "validating",
    "draft_pending_human_validation",
    "ready_for_experiments",
    "blocked",
}
ALLOWED_PARADIGMS = {
    "discrete_event",
    "agent_based",
    "continuous",
    "system_dynamics",
    "hybrid",
    "other",
}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
ALLOWED_TEST_STATUSES = {
    "passed",
    "failed",
    "blocked",
    "not_applicable",
    "accepted_exception",
}
ALLOWED_WRITE_POLICIES = {
    "no_production_write",
    "read_only_production",
    "controlled_production_write",
    "isolated_test_environment",
}
ALLOWED_TEST_CATEGORIES = {
    "input_data_validity",
    "conceptual_validity",
    "implementation_verification",
    "extreme_and_degenerate",
    "reproducibility",
    "baseline_behavior",
    "operational_validation",
    "isolation_and_failure_handling",
    "calibration_integrity",
    "stochastic_reproducibility",
    "numerical_stability",
}
CORE_READY_TESTS = {
    "input_data_validity",
    "conceptual_validity",
    "implementation_verification",
    "extreme_and_degenerate",
    "reproducibility",
    "baseline_behavior",
    "operational_validation",
    "isolation_and_failure_handling",
}
REQUIRED_CHECKPOINTS = {
    "purpose_scope_paradigm",
    "conceptual_specification",
    "validation_fitness",
    "productive_integration",
}
PROHIBITED_EXPERIMENT_KEYS = {
    "recommendation",
    "best_policy",
    "best_scenario",
    "scenario_results",
    "sensitivity_results",
    "optimization_results",
    "experiment_results",
}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def is_nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def require_mapping(
    parent: dict[str, Any], key: str, path: str, report: Report
) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        report.error(f"{path}.{key} must be an object")
        return {}
    return value


def require_list(
    parent: dict[str, Any], key: str, path: str, report: Report
) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        report.error(f"{path}.{key} must be an array")
        return []
    return value


def require_text(
    parent: dict[str, Any], key: str, path: str, report: Report
) -> str:
    value = parent.get(key)
    if not is_nonempty(value):
        report.error(f"{path}.{key} must be a non-empty string")
        return ""
    return value.strip()


def validate_identified_items(
    items: list[Any],
    path: str,
    text_fields: tuple[str, ...],
    report: Report,
) -> set[str]:
    ids: set[str] = set()
    for index, item in enumerate(items):
        item_path = f"{path}[{index}]"
        if not isinstance(item, dict):
            report.error(f"{item_path} must be an object")
            continue
        item_id = require_text(item, "id", item_path, report)
        for field in text_fields:
            require_text(item, field, item_path, report)
        if item_id in ids:
            report.error(f"duplicate id at {path}: {item_id}")
        ids.add(item_id)
    return ids


def validate_problem(data: dict[str, Any], report: Report) -> dict[str, Any]:
    problem = require_mapping(data, "problem", "$", report)
    for key in (
        "question",
        "supported_decision",
        "user_of_result",
        "owner",
        "system",
        "time_unit",
    ):
        require_text(problem, key, "$.problem", report)
    horizon = problem.get("time_horizon")
    if not is_finite_number(horizon) or horizon <= 0:
        report.error("$.problem.time_horizon must be a positive finite number")
    if not require_list(problem, "required_outputs", "$.problem", report):
        report.error("$.problem.required_outputs must not be empty")
    if not require_list(problem, "fitness_criteria", "$.problem", report):
        report.error("$.problem.fitness_criteria must not be empty")
    return problem


def validate_inputs(data: dict[str, Any], report: Report) -> dict[str, Any]:
    inputs = require_mapping(data, "inputs", "$", report)
    require_text(inputs, "art_001_ref", "$.inputs", report)
    optional_refs = (
        "art_018_ref",
        "art_021_ref",
        "art_022_ref",
        "art_027_ref",
        "art_029_upstream_ref",
        "art_031_upstream_ref",
        "art_033_ref",
    )
    for key in optional_refs:
        if key in inputs and not is_nonempty(inputs.get(key)):
            report.error(f"$.inputs.{key} must be a non-empty reference or not_applicable")
    return inputs


def validate_model_spec(
    data: dict[str, Any], status: str, report: Report
) -> tuple[dict[str, Any], bool, str]:
    spec = require_mapping(data, "model_spec", "$", report)
    if spec.get("artifact_id") != "АРТ-029":
        report.error("$.model_spec.artifact_id must equal АРТ-029")
    for key in (
        "version",
        "paradigm_rationale",
        "abstraction_level",
        "time_mechanism",
    ):
        require_text(spec, key, "$.model_spec", report)
    paradigm = str(spec.get("paradigm", ""))
    if paradigm not in ALLOWED_PARADIGMS:
        report.error(f"$.model_spec.paradigm must be one of {sorted(ALLOWED_PARADIGMS)}")
    if paradigm == "other":
        require_text(spec, "paradigm_name", "$.model_spec", report)

    included = require_list(spec, "included", "$.model_spec", report)
    require_list(spec, "excluded", "$.model_spec", report)
    if not included:
        report.error("$.model_spec.included must contain at least one mechanism")

    states = require_list(spec, "state_variables", "$.model_spec", report)
    mechanisms = require_list(spec, "mechanisms", "$.model_spec", report)
    parameters = require_list(spec, "parameters", "$.model_spec", report)
    stochastic = require_list(spec, "stochastic_components", "$.model_spec", report)
    outputs = require_list(spec, "outputs", "$.model_spec", report)
    require_list(spec, "assumptions", "$.model_spec", report)

    if not states:
        report.error("$.model_spec.state_variables must not be empty")
    if not mechanisms:
        report.error("$.model_spec.mechanisms must not be empty")
    if not outputs:
        report.error("$.model_spec.outputs must not be empty")

    validate_identified_items(
        states, "$.model_spec.state_variables", ("name", "unit", "basis"), report
    )
    validate_identified_items(
        mechanisms, "$.model_spec.mechanisms", ("type", "name", "basis"), report
    )
    validate_identified_items(
        parameters,
        "$.model_spec.parameters",
        ("name", "unit", "status", "basis"),
        report,
    )
    validate_identified_items(
        outputs, "$.model_spec.outputs", ("name", "unit"), report
    )
    validate_identified_items(
        stochastic,
        "$.model_spec.stochastic_components",
        ("name", "distribution_basis"),
        report,
    )
    for index, item in enumerate(stochastic):
        if isinstance(item, dict):
            require_list(
                item,
                "dependency_refs",
                f"$.model_spec.stochastic_components[{index}]",
                report,
            )

    traceability = spec.get("traceability_complete")
    if not isinstance(traceability, bool):
        report.error("$.model_spec.traceability_complete must be boolean")
        traceability = False
    if status == "ready_for_experiments" and not traceability:
        report.error("ready package requires complete model traceability")
    if paradigm == "hybrid":
        if not isinstance(spec.get("submodels"), list) or not spec.get("submodels"):
            report.warn("hybrid model should declare non-empty model_spec.submodels")
        if not isinstance(spec.get("interfaces"), list) or not spec.get("interfaces"):
            report.warn("hybrid model should declare non-empty model_spec.interfaces")
    return spec, bool(stochastic), paradigm


def validate_sandbox(
    data: dict[str, Any], status: str, report: Report
) -> tuple[dict[str, Any], str]:
    sandbox = require_mapping(data, "sandbox", "$", report)
    if sandbox.get("artifact_id") != "АРТ-030":
        report.error("$.sandbox.artifact_id must equal АРТ-030")
    for key in (
        "version",
        "implementation_ref",
        "implementation_version",
        "runtime_environment",
        "launch_command",
        "input_schema_ref",
        "output_schema_ref",
        "baseline_config_ref",
        "randomness_policy",
        "logging_ref",
        "error_handling_ref",
        "baseline_run_ref",
    ):
        require_text(sandbox, key, "$.sandbox", report)
    limits = require_mapping(sandbox, "resource_limits", "$.sandbox", report)
    for key in ("max_runtime_seconds", "max_memory_mb"):
        value = limits.get(key)
        if not is_finite_number(value) or value <= 0:
            report.error(f"$.sandbox.resource_limits.{key} must be positive")
    policy = str(sandbox.get("write_policy", ""))
    if policy not in ALLOWED_WRITE_POLICIES:
        report.error(f"$.sandbox.write_policy must be one of {sorted(ALLOWED_WRITE_POLICIES)}")
    if policy == "controlled_production_write":
        safety_ref = sandbox.get("safety_contract_ref")
        if not is_nonempty(safety_ref) or safety_ref == "not_applicable":
            report.error("controlled production write requires sandbox.safety_contract_ref")
    reproducible = sandbox.get("reproducible")
    if not isinstance(reproducible, bool):
        report.error("$.sandbox.reproducible must be boolean")
    if status == "ready_for_experiments" and reproducible is not True:
        report.error("ready package requires sandbox.reproducible=true")
    return sandbox, policy


def validate_tests(
    report_data: dict[str, Any], status: str, report: Report
) -> dict[str, str]:
    tests = require_list(report_data, "tests", "$.validation_report", report)
    categories: dict[str, str] = {}
    ids: set[str] = set()
    for index, test in enumerate(tests):
        path = f"$.validation_report.tests[{index}]"
        if not isinstance(test, dict):
            report.error(f"{path} must be an object")
            continue
        test_id = require_text(test, "id", path, report)
        category = require_text(test, "category", path, report)
        test_status = str(test.get("status", ""))
        require_text(test, "evidence_ref", path, report)
        if test_id in ids:
            report.error(f"duplicate test id: {test_id}")
        ids.add(test_id)
        if category not in ALLOWED_TEST_CATEGORIES:
            report.error(f"{path}.category must be one of {sorted(ALLOWED_TEST_CATEGORIES)}")
        if test_status not in ALLOWED_TEST_STATUSES:
            report.error(f"{path}.status must be one of {sorted(ALLOWED_TEST_STATUSES)}")
        if category in categories:
            report.warn(f"duplicate test category: {category}")
        categories[category] = test_status
        if test_status == "accepted_exception":
            require_text(test, "exception_rationale", path, report)
            require_text(test, "approved_by", path, report)
    if status == "ready_for_experiments":
        missing = sorted(CORE_READY_TESTS - categories.keys())
        if missing:
            report.error(f"ready package is missing core test categories: {missing}")
        for category in CORE_READY_TESTS:
            if category in categories and categories[category] != "passed":
                report.error(f"ready package requires passed test: {category}")
    return categories


def validate_validation_report(
    data: dict[str, Any], status: str, report: Report
) -> tuple[dict[str, Any], dict[str, str], bool]:
    validation = require_mapping(data, "validation_report", "$", report)
    if validation.get("artifact_id") != "АРТ-031":
        report.error("$.validation_report.artifact_id must equal АРТ-031")
    require_text(validation, "version", "$.validation_report", report)
    categories = validate_tests(validation, status, report)
    calibration = require_mapping(
        validation, "calibration", "$.validation_report", report
    )
    performed = calibration.get("performed")
    if not isinstance(performed, bool):
        report.error("$.validation_report.calibration.performed must be boolean")
        performed = False
    if performed:
        require_text(
            calibration,
            "procedure_ref",
            "$.validation_report.calibration",
            report,
        )
        separate = calibration.get("validation_data_separate")
        if not isinstance(separate, bool):
            report.error(
                "$.validation_report.calibration.validation_data_separate must be boolean"
            )
        elif status == "ready_for_experiments" and separate is not True:
            report.warn("ready calibrated model uses non-independent validation data")
    defects = require_list(
        validation,
        "unresolved_critical_defects",
        "$.validation_report",
        report,
    )
    require_list(
        validation, "accepted_exceptions", "$.validation_report", report
    )
    require_text(validation, "validity_domain", "$.validation_report", report)
    require_text(validation, "invalidity_domain", "$.validation_report", report)
    if status == "ready_for_experiments" and defects:
        report.error("ready package cannot contain unresolved critical defects")
    return validation, categories, bool(performed)


def validate_checkpoints(
    data: dict[str, Any], status: str, write_policy: str, report: Report
) -> dict[str, Any]:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    missing = sorted(REQUIRED_CHECKPOINTS - checkpoints.keys())
    if missing:
        report.error(f"missing human checkpoints: {missing}")
    for key in REQUIRED_CHECKPOINTS:
        if key in checkpoints and checkpoints[key] not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
    if status == "ready_for_experiments":
        for key in (
            "purpose_scope_paradigm",
            "conceptual_specification",
            "validation_fitness",
        ):
            if checkpoints.get(key) != "approved":
                report.error(f"ready package requires approved checkpoint: {key}")
    productive = checkpoints.get("productive_integration")
    if write_policy == "controlled_production_write" and productive != "approved":
        report.error("controlled production write requires productive_integration=approved")
    if write_policy != "controlled_production_write" and productive == "approved":
        report.warn("productive integration is approved although production write is disabled")
    return checkpoints


def validate_artifacts(data: dict[str, Any], report: Report) -> dict[str, Any]:
    artifacts = require_mapping(data, "artifacts", "$", report)
    for key in ("art_029_ref", "art_030_ref", "art_031_ref", "art_032_ref"):
        require_text(artifacts, key, "$.artifacts", report)
    return artifacts


def validate_cross_rules(
    data: dict[str, Any],
    status: str,
    stochastic: bool,
    paradigm: str,
    test_categories: dict[str, str],
    calibration_performed: bool,
    report: Report,
) -> None:
    for key in sorted(PROHIBITED_EXPERIMENT_KEYS):
        if key in data:
            report.error(
                f"$.{key} belongs to a downstream experiment, not the ATOM-032 package"
            )
    if stochastic and test_categories.get("stochastic_reproducibility") != "passed":
        message = "stochastic model requires passed stochastic_reproducibility test"
        if status == "ready_for_experiments":
            report.error(message)
        else:
            report.warn(message)
    if calibration_performed and test_categories.get("calibration_integrity") != "passed":
        message = "performed calibration requires passed calibration_integrity test"
        if status == "ready_for_experiments":
            report.error(message)
        else:
            report.warn(message)
    if paradigm in {"continuous", "system_dynamics", "hybrid"}:
        if test_categories.get("numerical_stability") != "passed":
            message = f"{paradigm} model requires passed numerical_stability test"
            if status == "ready_for_experiments":
                report.error(message)
            else:
                report.warn(message)
    routes = require_list(data, "next_routes", "$", report)
    if status == "ready_for_experiments" and not routes:
        report.warn("ready package has no next_routes")
    require_list(data, "limitations", "$", report)
    require_list(data, "open_questions", "$", report)

    twin = data.get("digital_twin")
    if twin is not None:
        if not isinstance(twin, dict):
            report.error("$.digital_twin must be an object when present")
        elif twin.get("status") == "active":
            for key in ("physical_object_ref", "sync_contract_ref", "lifecycle_owner"):
                require_text(twin, key, "$.digital_twin", report)


def validate(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$ must be a JSON object")
        return report
    if data.get("atom_id") != "032":
        report.error("$.atom_id must equal 032")
    require_text(data, "package_id", "$", report)
    require_text(data, "version", "$", report)
    status = str(data.get("status", ""))
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")

    validate_problem(data, report)
    validate_inputs(data, report)
    _, stochastic, paradigm = validate_model_spec(data, status, report)
    _, write_policy = validate_sandbox(data, status, report)
    _, categories, calibration = validate_validation_report(data, status, report)
    validate_checkpoints(data, status, write_policy, report)
    validate_artifacts(data, report)
    validate_cross_rules(
        data,
        status,
        stochastic,
        paradigm,
        categories,
        calibration,
        report,
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate an ATOM-032 simulation sandbox JSON package."
    )
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2

    report = validate(data)
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    print(
        f"SUMMARY: {len(report.errors)} error(s), {len(report.warnings)} warning(s)"
    )
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
