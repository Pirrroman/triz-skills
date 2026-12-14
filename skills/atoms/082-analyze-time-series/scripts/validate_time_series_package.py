#!/usr/bin/env python3
"""Validate the machine-readable ATOM-082 time-series package."""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


MODES = {"temporal_structure", "structural_change", "forecast", "audit"}
PACKAGE_STATUSES = {
    "complete",
    "complete_with_limitations",
    "complete_no_applicable_model",
    "blocked",
}
MODEL_ROLES = {"baseline", "candidate", "diagnostic", "sensitivity"}
SPECIFICATION_TIMINGS = {"prespecified", "post_diagnostic", "exploratory"}
RECORD_TYPES = {"diagnostic", "backtest", "forecast", "structural_flag"}
FORECAST_RECORD_TYPES = {"backtest", "forecast"}
FORECAST_ROLES = {"baseline", "candidate"}
VALIDATION_STRATEGIES = {
    "blocked_holdout",
    "rolling_origin",
    "expanding_origin",
    "sliding_window",
    "k_fold_special_case",
}
CHECK_STATUSES = {"pass", "warning", "fail", "not_applicable"}
AVAILABILITY_STATUSES = {"pass", "not_applicable", "unknown", "fail"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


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


def require_present(
    obj: dict[str, Any], fields: list[str], path: str, report: Report
) -> None:
    for field in fields:
        if field not in obj:
            report.error(f"{path}.{field}: missing")


def require_nonempty(
    obj: dict[str, Any], fields: list[str], path: str, report: Report
) -> None:
    for field in fields:
        if field not in obj or not nonempty(obj[field]):
            report.error(f"{path}.{field}: missing or empty")


def is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def validate_window(value: Any, path: str, report: Report) -> tuple[Any, Any]:
    window = require_mapping(value, path, report)
    require_nonempty(window, ["start", "end"], path, report)
    return window.get("start"), window.get("end")


def validate_series(value: Any, report: Report) -> dict[str, Any]:
    series = require_mapping(value, "art_093.series", report)
    require_present(
        series,
        [
            "series_id",
            "metric",
            "unit",
            "event_time_field",
            "record_time_field",
            "timezone",
            "frequency",
            "calendar",
            "period",
            "cutoff",
            "aggregation",
            "missingness_policy",
            "irregularity_status",
            "definition_changes",
            "transformations",
            "data_version",
        ],
        "art_093.series",
        report,
    )
    require_nonempty(
        series,
        [
            "series_id",
            "metric",
            "unit",
            "event_time_field",
            "timezone",
            "frequency",
            "calendar",
            "period",
            "cutoff",
            "aggregation",
            "missingness_policy",
            "irregularity_status",
            "data_version",
        ],
        "art_093.series",
        report,
    )
    validate_window(series.get("period"), "art_093.series.period", report)
    require_list(
        series.get("definition_changes"),
        "art_093.series.definition_changes",
        report,
    )
    require_list(
        series.get("transformations"),
        "art_093.series.transformations",
        report,
    )
    return series


def validate_models(
    value: Any, report: Report
) -> tuple[dict[str, str], set[tuple[str, str]]]:
    models = require_list(value, "art_093.model_specifications", report)
    roles: dict[str, str] = {}
    model_keys: set[tuple[str, str]] = set()
    for index, item in enumerate(models):
        path = f"art_093.model_specifications[{index}]"
        model = require_mapping(item, path, report)
        require_present(
            model,
            [
                "model_id",
                "model_version",
                "role",
                "class",
                "parameters",
                "diagnostics_plan",
                "specification_timing",
                "change_reason",
            ],
            path,
            report,
        )
        require_nonempty(
            model,
            [
                "model_id",
                "model_version",
                "role",
                "class",
                "specification_timing",
            ],
            path,
            report,
        )
        model_id = str(model.get("model_id", ""))
        model_version = str(model.get("model_version", ""))
        role = model.get("role")
        key = (model_id, model_version)
        if all(key):
            if key in model_keys:
                report.error(f"{path}: duplicate model {model_id}@{model_version}")
            model_keys.add(key)
        if role not in MODEL_ROLES:
            report.error(f"{path}.role: unsupported value {role!r}")
        elif model_id:
            roles[model_id] = role
        timing = model.get("specification_timing")
        if timing not in SPECIFICATION_TIMINGS:
            report.error(f"{path}.specification_timing: unsupported value {timing!r}")
        if timing != "prespecified" and not nonempty(model.get("change_reason")):
            report.error(
                f"{path}.change_reason: required for post-diagnostic or exploratory specification"
            )
        require_mapping(model.get("parameters"), f"{path}.parameters", report)
        require_list(model.get("diagnostics_plan"), f"{path}.diagnostics_plan", report)
    return roles, model_keys


def validate_forecast_spec(
    value: Any,
    forecast_mode: bool,
    model_roles: dict[str, str],
    report: Report,
) -> dict[str, Any]:
    spec = require_mapping(value, "art_093.forecast_specification", report)
    require_present(spec, ["enabled"], "art_093.forecast_specification", report)
    enabled = spec.get("enabled")
    if not isinstance(enabled, bool):
        report.error("art_093.forecast_specification.enabled: expected boolean")
        enabled = False
    if forecast_mode != enabled:
        report.error(
            "analysis_modes and art_093.forecast_specification.enabled are inconsistent"
        )
    if not enabled:
        return spec

    require_nonempty(
        spec,
        [
            "horizon",
            "origin_policy",
            "validation",
            "baseline_model_id",
            "point_metrics",
            "probabilistic",
        ],
        "art_093.forecast_specification",
        report,
    )
    validation = require_mapping(
        spec.get("validation"), "art_093.forecast_specification.validation", report
    )
    require_nonempty(
        validation,
        [
            "strategy",
            "training_window_policy",
            "evaluation_window_policy",
            "no_lookahead_status",
        ],
        "art_093.forecast_specification.validation",
        report,
    )
    require_present(
        validation,
        ["k_fold_justification"],
        "art_093.forecast_specification.validation",
        report,
    )
    strategy = validation.get("strategy")
    if strategy not in VALIDATION_STRATEGIES:
        report.error(
            "art_093.forecast_specification.validation.strategy: "
            f"unsupported value {strategy!r}"
        )
    if strategy == "k_fold_special_case" and not nonempty(
        validation.get("k_fold_justification")
    ):
        report.error(
            "art_093.forecast_specification.validation.k_fold_justification: "
            "required for k_fold_special_case"
        )
    if validation.get("no_lookahead_status") != "pass":
        report.error(
            "art_093.forecast_specification.validation.no_lookahead_status "
            "must be 'pass' for a completed forecast"
        )

    baseline = str(spec.get("baseline_model_id", ""))
    if model_roles.get(baseline) != "baseline":
        report.error(
            "art_093.forecast_specification.baseline_model_id must reference "
            "a baseline model specification"
        )
    if "candidate" not in model_roles.values():
        report.error("art_093.model_specifications: forecast requires a candidate model")
    require_list(
        spec.get("point_metrics"),
        "art_093.forecast_specification.point_metrics",
        report,
    )
    if not spec.get("point_metrics"):
        report.error("art_093.forecast_specification.point_metrics: empty")

    probabilistic = require_mapping(
        spec.get("probabilistic"),
        "art_093.forecast_specification.probabilistic",
        report,
    )
    require_present(
        probabilistic,
        ["enabled", "proper_scoring_rules", "calibration_diagnostics"],
        "art_093.forecast_specification.probabilistic",
        report,
    )
    scoring = require_list(
        probabilistic.get("proper_scoring_rules"),
        "art_093.forecast_specification.probabilistic.proper_scoring_rules",
        report,
    )
    calibration = require_list(
        probabilistic.get("calibration_diagnostics"),
        "art_093.forecast_specification.probabilistic.calibration_diagnostics",
        report,
    )
    if probabilistic.get("enabled") and not scoring and not calibration:
        report.error(
            "art_093.forecast_specification.probabilistic: enabled forecast "
            "requires a proper scoring rule and/or calibration diagnostic"
        )

    predictors = require_list(
        spec.get("exogenous_predictors"),
        "art_093.forecast_specification.exogenous_predictors",
        report,
    )
    for index, item in enumerate(predictors):
        path = f"art_093.forecast_specification.exogenous_predictors[{index}]"
        predictor = require_mapping(item, path, report)
        require_nonempty(
            predictor,
            ["name", "availability_at_origin", "availability_on_horizon", "source"],
            path,
            report,
        )
        if predictor.get("availability_at_origin") is not True:
            report.error(f"{path}.availability_at_origin must be true")
        if predictor.get("availability_on_horizon") is not True:
            report.error(f"{path}.availability_on_horizon must be true")
    return spec


def validate_art_093(
    value: Any, modes: set[str], report: Report
) -> tuple[dict[str, Any], dict[str, str], set[tuple[str, str]], dict[str, Any]]:
    art = require_mapping(value, "art_093", report)
    require_nonempty(
        art,
        [
            "id",
            "version",
            "research_question",
            "decision_use",
            "inference_class",
            "input_refs",
            "series",
            "forecast_specification",
            "human_gates",
            "stop_rule",
            "traceability",
        ],
        "art_093",
        report,
    )
    refs = require_mapping(art.get("input_refs"), "art_093.input_refs", report)
    require_present(refs, ["art_001", "art_018", "art_084"], "art_093.input_refs", report)
    require_nonempty(refs, ["art_001", "art_018"], "art_093.input_refs", report)
    validate_series(art.get("series"), report)
    roles, model_keys = validate_models(art.get("model_specifications"), report)
    forecast_spec = validate_forecast_spec(
        art.get("forecast_specification"), "forecast" in modes, roles, report
    )
    require_list(art.get("human_gates"), "art_093.human_gates", report)
    require_mapping(art.get("traceability"), "art_093.traceability", report)
    return art, roles, model_keys, forecast_spec


def comparable_signature(record: dict[str, Any]) -> str:
    value = {
        "forecast_origin": record.get("forecast_origin"),
        "training_window": record.get("training_window"),
        "evaluation_window": record.get("evaluation_window"),
        "horizon": record.get("horizon"),
    }
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def validate_art_094(
    value: Any,
    model_keys: set[tuple[str, str]],
    forecast_enabled: bool,
    probabilistic_enabled: bool,
    package_status: str,
    report: Report,
) -> list[dict[str, Any]]:
    rows = require_list(value, "art_094", report)
    if package_status not in {"blocked", "complete_no_applicable_model"} and not rows:
        report.error("art_094: completed analysis requires records")
    record_ids: set[str] = set()
    comparisons: dict[str, list[dict[str, Any]]] = defaultdict(list)
    validated: list[dict[str, Any]] = []

    for index, item in enumerate(rows):
        path = f"art_094[{index}]"
        row = require_mapping(item, path, report)
        require_present(
            row,
            [
                "record_id",
                "record_type",
                "series_id",
                "model_id",
                "model_version",
                "model_role",
                "data_version",
                "code_version",
                "diagnostics",
                "structural_flags",
                "limitations",
            ],
            path,
            report,
        )
        require_nonempty(
            row,
            [
                "record_id",
                "record_type",
                "series_id",
                "model_id",
                "model_version",
                "model_role",
                "data_version",
                "code_version",
            ],
            path,
            report,
        )
        record_id = str(row.get("record_id", ""))
        if record_id in record_ids:
            report.error(f"{path}.record_id: duplicate {record_id!r}")
        record_ids.add(record_id)
        record_type = row.get("record_type")
        if record_type not in RECORD_TYPES:
            report.error(f"{path}.record_type: unsupported value {record_type!r}")
        key = (str(row.get("model_id", "")), str(row.get("model_version", "")))
        if all(key) and key not in model_keys:
            report.error(f"{path}: model {key[0]}@{key[1]} is absent from ART-093")
        require_mapping(row.get("diagnostics"), f"{path}.diagnostics", report)
        require_list(row.get("structural_flags"), f"{path}.structural_flags", report)
        require_list(row.get("limitations"), f"{path}.limitations", report)

        if record_type in FORECAST_RECORD_TYPES:
            require_present(
                row,
                [
                    "comparison_set_id",
                    "forecast_origin",
                    "training_window",
                    "evaluation_window",
                    "horizon",
                    "point_forecast",
                    "actual",
                    "point_metrics",
                    "probabilistic_forecast",
                    "probabilistic_scores",
                    "calibration_diagnostics",
                    "exogenous_availability_status",
                ],
                path,
                report,
            )
            require_nonempty(
                row,
                [
                    "comparison_set_id",
                    "forecast_origin",
                    "training_window",
                    "evaluation_window",
                    "horizon",
                    "point_forecast",
                    "point_metrics",
                    "exogenous_availability_status",
                ],
                path,
                report,
            )
            if row.get("model_role") not in FORECAST_ROLES:
                report.error(
                    f"{path}.model_role: forecast record must be baseline or candidate"
                )
            validate_window(row.get("training_window"), f"{path}.training_window", report)
            validate_window(
                row.get("evaluation_window"), f"{path}.evaluation_window", report
            )
            if record_type == "backtest" and not nonempty(row.get("actual")):
                report.error(f"{path}.actual: required for backtest")
            require_mapping(row.get("point_metrics"), f"{path}.point_metrics", report)
            if row.get("exogenous_availability_status") not in AVAILABILITY_STATUSES:
                report.error(
                    f"{path}.exogenous_availability_status: unsupported value "
                    f"{row.get('exogenous_availability_status')!r}"
                )
            elif (
                package_status in {"complete", "complete_with_limitations"}
                and row.get("exogenous_availability_status") not in {"pass", "not_applicable"}
            ):
                report.error(
                    f"{path}.exogenous_availability_status must pass for completed package"
                )
            comparison_id = str(row.get("comparison_set_id", ""))
            if comparison_id:
                comparisons[comparison_id].append(row)
            if (
                probabilistic_enabled
                and row.get("model_role") == "candidate"
                and record_type == "backtest"
            ):
                scores = row.get("probabilistic_scores")
                calibration = row.get("calibration_diagnostics")
                if not nonempty(scores) and not nonempty(calibration):
                    report.error(
                        f"{path}: probabilistic candidate backtest requires scores "
                        "and/or calibration diagnostics"
                    )
        validated.append(row)

    if forecast_enabled and package_status in {"complete", "complete_with_limitations"}:
        if not comparisons:
            report.error("art_094: completed forecast requires comparison sets")
        for comparison_id, group in comparisons.items():
            roles = {row.get("model_role") for row in group}
            if "baseline" not in roles or "candidate" not in roles:
                report.error(
                    f"art_094 comparison_set_id {comparison_id!r}: "
                    "requires baseline and candidate"
                )
            signatures = {comparable_signature(row) for row in group}
            if len(signatures) != 1:
                report.error(
                    f"art_094 comparison_set_id {comparison_id!r}: "
                    "models use different origins, windows, or horizons"
                )
    return validated


def validate_art_095(
    value: Any,
    package_status: str,
    forecast_enabled: bool,
    report: Report,
) -> dict[str, Any]:
    art = require_mapping(value, "art_095", report)
    require_present(
        art,
        [
            "id",
            "version",
            "summary",
            "data_version",
            "code_environment",
            "diagnostics_summary",
            "interpretation",
            "limitations",
            "human_decisions",
            "routes",
            "reproducibility",
            "blockers",
            "checks",
        ],
        "art_095",
        report,
    )
    require_nonempty(
        art,
        [
            "id",
            "version",
            "summary",
            "data_version",
            "code_environment",
            "routes",
            "reproducibility",
            "checks",
        ],
        "art_095",
        report,
    )
    for field in (
        "diagnostics_summary",
        "interpretation",
        "limitations",
        "human_decisions",
        "routes",
        "blockers",
    ):
        require_list(art.get(field), f"art_095.{field}", report)
    require_mapping(art.get("code_environment"), "art_095.code_environment", report)
    require_mapping(art.get("reproducibility"), "art_095.reproducibility", report)
    checks = require_mapping(art.get("checks"), "art_095.checks", report)
    require_nonempty(
        checks,
        [
            "time_axis_status",
            "no_lookahead_status",
            "baseline_comparison_status",
            "uncertainty_status",
            "causal_boundary_status",
        ],
        "art_095.checks",
        report,
    )
    for field, status in checks.items():
        if field.endswith("_status") and status not in CHECK_STATUSES:
            report.error(f"art_095.checks.{field}: unsupported value {status!r}")

    completed = package_status in {"complete", "complete_with_limitations"}
    if completed:
        required_pass = ["time_axis_status", "no_lookahead_status", "causal_boundary_status"]
        if forecast_enabled:
            required_pass.extend(["baseline_comparison_status", "uncertainty_status"])
        for field in required_pass:
            if checks.get(field) != "pass":
                report.error(f"art_095.checks.{field}: must be 'pass' when complete")
        if package_status == "complete" and art.get("limitations"):
            report.warn("art_095.limitations: nonempty while package_status is complete")
    if package_status == "blocked" and not art.get("blockers"):
        report.error("art_095.blockers: blocked package requires at least one blocker")
    return art


def validate_package(data: Any) -> Report:
    report = Report()
    package = require_mapping(data, "package", report)
    require_nonempty(
        package,
        [
            "atom_id",
            "atom_version",
            "package_status",
            "analysis_modes",
            "art_093",
            "art_094",
            "art_095",
        ],
        "package",
        report,
    )
    if str(package.get("atom_id")) != "082":
        report.error("package.atom_id: expected '082'")
    if str(package.get("atom_version")) != "0.3":
        report.error("package.atom_version: expected '0.3'")
    package_status = str(package.get("package_status", ""))
    if package_status not in PACKAGE_STATUSES:
        report.error(f"package.package_status: unsupported value {package_status!r}")

    modes_list = require_list(package.get("analysis_modes"), "package.analysis_modes", report)
    modes = {str(mode) for mode in modes_list}
    unsupported = modes - MODES
    if unsupported:
        report.error(f"package.analysis_modes: unsupported values {sorted(unsupported)}")
    if not modes:
        report.error("package.analysis_modes: empty")

    _, _, model_keys, forecast_spec = validate_art_093(
        package.get("art_093"), modes, report
    )
    probabilistic = require_mapping(
        forecast_spec.get("probabilistic"),
        "art_093.forecast_specification.probabilistic",
        report,
    )
    forecast_enabled = forecast_spec.get("enabled") is True
    probabilistic_enabled = probabilistic.get("enabled") is True
    validate_art_094(
        package.get("art_094"),
        model_keys,
        forecast_enabled,
        probabilistic_enabled,
        package_status,
        report,
    )
    validate_art_095(
        package.get("art_095"), package_status, forecast_enabled, report
    )
    return report


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: validate_time_series_package.py <package.json>", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"[ERROR] file not found: {path}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[ERROR] cannot read JSON: {exc}", file=sys.stderr)
        return 2

    report = validate_package(data)
    for warning in report.warnings:
        print(f"[WARNING] {warning}")
    for error in report.errors:
        print(f"[ERROR] {error}", file=sys.stderr)
    if report.errors:
        print(
            f"[FAIL] {len(report.errors)} error(s), {len(report.warnings)} warning(s)",
            file=sys.stderr,
        )
        return 1
    print(f"[OK] ATOM-082 package is valid; {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
