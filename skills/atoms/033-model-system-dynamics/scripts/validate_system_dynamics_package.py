#!/usr/bin/env python3
"""Validate a machine-readable ATOM-033 system-dynamics package."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_behavior_missing",
    "hypothesizing",
    "formalizing",
    "implementing",
    "testing",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
ALLOWED_BEHAVIOR_STATUSES = {"observed", "reconstructed", "hypothetical"}
ALLOWED_DIRECTIONS = {"inflow", "outflow"}
ALLOWED_LOOP_TYPES = {"reinforcing", "balancing"}
ALLOWED_BASIS_TYPES = {"data", "literature", "expert", "assumption", "mixed"}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
ALLOWED_TEST_STATUSES = {
    "passed",
    "failed",
    "blocked",
    "not_applicable",
    "accepted_exception",
}
REQUIRED_CHECKPOINTS = {
    "scope_and_reference_behavior",
    "causal_commitments_and_boundary",
    "formal_structure",
    "validation_and_fitness",
}
REQUIRED_TEST_CATEGORIES = {
    "model_boundary",
    "structure",
    "dimensional_consistency",
    "parameters",
    "extreme_conditions",
    "numerical_stability",
    "behavior_reproduction",
    "anomaly_explanation",
    "calibration_integrity",
    "fitness_for_purpose",
}
EXPECTED_INTERACTIONS = {
    "АРТ-001": ("КТР-0353", "INPUT", "REQUIRED", "READ"),
    "АРТ-018": ("КТР-0354", "INPUT", "CONDITIONAL", "READ"),
    "АРТ-004": ("КТР-0355", "INPUT", "CONDITIONAL", "READ"),
    "АРТ-027": ("КТР-0356", "INPUT", "CONDITIONAL", "READ"),
    "АРТ-002": ("КТР-0357", "INPUT", "CONDITIONAL", "READ"),
    "АРТ-035": ("КТР-0358", "INPUT", "CONDITIONAL", "READ"),
    "АРТ-029": ("КТР-0359", "OUTPUT", "REQUIRED", "CREATE"),
    "АРТ-031": ("КТР-0360", "OUTPUT", "REQUIRED", "CREATE"),
    "АРТ-033": ("КТР-0361", "OUTPUT", "REQUIRED", "CREATE"),
}
INPUT_INTERACTION_STATUSES = {"available", "not_available"}
OUTPUT_INTERACTION_STATUSES = {"planned", "created"}
PLACEHOLDER_REFS = {"pending", "missing", "not_available", "not_applicable"}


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


def require_mapping(parent: dict[str, Any], key: str, path: str, report: Report) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        report.error(f"{path}.{key} must be an object")
        return {}
    return value


def require_list(parent: dict[str, Any], key: str, path: str, report: Report) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        report.error(f"{path}.{key} must be an array")
        return []
    return value


def require_text(parent: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = parent.get(key)
    if not is_nonempty(value):
        report.error(f"{path}.{key} must be a non-empty string")
        return ""
    return value.strip()


def validate_interactions(
    data: dict[str, Any], status: str, report: Report
) -> dict[str, dict[str, Any]]:
    interactions = require_list(data, "interactions", "$", report)
    by_artifact: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(interactions):
        path = f"$.interactions[{index}]"
        if not isinstance(item, dict):
            report.error(f"{path} must be an object")
            continue
        artifact_id = require_text(item, "artifact_id", path, report)
        expected = EXPECTED_INTERACTIONS.get(artifact_id)
        if expected is None:
            report.error(f"{path}.artifact_id is not an ATOM-033 interaction: {artifact_id}")
            continue
        if artifact_id in by_artifact:
            report.error(f"duplicate interaction artifact_id: {artifact_id}")
            continue
        by_artifact[artifact_id] = item
        contract_id, direction, requiredness, operation = expected
        for key, expected_value in (
            ("contract_id", contract_id),
            ("direction", direction),
            ("requiredness", requiredness),
            ("operation", operation),
        ):
            if item.get(key) != expected_value:
                report.error(f"{path}.{key} must equal '{expected_value}'")
        interaction_status = item.get("status")
        allowed_statuses = (
            INPUT_INTERACTION_STATUSES
            if direction == "INPUT"
            else OUTPUT_INTERACTION_STATUSES
        )
        if interaction_status not in allowed_statuses:
            report.error(f"{path}.status must be one of {sorted(allowed_statuses)}")
        ref = require_text(item, "ref", path, report)
        require_text(item, "version", path, report)
        if interaction_status in {"available", "created"} and ref.lower() in PLACEHOLDER_REFS:
            report.error(f"{path}.ref must be a real reference for status {interaction_status}")
        if requiredness == "REQUIRED" and direction == "INPUT":
            if status not in {"qualifying", "blocked"} and interaction_status != "available":
                report.error(f"{artifact_id} must be available before status {status}")
        if status == "complete" and direction == "OUTPUT" and interaction_status != "created":
            report.error(f"complete package requires created output: {artifact_id}")
    missing = set(EXPECTED_INTERACTIONS) - set(by_artifact)
    if missing:
        report.error(f"$.interactions is missing normalized contracts for: {sorted(missing)}")
    return by_artifact


def validate_problem(data: dict[str, Any], report: Report) -> dict[str, Any]:
    problem = require_mapping(data, "problem", "$", report)
    for key in (
        "question",
        "supported_decision",
        "user_of_result",
        "owner",
        "time_unit",
        "unit_of_analysis",
    ):
        require_text(problem, key, "$.problem", report)
    horizon = problem.get("time_horizon")
    if not is_finite_number(horizon) or horizon <= 0:
        report.error("$.problem.time_horizon must be a positive finite number")
    question = str(problem.get("question", "")).lower()
    if question and not any(
        token in question
        for token in (
            "времен",
            "динами",
            "рост",
            "сниж",
            "спад",
            "колеб",
            "насыщ",
            "поведен",
            "time",
            "dynamic",
            "growth",
            "oscillat",
        )
    ):
        report.warn("problem question may be static; state the behavior to explain over time")
    return problem


def validate_reference_behaviors(data: dict[str, Any], status: str, report: Report) -> set[str]:
    behaviors = require_list(data, "reference_behaviors", "$", report)
    ids: set[str] = set()
    if not behaviors and status not in {"qualifying", "blocked_behavior_missing", "blocked"}:
        report.error("$.reference_behaviors must contain at least one trajectory")
    for index, item in enumerate(behaviors):
        path = f"$.reference_behaviors[{index}]"
        if not isinstance(item, dict):
            report.error(f"{path} must be an object")
            continue
        item_id = require_text(item, "id", path, report)
        for key in ("variable", "unit", "period", "pattern", "source", "confidence"):
            require_text(item, key, path, report)
        item_status = item.get("status")
        if item_status not in ALLOWED_BEHAVIOR_STATUSES:
            report.error(f"{path}.status must be one of {sorted(ALLOWED_BEHAVIOR_STATUSES)}")
        if item_id in ids:
            report.error(f"duplicate reference behavior id: {item_id}")
        ids.add(item_id)
    if status == "complete" and behaviors and all(
        isinstance(item, dict) and item.get("status") == "hypothetical" for item in behaviors
    ):
        report.warn("complete package relies only on hypothetical reference behaviors")
    return ids


def validate_boundary(data: dict[str, Any], report: Report) -> dict[str, Any]:
    boundary = require_mapping(data, "boundary", "$", report)
    endogenous = require_list(boundary, "endogenous", "$.boundary", report)
    exogenous = require_list(boundary, "exogenous", "$.boundary", report)
    require_list(boundary, "excluded", "$.boundary", report)
    require_text(boundary, "aggregation_level", "$.boundary", report)
    if not endogenous:
        report.error("$.boundary.endogenous must contain the mechanisms explained inside the model")
    if exogenous:
        require_text(boundary, "exogenous_rationale", "$.boundary", report)
    return boundary


def validate_hypothesis(data: dict[str, Any], status: str, report: Report) -> dict[str, Any]:
    hypothesis = require_mapping(data, "dynamic_hypothesis", "$", report)
    require_text(hypothesis, "statement", "$.dynamic_hypothesis", report)
    evidence = require_list(hypothesis, "evidence_refs", "$.dynamic_hypothesis", report)
    alternatives = require_list(
        hypothesis, "alternative_structures", "$.dynamic_hypothesis", report
    )
    require_list(hypothesis, "uncertain_assumptions", "$.dynamic_hypothesis", report)
    if status == "complete" and not evidence:
        report.error("complete package requires evidence_refs for the dynamic hypothesis")
    if status == "complete" and not alternatives:
        report.error("complete package requires at least one alternative structure")
    return hypothesis


def validate_stocks(spec: dict[str, Any], report: Report) -> set[str]:
    stocks = require_list(spec, "stocks", "$.model_spec", report)
    ids: set[str] = set()
    if not stocks:
        report.error("$.model_spec.stocks must contain at least one stock")
    for index, stock in enumerate(stocks):
        path = f"$.model_spec.stocks[{index}]"
        if not isinstance(stock, dict):
            report.error(f"{path} must be an object")
            continue
        stock_id = require_text(stock, "id", path, report)
        for key in ("name", "unit", "basis"):
            require_text(stock, key, path, report)
        if not is_finite_number(stock.get("initial_value")):
            report.error(f"{path}.initial_value must be a finite number")
        if stock_id in ids:
            report.error(f"duplicate stock id: {stock_id}")
        ids.add(stock_id)
    return ids


def validate_flows(spec: dict[str, Any], stock_ids: set[str], report: Report) -> set[str]:
    flows = require_list(spec, "flows", "$.model_spec", report)
    ids: set[str] = set()
    flow_counts = {stock_id: 0 for stock_id in stock_ids}
    if not flows:
        report.error("$.model_spec.flows must contain at least one flow")
    for index, flow in enumerate(flows):
        path = f"$.model_spec.flows[{index}]"
        if not isinstance(flow, dict):
            report.error(f"{path} must be an object")
            continue
        flow_id = require_text(flow, "id", path, report)
        for key in ("name", "stock_id", "unit", "equation"):
            require_text(flow, key, path, report)
        stock_id = str(flow.get("stock_id", ""))
        if stock_id and stock_id not in stock_ids:
            report.error(f"{path}.stock_id references unknown stock: {stock_id}")
        elif stock_id:
            flow_counts[stock_id] += 1
        if flow.get("direction") not in ALLOWED_DIRECTIONS:
            report.error(f"{path}.direction must be one of {sorted(ALLOWED_DIRECTIONS)}")
        if flow_id in ids:
            report.error(f"duplicate flow id: {flow_id}")
        ids.add(flow_id)
    for stock_id, count in flow_counts.items():
        if count == 0:
            report.error(f"stock {stock_id} has no inflow or outflow")
    return ids


def validate_parameters(spec: dict[str, Any], report: Report) -> set[str]:
    parameters = require_list(spec, "parameters", "$.model_spec", report)
    ids: set[str] = set()
    for index, parameter in enumerate(parameters):
        path = f"$.model_spec.parameters[{index}]"
        if not isinstance(parameter, dict):
            report.error(f"{path} must be an object")
            continue
        parameter_id = require_text(parameter, "id", path, report)
        for key in ("name", "unit", "basis"):
            require_text(parameter, key, path, report)
        if "value" not in parameter:
            report.error(f"{path}.value is required")
        if parameter.get("basis_type") not in ALLOWED_BASIS_TYPES:
            report.error(f"{path}.basis_type must be one of {sorted(ALLOWED_BASIS_TYPES)}")
        bounds = parameter.get("range")
        if not (
            isinstance(bounds, list)
            and len(bounds) == 2
            and all(is_finite_number(value) for value in bounds)
            and bounds[0] <= bounds[1]
        ):
            report.error(f"{path}.range must be [min, max] with finite ordered numbers")
        if parameter_id in ids:
            report.error(f"duplicate parameter id: {parameter_id}")
        ids.add(parameter_id)
    return ids


def validate_loops(spec: dict[str, Any], status: str, report: Report) -> set[str]:
    loops = require_list(spec, "feedback_loops", "$.model_spec", report)
    ids: set[str] = set()
    if status == "complete" and not loops:
        report.error("complete package requires at least one documented feedback loop")
    for index, loop in enumerate(loops):
        path = f"$.model_spec.feedback_loops[{index}]"
        if not isinstance(loop, dict):
            report.error(f"{path} must be an object")
            continue
        loop_id = require_text(loop, "id", path, report)
        for key in ("statement", "basis"):
            require_text(loop, key, path, report)
        if loop.get("type") not in ALLOWED_LOOP_TYPES:
            report.error(f"{path}.type must be one of {sorted(ALLOWED_LOOP_TYPES)}")
        links = loop.get("links")
        if not isinstance(links, list) or len(links) < 2:
            report.error(f"{path}.links must contain at least two model element ids")
        if loop_id in ids:
            report.error(f"duplicate feedback loop id: {loop_id}")
        ids.add(loop_id)
    return ids


def validate_equations(spec: dict[str, Any], stock_ids: set[str], status: str, report: Report) -> None:
    equations = require_list(spec, "equations", "$.model_spec", report)
    stock_targets: set[str] = set()
    for index, equation in enumerate(equations):
        path = f"$.model_spec.equations[{index}]"
        if not isinstance(equation, dict):
            report.error(f"{path} must be an object")
            continue
        require_text(equation, "id", path, report)
        target = require_text(equation, "target", path, report)
        require_text(equation, "expression", path, report)
        require_text(equation, "unit", path, report)
        dimension_check = equation.get("dimension_check")
        if dimension_check not in {"passed", "failed", "pending"}:
            report.error(f"{path}.dimension_check must be passed, failed, or pending")
        if target in stock_ids:
            stock_targets.add(target)
        if status == "complete" and dimension_check != "passed":
            report.error(f"complete package requires passed dimension check at {path}")
    missing = stock_ids - stock_targets
    if missing:
        report.error(f"stocks missing state equations: {sorted(missing)}")


def validate_model_spec(data: dict[str, Any], status: str, report: Report) -> dict[str, Any]:
    spec = require_mapping(data, "model_spec", "$", report)
    artifact_id = require_text(spec, "artifact_id", "$.model_spec", report)
    if artifact_id and artifact_id != "АРТ-029":
        report.error("$.model_spec.artifact_id must equal 'АРТ-029'")
    require_text(spec, "version", "$.model_spec", report)
    if spec.get("paradigm") != "system_dynamics":
        report.error("$.model_spec.paradigm must equal 'system_dynamics'")
    stock_ids = validate_stocks(spec, report)
    validate_flows(spec, stock_ids, report)
    require_list(spec, "auxiliaries", "$.model_spec", report)
    validate_parameters(spec, report)
    require_list(spec, "delays", "$.model_spec", report)
    require_list(spec, "nonlinearities", "$.model_spec", report)
    validate_loops(spec, status, report)
    validate_equations(spec, stock_ids, status, report)
    return spec


def validate_implementation(data: dict[str, Any], problem: dict[str, Any], status: str, report: Report) -> None:
    implementation = require_mapping(data, "implementation", "$", report)
    for key in (
        "reference",
        "version",
        "environment",
        "integration_method",
        "baseline_run_ref",
    ):
        require_text(implementation, key, "$.implementation", report)
    for key in ("time_step", "time_horizon"):
        value = implementation.get(key)
        if not is_finite_number(value) or value <= 0:
            report.error(f"$.implementation.{key} must be a positive finite number")
    if not isinstance(implementation.get("reproducible"), bool):
        report.error("$.implementation.reproducible must be a boolean")
    if not isinstance(implementation.get("sandbox_contract"), bool):
        report.error("$.implementation.sandbox_contract must be a boolean")
    if status == "complete" and implementation.get("reproducible") is not True:
        report.error("complete package requires a reproducible reference implementation")
    if implementation.get("sandbox_contract") is True:
        report.warn("implementation claims a sandbox contract; verify or route the package through ATOM-032")
    problem_horizon = problem.get("time_horizon")
    impl_horizon = implementation.get("time_horizon")
    if is_finite_number(problem_horizon) and is_finite_number(impl_horizon):
        if not math.isclose(float(problem_horizon), float(impl_horizon), rel_tol=1e-9, abs_tol=1e-12):
            report.warn("implementation time_horizon differs from problem time_horizon")


def validate_tests(report_data: dict[str, Any], status: str, report: Report) -> None:
    tests = require_list(report_data, "tests", "$.validation_report", report)
    categories: set[str] = set()
    ids: set[str] = set()
    for index, test in enumerate(tests):
        path = f"$.validation_report.tests[{index}]"
        if not isinstance(test, dict):
            report.error(f"{path} must be an object")
            continue
        test_id = require_text(test, "id", path, report)
        category = require_text(test, "category", path, report)
        test_status = test.get("status")
        require_text(test, "evidence_ref", path, report)
        if test_status not in ALLOWED_TEST_STATUSES:
            report.error(f"{path}.status must be one of {sorted(ALLOWED_TEST_STATUSES)}")
        if status == "complete" and test_status in {"failed", "blocked"}:
            report.error(f"complete package cannot contain {test_status} test: {test_id}")
        if test_status == "accepted_exception" and not is_nonempty(test.get("human_decision")):
            report.error(f"{path}.human_decision is required for an accepted exception")
        if test_id in ids:
            report.error(f"duplicate test id: {test_id}")
        ids.add(test_id)
        categories.add(category)
    if status == "complete":
        missing = REQUIRED_TEST_CATEGORIES - categories
        if missing:
            report.error(f"complete package is missing test categories: {sorted(missing)}")


def validate_validation_report(data: dict[str, Any], status: str, report: Report) -> None:
    report_data = require_mapping(data, "validation_report", "$", report)
    artifact_id = require_text(report_data, "artifact_id", "$.validation_report", report)
    if artifact_id and artifact_id != "АРТ-031":
        report.error("$.validation_report.artifact_id must equal 'АРТ-031'")
    validate_tests(report_data, status, report)
    calibration = require_mapping(report_data, "calibration", "$.validation_report", report)
    if not isinstance(calibration.get("performed"), bool):
        report.error("$.validation_report.calibration.performed must be a boolean")
    require_text(calibration, "notes", "$.validation_report.calibration", report)
    defects = require_list(
        report_data, "unresolved_critical_defects", "$.validation_report", report
    )
    require_list(report_data, "accepted_exceptions", "$.validation_report", report)
    require_text(report_data, "validity_domain", "$.validation_report", report)
    require_text(report_data, "invalidity_domain", "$.validation_report", report)
    if status == "complete" and defects:
        report.error("complete package cannot contain unresolved critical defects")


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    for key in REQUIRED_CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and value not in {"approved", "not_applicable"}:
            report.error(f"complete package requires approved checkpoint: {key}")


def validate_artifacts(
    data: dict[str, Any],
    status: str,
    interactions: dict[str, dict[str, Any]],
    report: Report,
) -> None:
    artifacts = require_mapping(data, "artifacts", "$", report)
    for key in ("art_029_ref", "art_031_ref", "art_033_ref"):
        require_text(artifacts, key, "$.artifacts", report)
    upstream = artifacts.get("upstream_art_035_ref")
    if upstream is not None and not is_nonempty(upstream):
        report.error("$.artifacts.upstream_art_035_ref must be non-empty or omitted")
    if status == "complete":
        for key in ("art_029_ref", "art_031_ref", "art_033_ref"):
            if str(artifacts.get(key, "")).lower() in {"pending", "missing", "not_applicable"}:
                report.error(f"complete package requires a real artifact reference: {key}")
    key_to_artifact = {
        "art_029_ref": "АРТ-029",
        "art_031_ref": "АРТ-031",
        "art_033_ref": "АРТ-033",
    }
    for key, artifact_id in key_to_artifact.items():
        interaction = interactions.get(artifact_id, {})
        if interaction.get("status") == "created" and artifacts.get(key) != interaction.get("ref"):
            report.error(f"$.artifacts.{key} must match the created interaction reference for {artifact_id}")


def validate_language(data: dict[str, Any], report: Report) -> None:
    rendered = json.dumps(data, ensure_ascii=False).lower()
    prohibited = (
        "доказана причинность",
        "доказывает причинность",
        "калибровка доказывает",
        "совпадение графика доказывает",
        "proves causality",
        "calibration proves validity",
    )
    if any(term in rendered for term in prohibited):
        report.warn("package may overstate trajectory fit or calibration as causal/validity proof")


def validate(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$ must be a JSON object")
        return report

    if data.get("atom_id") != "033":
        report.error("$.atom_id must equal '033'")
    for key in ("package_id", "version", "next_route"):
        require_text(data, key, "$", report)

    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = ""

    interactions = validate_interactions(data, status, report)
    problem = validate_problem(data, report)
    validate_reference_behaviors(data, status, report)
    validate_boundary(data, report)
    validate_hypothesis(data, status, report)
    validate_model_spec(data, status, report)
    validate_implementation(data, problem, status, report)
    validate_validation_report(data, status, report)
    validate_checkpoints(data, status, report)
    validate_artifacts(data, status, interactions, report)
    require_list(data, "limitations", "$", report)
    validate_language(data, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to an ATOM-033 JSON package")
    args = parser.parse_args()

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 2

    report = validate(data)
    for message in report.errors:
        print(f"ERROR: {message}")
    for message in report.warnings:
        print(f"WARNING: {message}")
    print(f"SUMMARY: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
