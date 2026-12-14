#!/usr/bin/env python3
"""Validate a machine-readable ATOM-035 sensitivity-analysis package."""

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
    "designing",
    "piloting",
    "running",
    "analyzing",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
ALLOWED_OBJECTIVES = {
    "local_diagnostic",
    "screening",
    "global_prioritization",
    "factor_fixing",
    "interaction_analysis",
    "mapping",
}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
REQUIRED_CHECKPOINTS = {
    "scope_and_metrics",
    "factor_space",
    "design",
    "interpretation",
}
MINIMAL_STATUSES = {"qualifying", "blocked_model_missing", "blocked"}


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


def validate_model(data: dict[str, Any], status: str, report: Report) -> dict[str, Any]:
    model = require_mapping(data, "model", "$", report)
    for key in ("id", "version", "executable_ref", "verification_status", "validity_domain"):
        require_text(model, key, "$.model", report)
    if "stochastic" not in model or not isinstance(model.get("stochastic"), bool):
        report.error("$.model.stochastic must be a boolean")
    verification = str(model.get("verification_status", "")).strip().lower()
    if status == "complete" and verification in {"", "unknown", "unvalidated", "pending", "rejected"}:
        report.error("complete package requires a verified model status for the analyzed domain")
    return model


def validate_outputs(spec: dict[str, Any], report: Report) -> set[str]:
    outputs = require_list(spec, "outputs", "$.experiment_spec", report)
    output_ids: set[str] = set()
    if not outputs:
        report.error("$.experiment_spec.outputs must contain at least one predefined output")
    for index, output in enumerate(outputs):
        path = f"$.experiment_spec.outputs[{index}]"
        if not isinstance(output, dict):
            report.error(f"{path} must be an object")
            continue
        output_id = require_text(output, "id", path, report)
        require_text(output, "name", path, report)
        require_text(output, "aggregation", path, report)
        if output.get("predefined") is not True:
            report.error(f"{path}.predefined must be true; define outputs before inspecting sensitivity")
        if output_id in output_ids:
            report.error(f"duplicate output id: {output_id}")
        output_ids.add(output_id)
    return output_ids


def validate_factors(spec: dict[str, Any], report: Report) -> set[str]:
    factors = require_list(spec, "factors", "$.experiment_spec", report)
    factor_ids: set[str] = set()
    if not factors:
        report.error("$.experiment_spec.factors must contain at least one factor")
    for index, factor in enumerate(factors):
        path = f"$.experiment_spec.factors[{index}]"
        if not isinstance(factor, dict):
            report.error(f"{path} must be an object")
            continue
        factor_id = require_text(factor, "id", path, report)
        for key in ("name", "role", "unit", "rationale"):
            require_text(factor, key, path, report)
        if "base_value" not in factor:
            report.error(f"{path}.base_value is required")
        domain = factor.get("domain")
        if not isinstance(domain, dict) or not is_nonempty(domain.get("type")):
            report.error(f"{path}.domain must be an object with a non-empty type")
        dependencies = factor.get("dependencies")
        if not isinstance(dependencies, list):
            report.error(f"{path}.dependencies must be an array; use [] only when independence is justified")
        if factor_id in factor_ids:
            report.error(f"duplicate factor id: {factor_id}")
        factor_ids.add(factor_id)
    return factor_ids


def validate_design(spec: dict[str, Any], model: dict[str, Any], report: Report) -> None:
    method = require_mapping(spec, "method", "$.experiment_spec", report)
    for key in ("family", "name", "justification"):
        require_text(method, key, "$.experiment_spec.method", report)
    family = str(method.get("family", "")).strip().lower()
    objective = spec.get("objective")
    if objective != "local_diagnostic" and family in {"ofat", "one_factor_at_a_time", "one-factor-at-a-time"}:
        report.error("one-factor-at-a-time cannot support a non-local sensitivity objective")

    design = require_mapping(spec, "design", "$.experiment_spec", report)
    sample_size = design.get("sample_size")
    if not isinstance(sample_size, int) or isinstance(sample_size, bool) or sample_size <= 0:
        report.error("$.experiment_spec.design.sample_size must be a positive integer")
    replications = design.get("replications")
    if not isinstance(replications, int) or isinstance(replications, bool) or replications <= 0:
        report.error("$.experiment_spec.design.replications must be a positive integer")
    for key in ("seed_policy", "budget", "failure_policy", "stop_rule", "software_environment"):
        require_text(design, key, "$.experiment_spec.design", report)
    if str(design.get("failure_policy", "")).strip().lower() in {"ignore", "drop", "silent_drop"}:
        report.error("failure_policy must record and diagnose failed or invalid runs")
    if model.get("stochastic") is True:
        if not isinstance(replications, int) or replications < 2:
            report.error("stochastic models require at least two planned replications")
        if design.get("seed_policy") in (None, "", "not_applicable"):
            report.error("stochastic models require an explicit seed policy")


