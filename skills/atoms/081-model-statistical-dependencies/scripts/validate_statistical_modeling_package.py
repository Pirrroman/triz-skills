#!/usr/bin/env python3
"""Validate the machine-readable ATOM-081 statistical-modeling package."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any


MODES = {
    "group_comparison",
    "linear_regression",
    "generalized_linear_model",
    "interaction_or_nonlinearity",
    "hierarchical_model",
    "audit",
}
PACKAGE_STATUSES = {
    "complete",
    "complete_with_limitations",
    "complete_no_applicable_model",
}
MODEL_ROLES = {"primary", "exploratory", "sensitivity"}
SPECIFICATION_TIMINGS = {"prespecified", "post_diagnostic", "exploratory"}
SELECTION_POLICIES = {
    "prespecified",
    "theory_and_design",
    "transparent_exploratory",
    "regularized_with_validation",
    "none",
}
CONTINUOUS_POLICIES = {
    "preserve_continuous",
    "explicit_nonlinear_function",
    "predefined_domain_threshold",
    "not_applicable",
}
RECORD_STATUSES = {"estimated", "unstable", "non_estimable", "failed_diagnostic"}
DIAGNOSTIC_STATUSES = {"pass", "warning", "fail", "not_applicable"}
INTERPRETATION_STATUSES = {
    "draft",
    "pending_human",
    "approved",
    "rejected",
    "not_interpretable",
}
CAUSAL_STATUSES = {"not_claimed", "requires_separate_identification"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def present(obj: dict[str, Any], field: str) -> bool:
    return field in obj


def nonempty(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def require_mapping(value: Any, path: str, report: Report) -> dict[str, Any]:
    if not isinstance(value, dict):
        report.error(f"{path}: expected object")
        return {}
    return value


def require_list(value: Any, path: str, report: Report) -> list[Any]:
    if not isinstance(value, list):
        report.error(f"{path}: expected array")
        return []
    return value


def require_present(obj: dict[str, Any], fields: list[str], path: str, report: Report) -> None:
    for field in fields:
        if not present(obj, field):
            report.error(f"{path}.{field}: missing")


def require_nonempty(obj: dict[str, Any], fields: list[str], path: str, report: Report) -> None:
    for field in fields:
        if field not in obj or not nonempty(obj[field]):
            report.error(f"{path}.{field}: missing or empty")


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_art_090(data: Any, report: Report) -> tuple[dict[str, Any], set[tuple[str, str]]]:
    art = require_mapping(data, "art_090", report)
    require_nonempty(
        art,
        [
            "id",
            "version",
            "research_question",
            "inference_class",
            "population",
            "observation_unit",
            "period",
            "primary_outcome",
            "data_version",
            "model_specifications",
            "human_gates",
            "stop_rule",
            "traceability",
        ],
        "art_090",
        report,
    )
    specs = require_list(art.get("model_specifications"), "art_090.model_specifications", report)
    model_keys: set[tuple[str, str]] = set()
    present_fields = [
        "model_id",
        "model_version",
        "role",
        "outcome",
        "family",
        "link",
        "formula_or_terms",
        "focal_terms",
        "covariates",
        "interactions",
        "nonlinear_terms",
        "dependence_structure",
        "missing_data_policy",
        "weights_policy",
        "contrasts",
        "multiplicity_policy",
        "diagnostics_plan",
        "selection_policy",
        "continuous_predictor_policy",
        "specification_timing",
        "change_reason",
        "data_version",
        "code_plan",
        "human_approval_status",
    ]
    nonempty_fields = [
        "model_id",
        "model_version",
        "role",
        "outcome",
        "family",
        "link",
        "formula_or_terms",
        "focal_terms",
        "dependence_structure",
        "missing_data_policy",
        "weights_policy",
        "multiplicity_policy",
        "diagnostics_plan",
        "selection_policy",
        "continuous_predictor_policy",
        "specification_timing",
        "data_version",
        "code_plan",
        "human_approval_status",
    ]
    for index, value in enumerate(specs):
        path = f"art_090.model_specifications[{index}]"
        spec = require_mapping(value, path, report)
        require_present(spec, present_fields, path, report)
        require_nonempty(spec, nonempty_fields, path, report)
        key = (str(spec.get("model_id", "")), str(spec.get("model_version", "")))
        if all(key):
            if key in model_keys:
                report.error(f"{path}: duplicate model id/version {key[0]}@{key[1]}")
            model_keys.add(key)
        if spec.get("role") not in MODEL_ROLES:
            report.error(f"{path}.role: unsupported value {spec.get('role')!r}")
        if spec.get("specification_timing") not in SPECIFICATION_TIMINGS:
            report.error(
                f"{path}.specification_timing: unsupported value {spec.get('specification_timing')!r}"
            )
        if spec.get("selection_policy") not in SELECTION_POLICIES:
            report.error(f"{path}.selection_policy: unsupported or unsafe value {spec.get('selection_policy')!r}")
        policy = spec.get("continuous_predictor_policy")
        if policy not in CONTINUOUS_POLICIES:
            report.error(f"{path}.continuous_predictor_policy: unsupported value {policy!r}")
        if policy == "predefined_domain_threshold" and not nonempty(spec.get("threshold_justification")):
            report.error(f"{path}.threshold_justification: required for predefined domain threshold")
        if spec.get("specification_timing") != "prespecified" and not nonempty(spec.get("change_reason")):
            report.error(f"{path}.change_reason: required for post-diagnostic or exploratory specification")
        for field in (
            "focal_terms",
            "covariates",
            "interactions",
            "nonlinear_terms",
            "contrasts",
            "diagnostics_plan",
        ):
            require_list(spec.get(field), f"{path}.{field}", report)
    return art, model_keys


def validate_interval(value: Any, path: str, report: Report) -> None:
    interval = require_mapping(value, path, report)
    require_nonempty(interval, ["level"], path, report)
    require_present(interval, ["lower", "upper"], path, report)
    lower = interval.get("lower")
    upper = interval.get("upper")
    if not is_number(lower) or not is_number(upper):
        report.error(f"{path}: lower and upper must be finite numbers")
    elif lower > upper:
        report.error(f"{path}: lower exceeds upper")


def validate_art_091(
    data: Any, model_keys: set[tuple[str, str]], report: Report
) -> tuple[list[dict[str, Any]], set[str]]:
    rows = require_list(data, "art_091", report)
    estimate_ids: set[str] = set()
    valid_rows: list[dict[str, Any]] = []
    fields = [
        "estimate_id",
        "model_id",
        "model_version",
        "outcome",
        "parameter_or_contrast",
        "scale",
        "estimate",
        "interval",
        "n_total",
        "n_effective",
        "method",
        "diagnostic_status",
        "multiplicity_adjustment",
        "sensitivity_status",
        "data_version",
        "code_version",
        "interpretation_status",
        "record_status",
        "limitations",
    ]
    for index, value in enumerate(rows):
        path = f"art_091[{index}]"
        row = require_mapping(value, path, report)
        require_present(row, fields, path, report)
        require_nonempty(
            row,
            [
                "estimate_id",
                "model_id",
                "model_version",
                "outcome",
                "parameter_or_contrast",
                "scale",
                "n_total",
                "n_effective",
                "method",
                "diagnostic_status",
                "multiplicity_adjustment",
                "sensitivity_status",
                "data_version",
                "code_version",
                "interpretation_status",
                "record_status",
            ],
            path,
            report,
        )
        estimate_id = row.get("estimate_id")
        if isinstance(estimate_id, str) and estimate_id:
            if estimate_id in estimate_ids:
                report.error(f"{path}.estimate_id: duplicate {estimate_id}")
            estimate_ids.add(estimate_id)
        model_key = (str(row.get("model_id", "")), str(row.get("model_version", "")))
        if all(model_key) and model_key not in model_keys:
            report.error(f"{path}: unknown model reference {model_key[0]}@{model_key[1]}")
        record_status = row.get("record_status")
        if record_status not in RECORD_STATUSES:
            report.error(f"{path}.record_status: unsupported value {record_status!r}")
        if row.get("diagnostic_status") not in DIAGNOSTIC_STATUSES:
            report.error(f"{path}.diagnostic_status: unsupported value {row.get('diagnostic_status')!r}")
        if row.get("interpretation_status") not in INTERPRETATION_STATUSES:
            report.error(
                f"{path}.interpretation_status: unsupported value {row.get('interpretation_status')!r}"
            )
        if record_status in {"estimated", "unstable"}:
            if not is_number(row.get("estimate")):
                report.error(f"{path}.estimate: finite number required for {record_status}")
            validate_interval(row.get("interval"), f"{path}.interval", report)
        elif not nonempty(row.get("failure_reason")):
            report.error(f"{path}.failure_reason: required for {record_status}")
        for field in ("n_total", "n_effective"):
            if not is_number(row.get(field)) or row[field] <= 0:
                report.error(f"{path}.{field}: positive finite number required")
        if row.get("diagnostic_status") == "fail" and record_status == "estimated":
            report.warn(f"{path}: estimated record has failed diagnostics; limit interpretation")
        valid_rows.append(row)
    return valid_rows, estimate_ids


def validate_art_092(
    data: Any,
    art_090: dict[str, Any],
    model_keys: set[tuple[str, str]],
    estimate_ids: set[str],
    report: Report,
) -> dict[str, Any]:
    art = require_mapping(data, "art_092", report)
    require_present(
        art,
        [
            "package_id",
            "version",
            "question",
            "art_090_version",
            "model_ids",
            "estimate_ids",
            "data_versions",
            "diagnostics_summary",
            "sensitivity_summary",
            "interpretation",
            "limitations",
            "causal_claim_status",
            "code_environment",
            "code_references",
            "human_decisions",
            "next_routes",
            "model_instruction_version",
            "traceability",
        ],
        "art_092",
        report,
    )
    require_nonempty(
        art,
        [
            "package_id",
            "version",
            "question",
            "art_090_version",
            "model_ids",
            "data_versions",
            "diagnostics_summary",
            "sensitivity_summary",
            "interpretation",
            "limitations",
            "causal_claim_status",
            "code_environment",
            "code_references",
            "human_decisions",
            "next_routes",
            "model_instruction_version",
            "traceability",
        ],
        "art_092",
        report,
    )
    if str(art.get("art_090_version")) != str(art_090.get("version")):
        report.error("art_092.art_090_version: does not match art_090.version")
    package_models = set(require_list(art.get("model_ids"), "art_092.model_ids", report))
    known_model_ids = {key[0] for key in model_keys}
    unknown_models = sorted(str(x) for x in package_models - known_model_ids)
    if unknown_models:
        report.error(f"art_092.model_ids: unknown references {', '.join(unknown_models)}")
    package_estimates = set(require_list(art.get("estimate_ids"), "art_092.estimate_ids", report))
    unknown_estimates = sorted(str(x) for x in package_estimates - estimate_ids)
    missing_estimates = sorted(str(x) for x in estimate_ids - package_estimates)
    if unknown_estimates:
        report.error(f"art_092.estimate_ids: unknown references {', '.join(unknown_estimates)}")
    if missing_estimates:
        report.warn(f"art_092.estimate_ids: registry rows not included {', '.join(missing_estimates)}")
    causal = art.get("causal_claim_status")
    if causal not in CAUSAL_STATUSES:
        report.error(f"art_092.causal_claim_status: unsupported value {causal!r}")
    if causal == "requires_separate_identification":
        report.warn("art_092: causal interpretation requires routing to a separate identification design")
    for field in (
        "data_versions",
        "diagnostics_summary",
        "sensitivity_summary",
        "limitations",
        "code_references",
        "human_decisions",
        "next_routes",
    ):
        require_list(art.get(field), f"art_092.{field}", report)
    return art


def validate(data: Any) -> Report:
    report = Report()
    root = require_mapping(data, "root", report)
    require_nonempty(root, ["atom", "atom_version", "mode", "status"], "root", report)
    if str(root.get("atom")) != "081":
        report.error("root.atom: expected '081'")
    if str(root.get("atom_version")) != "0.3":
        report.error("root.atom_version: expected '0.3'")
    if root.get("mode") not in MODES:
        report.error(f"root.mode: unsupported value {root.get('mode')!r}")
    if root.get("status") not in PACKAGE_STATUSES:
        report.error(f"root.status: unsupported value {root.get('status')!r}")

    art_090, model_keys = validate_art_090(root.get("art_090"), report)
    rows, estimate_ids = validate_art_091(root.get("art_091"), model_keys, report)
    validate_art_092(root.get("art_092"), art_090, model_keys, estimate_ids, report)

    if root.get("status") == "complete":
        usable = [
            row
            for row in rows
            if row.get("record_status") in {"estimated", "unstable"}
            and row.get("diagnostic_status") in {"pass", "warning"}
        ]
        if not usable:
            report.error("root.status=complete requires at least one interpretable estimated record")
    if root.get("status") == "complete_no_applicable_model" and any(
        row.get("record_status") == "estimated" and row.get("diagnostic_status") == "pass"
        for row in rows
    ):
        report.warn("root.status=complete_no_applicable_model conflicts with a passing estimated record")
    return report


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: validate_statistical_modeling_package.py PACKAGE.json", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read valid JSON: {exc}", file=sys.stderr)
        return 2
    report = validate(data)
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    if report.errors:
        print(f"FAILED: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"OK: 0 errors, {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
