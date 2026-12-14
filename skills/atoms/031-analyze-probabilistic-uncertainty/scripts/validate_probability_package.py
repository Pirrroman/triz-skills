#!/usr/bin/env python3
"""Validate a machine-readable ATOM-031 probability-analysis package."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_model_missing",
    "drafting_model_spec",
    "draft_pending_human_model_approval",
    "specifying_uncertainty",
    "draft_pending_human_assumptions",
    "piloting",
    "running",
    "analyzing",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
MINIMAL_STATUSES = {"qualifying", "blocked_model_missing", "blocked"}
ALLOWED_MODES = {"uncertainty_propagation", "conditional_inference"}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
CHECKPOINTS = {
    "model_spec",
    "uncertainty_assumptions",
    "numerical_adequacy",
    "interpretation_and_use",
}
UNCERTAINTY_CLASSES = {
    "aleatory",
    "epistemic",
    "mixed_or_unseparated",
    "model_form",
}
BASIS_TYPES = {"data", "literature", "expert_elicitation", "assumption"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_finite(value: Any) -> bool:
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


def require_list(parent: dict[str, Any], key: str, path: str, report: Report) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        report.error(f"{path}.{key} must be an array")
        return []
    return value


def require_text(parent: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = parent.get(key)
    if not is_text(value):
        report.error(f"{path}.{key} must be a non-empty string")
        return ""
    return value.strip()


def require_common_lists(data: dict[str, Any], report: Report) -> None:
    for key in ("limitations", "routing", "sources"):
        if not isinstance(data.get(key), list):
            report.error(f"$.{key} must be an array")


def validate_minimal(data: dict[str, Any], status: str, report: Report) -> None:
    blockers = data.get("blockers")
    if not isinstance(blockers, list):
        report.error("$.blockers must be an array for a minimal state package")
    elif status in {"blocked_model_missing", "blocked"} and not any(is_text(item) for item in blockers):
        report.error(f"{status} requires at least one non-empty blocker")
    elif any(not is_text(item) for item in blockers):
        report.error("$.blockers items must be non-empty strings")
    require_common_lists(data, report)
    if status in {"blocked_model_missing", "blocked"} and not data.get("routing"):
        report.error(f"{status} requires an explicit routing decision")


def validate_research_task(data: dict[str, Any], report: Report) -> None:
    task = require_mapping(data, "research_task", "$", report)
    if task.get("artifact_id") != "АРТ-001":
        report.error("$.research_task.artifact_id must be АРТ-001")
    require_text(task, "version", "$.research_task", report)


def validate_model(data: dict[str, Any], status: str, report: Report) -> tuple[set[str], set[str]]:
    model = require_mapping(data, "model_spec", "$", report)
    if model.get("artifact_id") != "АРТ-021":
        report.error("$.model_spec.artifact_id must be АРТ-021")
    for key in ("id", "version", "owner", "logic_ref", "validity_domain"):
        require_text(model, key, "$.model_spec", report)
    approval = model.get("approval_status")
    if approval not in ALLOWED_APPROVALS:
        report.error(f"$.model_spec.approval_status must be one of {sorted(ALLOWED_APPROVALS)}")
    if status not in {
        "drafting_model_spec",
        "draft_pending_human_model_approval",
    } and approval != "approved":
        report.error("probabilistic assumptions and computation require approved АРТ-021")
    if model.get("logic_was_normalized_not_invented") is not True:
        report.error("$.model_spec.logic_was_normalized_not_invented must be true")
    if not isinstance(model.get("constraints"), list):
        report.error("$.model_spec.constraints must be an array")

    input_ids: set[str] = set()
    for index, item in enumerate(require_list(model, "inputs", "$.model_spec", report)):
        path = f"$.model_spec.inputs[{index}]"
        if not isinstance(item, dict):
            report.error(f"{path} must be an object")
            continue
        identifier = require_text(item, "id", path, report)
        require_text(item, "unit", path, report)
        if identifier in input_ids:
            report.error(f"duplicate model input id: {identifier}")
        input_ids.add(identifier)

    output_ids: set[str] = set()
    for index, item in enumerate(require_list(model, "outputs", "$.model_spec", report)):
        path = f"$.model_spec.outputs[{index}]"
        if not isinstance(item, dict):
            report.error(f"{path} must be an object")
            continue
        identifier = require_text(item, "id", path, report)
        require_text(item, "unit", path, report)
        if identifier in output_ids:
            report.error(f"duplicate model output id: {identifier}")
        output_ids.add(identifier)
    if not input_ids:
        report.error("$.model_spec.inputs must contain at least one input")
    if not output_ids:
        report.error("$.model_spec.outputs must contain at least one output")
    return input_ids, output_ids


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    for key in CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and value not in {"approved", "not_applicable"}:
            report.error(f"complete requires approved/not_applicable checkpoint: {key}")


def validate_distribution(value: Any, path: str, report: Report) -> None:
    if not isinstance(value, dict):
        report.error(f"{path} must be an object")
        return
    require_text(value, "family", path, report)
    parameters = value.get("parameters")
    if parameters is not None and not isinstance(parameters, dict):
        report.error(f"{path}.parameters must be an object when present")


def validate_uncertainties(
    data: dict[str, Any], input_ids: set[str], report: Report
) -> list[dict[str, Any]]:
    raw = require_list(data, "uncertainties", "$", report)
    if not raw:
        report.error("$.uncertainties must contain at least one АРТ-022 row")
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    mapped_inputs: set[str] = set()
    for index, item in enumerate(raw):
        path = f"$.uncertainties[{index}]"
        if not isinstance(item, dict):
            report.error(f"{path} must be an object")
            continue
        identifier = require_text(item, "id", path, report)
        variable = require_text(item, "variable_id", path, report)
        for key in ("meaning", "unit", "probability_interpretation", "dependency_group"):
            require_text(item, key, path, report)
        category = item.get("class")
        if category not in UNCERTAINTY_CLASSES:
            report.error(f"{path}.class must be one of {sorted(UNCERTAINTY_CLASSES)}")
        if category != "model_form" and variable not in input_ids:
            report.error(f"{path}.variable_id references unknown model input: {variable}")
        if category != "model_form":
            mapped_inputs.add(variable)
        basis = require_mapping(item, "basis", path, report)
        basis_type = basis.get("type")
        if basis_type not in BASIS_TYPES:
            report.error(f"{path}.basis.type must be one of {sorted(BASIS_TYPES)}")
        require_text(basis, "ref", f"{path}.basis", report)
        validate_distribution(item.get("distribution"), f"{path}.distribution", report)
        bounds = require_mapping(item, "bounds", path, report)
        if not any(key in bounds for key in ("min", "max", "description")):
            report.error(f"{path}.bounds must specify min, max, or description")
        dependency = require_mapping(item, "dependency", path, report)
        dependency_type = require_text(dependency, "type", f"{path}.dependency", report)
        if dependency_type == "independent" and not is_text(dependency.get("rationale")):
            report.error(f"{path}.dependency.rationale is required for independence")
        if not isinstance(item.get("alternatives"), list):
            report.error(f"{path}.alternatives must be an array")
        if not isinstance(item.get("limitations"), list):
            report.error(f"{path}.limitations must be an array")
        if identifier in seen:
            report.error(f"duplicate uncertainty id: {identifier}")
        seen.add(identifier)
        if basis_type == "expert_elicitation":
            interpretation = str(item.get("probability_interpretation", "")).lower()
            if not any(token in interpretation for token in ("субъект", "expert", "judg")):
                report.warn(f"{path} expert probability is not clearly marked as subjective judgement")
        result.append(item)

    missing = sorted(input_ids - mapped_inputs)
    if missing:
        report.warn(f"model inputs without explicit uncertainty rows (may be constants): {missing}")
    if not any(item.get("class") == "model_form" for item in result):
        report.warn("no model_form uncertainty row; confirm that model-form uncertainty was considered")
    return result


def validate_computation(data: dict[str, Any], mode: str, status: str, report: Report) -> None:
    computation = require_mapping(data, "computation", "$", report)
    for key in ("method", "engine", "environment", "run_id", "target_accuracy"):
        require_text(computation, key, "$.computation", report)
    diagnostics = require_mapping(computation, "diagnostics", "$.computation", report)
    require_text(diagnostics, "status", "$.computation.diagnostics", report)
    if status == "complete" and str(diagnostics.get("status", "")).lower() not in {
        "adequate",
        "passed",
        "stable",
    }:
        report.error("complete requires adequate/passed/stable numerical diagnostics")
    if mode == "uncertainty_propagation":
        sample_size = computation.get("sample_size")
        if not isinstance(sample_size, int) or isinstance(sample_size, bool) or sample_size <= 0:
            report.error("$.computation.sample_size must be a positive integer")
        seed = computation.get("seed")
        if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
            report.error("$.computation.seed must be a non-negative integer")
        require_text(diagnostics, "mc_error", "$.computation.diagnostics", report)
    else:
        require_text(computation, "prior_model_ref", "$.computation", report)
        evidence = computation.get("evidence")
        if not isinstance(evidence, dict) or not evidence:
            report.error("$.computation.evidence must be a non-empty object")


def validate_probability(value: Any, path: str, report: Report) -> None:
    if not is_finite(value) or not 0 <= float(value) <= 1:
        report.error(f"{path} must be a probability from 0 to 1")


def validate_estimates(
    data: dict[str, Any], mode: str, output_ids: set[str], report: Report
) -> None:
    estimates = require_list(data, "estimates", "$", report)
    if not estimates:
        report.error("$.estimates must contain at least one АРТ-023 row")
    for index, item in enumerate(estimates):
        path = f"$.estimates[{index}]"
        if not isinstance(item, dict):
            report.error(f"{path} must be an object")
            continue
        identifier = item.get("output_id") or item.get("query")
        if not is_text(identifier):
            report.error(f"{path} requires output_id or query")
            identifier = ""
        if mode == "uncertainty_propagation":
            if identifier not in output_ids:
                report.error(f"{path}.output_id references unknown output: {identifier}")
            require_text(item, "horizon", path, report)
            for key in ("mean", "median", "std"):
                if not is_finite(item.get(key)):
                    report.error(f"{path}.{key} must be a finite number")
            quantiles = item.get("quantiles")
            if not isinstance(quantiles, dict) or not quantiles:
                report.error(f"{path}.quantiles must be a non-empty object")
            elif not any(math.isclose(float(key), 0.5) for key in quantiles if _floatable(key)):
                report.warn(f"{path}.quantiles does not contain the median quantile 0.5")
            thresholds = item.get("threshold_probabilities")
            if not isinstance(thresholds, list):
                report.error(f"{path}.threshold_probabilities must be an array")
            else:
                for threshold_index, threshold in enumerate(thresholds):
                    threshold_path = f"{path}.threshold_probabilities[{threshold_index}]"
                    if not isinstance(threshold, dict):
                        report.error(f"{threshold_path} must be an object")
                        continue
                    require_text(threshold, "operator", threshold_path, report)
                    if not is_finite(threshold.get("threshold")):
                        report.error(f"{threshold_path}.threshold must be finite")
                    validate_probability(threshold.get("probability"), f"{threshold_path}.probability", report)
                    if not is_finite(threshold.get("mcse")) or threshold.get("mcse") < 0:
                        report.error(f"{threshold_path}.mcse must be a non-negative finite number")
        else:
            prior = item.get("prior")
            posterior = item.get("posterior")
            for key, values in (("prior", prior), ("posterior", posterior)):
                if not isinstance(values, dict) or not values:
                    report.error(f"{path}.{key} must be a non-empty state-probability object")
                    continue
                for state, value in values.items():
                    if not is_text(state):
                        report.error(f"{path}.{key} contains an empty state")
                    validate_probability(value, f"{path}.{key}.{state}", report)
                numeric = [float(value) for value in values.values() if is_finite(value)]
                if numeric and not math.isclose(sum(numeric), 1.0, rel_tol=1e-8, abs_tol=1e-8):
                    report.error(f"{path}.{key} probabilities must sum to 1")
            evidence_ids = item.get("evidence_ids")
            if not isinstance(evidence_ids, list) or not evidence_ids:
                report.error(f"{path}.evidence_ids must be a non-empty array")
        require_text(item, "diagnostic_status", path, report)
        if not isinstance(item.get("limitations"), list):
            report.error(f"{path}.limitations must be an array")


def _floatable(value: Any) -> bool:
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def validate(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$ must be a JSON object")
        return report
    if data.get("atom_id") != "031":
        report.error("$.atom_id must be 031")
    require_text(data, "analysis_id", "$", report)
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = "blocked"
    mode = data.get("mode")
    if mode not in ALLOWED_MODES:
        report.error(f"$.mode must be one of {sorted(ALLOWED_MODES)}")
        mode = "uncertainty_propagation"
    require_text(data, "decision", "$", report)
    require_text(data, "user_of_result", "$", report)

    if status in MINIMAL_STATUSES:
        validate_minimal(data, status, report)
        return report

    validate_research_task(data, report)
    input_ids, output_ids = validate_model(data, status, report)
    validate_checkpoints(data, status, report)
    validate_uncertainties(data, input_ids, report)
    validate_computation(data, mode, status, report)
    validate_estimates(data, mode, output_ids, report)
    for key in ("robustness_checks", "findings", "limitations", "routing", "sources"):
        if not isinstance(data.get(key), list):
            report.error(f"$.{key} must be an array")
    if not is_text(data.get("raw_results_ref")):
        report.error("$.raw_results_ref must be a non-empty string")
    if status == "complete" and not data.get("robustness_checks"):
        report.warn("complete package has no recorded robustness checks")

    rendered = json.dumps(
        {"findings": data.get("findings"), "routing": data.get("routing")},
        ensure_ascii=False,
    ).lower()
    if any(token in rendered for token in ("гарантирован", "доказана причин", "является причиной")):
        report.warn("findings may overstate a conditional model result")
    if "поэтому нужно" in rendered or "therefore launch" in rendered:
        report.warn("package may convert probability into an autonomous decision")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON package: {exc}", file=sys.stderr)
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