def validate_estimates(
    data: dict[str, Any], output_ids: set[str], factor_ids: set[str], report: Report
) -> list[dict[str, Any]]:
    raw = require_list(data, "estimates", "$", report)
    estimates: list[dict[str, Any]] = []
    for index, estimate in enumerate(raw):
        path = f"$.estimates[{index}]"
        if not isinstance(estimate, dict):
            report.error(f"{path} must be an object")
            continue
        output_id = require_text(estimate, "output_id", path, report)
        if output_id and output_id not in output_ids:
            report.error(f"{path}.output_id references unknown output: {output_id}")
        refs = estimate.get("factor_ids")
        if not isinstance(refs, list) or not refs:
            report.error(f"{path}.factor_ids must be a non-empty array")
        else:
            unknown = [ref for ref in refs if ref not in factor_ids]
            if unknown:
                report.error(f"{path}.factor_ids contains unknown factors: {unknown}")
        for key in ("measure", "effect_type", "diagnostic_status", "robustness"):
            require_text(estimate, key, path, report)
        value = estimate.get("estimate")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            report.error(f"{path}.estimate must be a finite number")
        for key in ("runs", "replications"):
            value = estimate.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                report.error(f"{path}.{key} must be a positive integer")
        failure_rate = estimate.get("failure_rate")
        if not isinstance(failure_rate, (int, float)) or isinstance(failure_rate, bool) or not 0 <= failure_rate <= 1:
            report.error(f"{path}.failure_rate must be a number from 0 to 1")
        if "uncertainty" not in estimate:
            report.warn(f"{path}.uncertainty is missing; explain why uncertainty is not applicable")
        if not isinstance(estimate.get("limitations"), list):
            report.error(f"{path}.limitations must be an array")
        estimates.append(estimate)
    return estimates


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    for key in REQUIRED_CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and value not in {"approved", "not_applicable"}:
            report.error(f"complete package requires approved or not_applicable checkpoint: {key}")


def validate_findings(data: dict[str, Any], report: Report) -> None:
    findings = require_mapping(data, "findings", "$", report)
    for key in ("influential_factors", "low_influence_candidates", "interactions", "unstable_regions"):
        if not isinstance(findings.get(key), list):
            report.error(f"$.findings.{key} must be an array")
    require_text(findings, "robustness_summary", "$.findings", report)
    rendered = json.dumps(findings, ensure_ascii=False).lower()
    causal_terms = ("доказана причин", "является причиной", "proves caus", "causes the real")
    if any(term in rendered for term in causal_terms):
        report.warn("findings may overstate model sensitivity as real-world causality")


def validate_common_lists(data: dict[str, Any], report: Report) -> None:
    for key in ("limitations", "routing", "sources"):
        if not isinstance(data.get(key), list):
            report.error(f"$.{key} must be an array")


def validate_minimal_state(data: dict[str, Any], status: str, report: Report) -> None:
    blockers = data.get("blockers")
    if not isinstance(blockers, list):
        report.error("$.blockers must be an array for a minimal state package")
    elif status in {"blocked_model_missing", "blocked"} and not any(is_nonempty(item) for item in blockers):
        report.error(f"{status} package requires at least one non-empty blocker")
    elif any(not is_nonempty(item) for item in blockers):
        report.error("$.blockers items must be non-empty strings")

    validate_common_lists(data, report)
    routing = data.get("routing")
    if status in {"blocked_model_missing", "blocked"} and isinstance(routing, list) and not routing:
        report.error(f"{status} package requires an explicit routing decision")
    if status == "qualifying" and isinstance(routing, list) and not routing:
        report.warn("qualifying package has no explicit next route or question")


def validate(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$ must be a JSON object")
        return report

    if data.get("atom_id") != "035":
        report.error("$.atom_id must equal '035'")
    require_text(data, "analysis_id", "$", report)
    require_text(data, "decision", "$", report)
    require_text(data, "user_of_result", "$", report)

    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")

    if status in MINIMAL_STATUSES:
        validate_minimal_state(data, status, report)
        return report

    model = validate_model(data, status if isinstance(status, str) else "", report)
    validate_checkpoints(data, status if isinstance(status, str) else "", report)

    spec = require_mapping(data, "experiment_spec", "$", report)
    require_text(spec, "id", "$.experiment_spec", report)
    require_text(spec, "version", "$.experiment_spec", report)
    objective = spec.get("objective")
    if objective not in ALLOWED_OBJECTIVES:
        report.error(f"$.experiment_spec.objective must be one of {sorted(ALLOWED_OBJECTIVES)}")
    approval = spec.get("approval_status")
    if approval not in ALLOWED_APPROVALS:
        report.error(f"$.experiment_spec.approval_status must be one of {sorted(ALLOWED_APPROVALS)}")
    if status == "complete" and approval != "approved":
        report.error("complete package requires an approved experiment_spec")

    output_ids = validate_outputs(spec, report)
    factor_ids = validate_factors(spec, report)
    if not isinstance(spec.get("fixed_parameters"), list):
        report.error("$.experiment_spec.fixed_parameters must be an array")
    validate_design(spec, model, report)
    estimates = validate_estimates(data, output_ids, factor_ids, report)

    validate_findings(data, report)
    validate_common_lists(data, report)
    if status == "complete" and not estimates:
        report.error("complete package requires at least one sensitivity estimate")
    if status == "complete" and not data.get("routing"):
        report.warn("complete package has no explicit next route or stop decision")
    if not is_nonempty(data.get("raw_runs_ref")):
        report.warn("$.raw_runs_ref is missing; preserve a traceable run log when possible")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to the ATOM-035 JSON package")
    args = parser.parse_args()

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"[ERROR] file not found: {args.package}")
        return 2
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"[ERROR] cannot read valid JSON: {exc}")
        return 2

    report = validate(data)
    for message in report.errors:
        print(f"[ERROR] {message}")
    for message in report.warnings:
        print(f"[WARN] {message}")

    if report.errors:
        print(f"[FAIL] {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"[OK] package is structurally valid with {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
