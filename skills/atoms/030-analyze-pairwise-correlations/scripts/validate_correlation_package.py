#!/usr/bin/env python3
"""Validate a machine-readable ATOM-030 correlation-analysis package."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_input_missing",
    "profiling",
    "draft_pending_method_lock",
    "calculating",
    "analyzing",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
MINIMAL_STATUSES = {"qualifying", "blocked_input_missing", "blocked"}
ALLOWED_MODES = {"specified_pairs", "exploratory_map"}
ALLOWED_GOALS = {"descriptive", "inferential"}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
ALLOWED_SCALES = {"quantitative", "ordinal", "binary", "nominal"}
ALLOWED_METHODS = {"pearson", "spearman", "kendall_tau_b", "not_applicable"}
ALLOWED_PAIR_STATUSES = {"estimated", "conditional", "not_applicable", "insufficient_data"}
ALLOWED_CORRECTIONS = {"none", "bonferroni", "holm", "fdr_bh"}
CHECKPOINTS = {
    "research_question",
    "transformations_and_exclusions",
    "method_and_inference_plan",
    "interpretation_and_use",
}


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
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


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
        values = require_list(data, key, "$", report)
        if key in {"limitations", "sources"} and any(not is_text(item) for item in values):
            report.error(f"$.{key} items must be non-empty strings")


def validate_minimal(data: dict[str, Any], status: str, report: Report) -> None:
    blockers = require_list(data, "blockers", "$", report)
    if status in {"blocked_input_missing", "blocked"} and not any(is_text(item) for item in blockers):
        report.error(f"{status} requires at least one non-empty blocker")
    if any(not is_text(item) for item in blockers):
        report.error("$.blockers items must be non-empty strings")
    require_common_lists(data, report)
    if status in {"blocked_input_missing", "blocked"} and not data.get("routing"):
        report.error(f"{status} requires explicit routing")


def validate_task(data: dict[str, Any], report: Report) -> None:
    task = require_mapping(data, "research_task", "$", report)
    if task.get("artifact_id") != "АРТ-001":
        report.error("$.research_task.artifact_id must be АРТ-001")
    for key in ("version", "question", "unit_of_observation"):
        require_text(task, key, "$.research_task", report)


def validate_data_artifact(data: dict[str, Any], goal: str, report: Report) -> str:
    artifact = require_mapping(data, "data_artifact", "$", report)
    if artifact.get("artifact_id") != "АРТ-018":
        report.error("$.data_artifact.artifact_id must be АРТ-018")
    for key in ("version", "path", "sha256", "unit_of_observation", "dictionary_ref"):
        require_text(artifact, key, "$.data_artifact", report)
    sha = artifact.get("sha256")
    if is_text(sha) and not re.fullmatch(r"[0-9a-fA-F]{64}", sha):
        report.error("$.data_artifact.sha256 must contain 64 hexadecimal characters")
    independence = artifact.get("independence_status")
    if independence not in {"independent", "dependent", "unknown"}:
        report.error("$.data_artifact.independence_status must be independent, dependent, or unknown")
        return ""
    if goal == "inferential" and independence != "independent":
        report.error("inferential package requires independent rows or a dependency-aware route")
    return independence


def validate_plan(data: dict[str, Any], goal: str, report: Report) -> str:
    plan = require_mapping(data, "analysis_plan", "$", report)
    if plan.get("method_locked_before_result") is not True:
        report.error("$.analysis_plan.method_locked_before_result must be true")
    if plan.get("missing_policy") != "pairwise_complete":
        report.error("$.analysis_plan.missing_policy must be pairwise_complete")
    level = plan.get("confidence_level")
    if not is_finite(level) or not 0 < float(level) < 1:
        report.error("$.analysis_plan.confidence_level must be between 0 and 1")
    multiple = require_mapping(plan, "multiple_testing", "$.analysis_plan", report)
    require_text(multiple, "family_id", "$.analysis_plan.multiple_testing", report)
    correction = multiple.get("method")
    if correction not in ALLOWED_CORRECTIONS:
        report.error(
            f"$.analysis_plan.multiple_testing.method must be one of {sorted(ALLOWED_CORRECTIONS)}"
        )
        correction = ""
    require_text(multiple, "rationale", "$.analysis_plan.multiple_testing", report)
    if goal == "descriptive" and correction != "none":
        report.warn("descriptive package specifies a multiple-testing correction; verify that tests are intended")
    return correction


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    missing = CHECKPOINTS - set(checkpoints)
    extra = set(checkpoints) - CHECKPOINTS
    if missing:
        report.error(f"$.human_checkpoints is missing {sorted(missing)}")
    if extra:
        report.warn(f"$.human_checkpoints contains non-standard keys {sorted(extra)}")
    for key in CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
    if status == "complete":
        if checkpoints.get("research_question") != "approved":
            report.error("complete requires approved research_question")
        for key in (
            "transformations_and_exclusions",
            "method_and_inference_plan",
            "interpretation_and_use",
        ):
            if checkpoints.get(key) not in {"approved", "not_applicable"}:
                report.error(f"complete requires {key} to be approved or not_applicable")


def validate_interval(interval: Any, path: str, report: Report) -> None:
    if not isinstance(interval, dict):
        report.error(f"{path} must be an object")
        return
    level = interval.get("level")
    low, high = interval.get("low"), interval.get("high")
    if not is_finite(level) or not 0 < float(level) < 1:
        report.error(f"{path}.level must be between 0 and 1")
    if not is_finite(low) or not is_finite(high):
        report.error(f"{path}.low/high must be finite")
    elif float(low) > float(high):
        report.error(f"{path}.low must be <= high")
    require_text(interval, "method", path, report)


def validate_probability(value: Any, path: str, report: Report) -> None:
    if not is_finite(value) or not 0 <= float(value) <= 1:
        report.error(f"{path} must be between 0 and 1")


def validate_estimates(
    data: dict[str, Any], goal: str, correction: str, report: Report
) -> list[dict[str, Any]]:
    estimates = require_list(data, "estimates", "$", report)
    if not estimates:
        report.error("$.estimates must not be empty for a full package")
        return []
    ids: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    inferential_count = 0
    valid_estimates: list[dict[str, Any]] = []
    for index, estimate in enumerate(estimates):
        path = f"$.estimates[{index}]"
        if not isinstance(estimate, dict):
            report.error(f"{path} must be an object")
            continue
        estimate_id = require_text(estimate, "estimate_id", path, report)
        x = require_text(estimate, "x", path, report)
        y = require_text(estimate, "y", path, report)
        if estimate_id in ids:
            report.error(f"duplicate estimate_id: {estimate_id}")
        ids.add(estimate_id)
        if x and y:
            key = tuple(sorted((x, y)))
            if key in pairs:
                report.error(f"duplicate variable pair: {x}, {y}")
            pairs.add(key)
        for key in ("x_scale", "y_scale"):
            if estimate.get(key) not in ALLOWED_SCALES:
                report.error(f"{path}.{key} must be one of {sorted(ALLOWED_SCALES)}")
        method = estimate.get("method")
        if method not in ALLOWED_METHODS:
            report.error(f"{path}.method must be one of {sorted(ALLOWED_METHODS)}")
        require_text(estimate, "method_rationale", path, report)
        require_text(estimate, "shape_assessment", path, report)
        require_text(estimate, "method_locked_at", path, report)
        if estimate.get("method_selected_before_coefficient") is not True:
            report.error(f"{path}.method_selected_before_coefficient must be true")
        n = estimate.get("effective_n")
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            report.error(f"{path}.effective_n must be a non-negative integer")
        if estimate.get("missing_policy") != "pairwise_complete":
            report.error(f"{path}.missing_policy must be pairwise_complete")
        status = estimate.get("status")
        if status not in ALLOWED_PAIR_STATUSES:
            report.error(f"{path}.status must be one of {sorted(ALLOWED_PAIR_STATUSES)}")
        if not isinstance(estimate.get("diagnostics"), dict):
            report.error(f"{path}.diagnostics must be an object")
        if not isinstance(estimate.get("sensitivity"), dict):
            report.error(f"{path}.sensitivity must be an object")
        limitations = estimate.get("limitations")
        if not isinstance(limitations, list) or any(not is_text(item) for item in limitations):
            report.error(f"{path}.limitations must be an array of non-empty strings")

        coefficient = estimate.get("coefficient")
        if status in {"estimated", "conditional"}:
            if not is_finite(coefficient) or not -1 <= float(coefficient) <= 1:
                report.error(f"{path}.coefficient must be finite and between -1 and 1")
            direction = estimate.get("direction")
            if direction not in {"positive", "negative", "zero"}:
                report.error(f"{path}.direction must be positive, negative, or zero")
            elif is_finite(coefficient):
                expected = "positive" if coefficient > 0 else "negative" if coefficient < 0 else "zero"
                if direction != expected:
                    report.error(f"{path}.direction does not match coefficient sign")
            interval = estimate.get("confidence_interval")
            reason = estimate.get("confidence_interval_reason")
            if interval is None:
                if not is_text(reason):
                    report.error(f"{path} requires confidence_interval or confidence_interval_reason")
            else:
                validate_interval(interval, f"{path}.confidence_interval", report)
        else:
            if coefficient is not None:
                report.error(f"{path}.coefficient must be null for {status}")
            if estimate.get("p_value") is not None or estimate.get("adjusted_p_value") is not None:
                report.error(f"{path} must not contain p-values for {status}")
        if method == "not_applicable" and status != "not_applicable":
            report.error(f"{path} with method=not_applicable must have status=not_applicable")

        inference_applicable = estimate.get("inference_applicable")
        if not isinstance(inference_applicable, bool):
            report.error(f"{path}.inference_applicable must be boolean")
        if goal == "inferential" and inference_applicable and status in {"estimated", "conditional"}:
            inferential_count += 1
            validate_probability(estimate.get("p_value"), f"{path}.p_value", report)
            validate_probability(
                estimate.get("adjusted_p_value"), f"{path}.adjusted_p_value", report
            )
            require_text(estimate, "p_value_method", path, report)
        elif goal == "descriptive" and estimate.get("p_value") is not None:
            report.warn(f"{path} contains a p-value in a descriptive package")
        valid_estimates.append(estimate)

    if goal == "inferential" and inferential_count > 1 and correction == "none":
        report.error("multiple inferential estimates require an explicit correction")
    return valid_estimates


def validate_computation(data: dict[str, Any], report: Report) -> None:
    computation = require_mapping(data, "computation", "$", report)
    for key in ("engine", "run_id", "generated_at"):
        require_text(computation, key, "$.computation", report)
    if isinstance(computation.get("seed"), bool) or not isinstance(computation.get("seed"), int):
        report.error("$.computation.seed must be an integer")
    environment = require_mapping(computation, "environment", "$.computation", report)
    for key in ("python", "pandas", "numpy", "scipy"):
        require_text(environment, key, "$.computation.environment", report)


def warn_causal_findings(findings: list[Any], report: Report) -> None:
    causal = re.compile(
        r"\b(вызывает|вызвал|вызвала|приводит к|обусловливает|является причиной|causes?|leads to)\b",
        re.IGNORECASE,
    )
    for index, finding in enumerate(findings):
        if not is_text(finding):
            report.error(f"$.findings[{index}] must be a non-empty string")
        elif causal.search(finding):
            report.warn(f"$.findings[{index}] contains causal language; verify that it is explicitly negated")


def validate(data: dict[str, Any]) -> Report:
    report = Report()
    if data.get("atom_id") != "030":
        report.error("$.atom_id must be 030")
    require_text(data, "analysis_id", "$", report)
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = ""
    if status in MINIMAL_STATUSES:
        validate_minimal(data, status, report)
        return report

    mode = data.get("mode")
    if mode not in ALLOWED_MODES:
        report.error(f"$.mode must be one of {sorted(ALLOWED_MODES)}")
    goal = data.get("goal")
    if goal not in ALLOWED_GOALS:
        report.error(f"$.goal must be one of {sorted(ALLOWED_GOALS)}")
        goal = ""
    require_text(data, "decision", "$", report)
    require_text(data, "user_of_result", "$", report)
    validate_task(data, report)
    validate_data_artifact(data, goal, report)
    correction = validate_plan(data, goal, report)
    validate_checkpoints(data, status, report)
    estimates = validate_estimates(data, goal, correction, report)
    validate_computation(data, report)
    require_common_lists(data, report)
    findings = require_list(data, "findings", "$", report)
    warn_causal_findings(findings, report)
    if status == "complete" and not findings:
        report.warn("complete package has no natural-language findings")
    if not data.get("plots_ref"):
        report.warn("$.plots_ref is empty; АРТ-020 should retain diagnostic plots")
    if not any(estimate.get("status") == "estimated" for estimate in estimates):
        report.warn("package contains no fully estimated pair")
    return report


def load(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON package: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("package root must be an object")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an ATOM-030 correlation package")
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    try:
        data = load(args.package)
    except ValueError as exc:
        print(f"INVALID: {exc}")
        return 2
    report = validate(data)
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    if report.errors:
        print(f"INVALID: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"VALID: 0 errors, {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
