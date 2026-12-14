#!/usr/bin/env python3
"""Validate an ATOM-063 JSON package and its human/stage invariants."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


STATUSES = {
    "qualifying",
    "draft_pending_human_design",
    "planning",
    "draft_pending_human_launch",
    "field_execution",
    "data_frozen",
    "diagnosing",
    "blocked_integrity",
    "analyzing",
    "draft_pending_human_interpretation",
    "complete",
    "blocked",
    "routed",
}
GATE_NAMES = ("design", "launch", "field_confirmation", "interpretation")
GATE_STATUSES = {"pending", "approved", "rejected"}
HYPOTHESIS_STATUSES = {
    "поддерживается",
    "противоречит",
    "неразличимо",
    "недостаточно данных",
}


class Validator:
    def __init__(self, package: dict[str, Any]):
        self.package = package
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def require_dict(self, value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            self.error(f"{path} must be an object")
            return {}
        return value

    def require_list(self, value: Any, path: str, *, nonempty: bool = False) -> list[Any]:
        if not isinstance(value, list):
            self.error(f"{path} must be an array")
            return []
        if nonempty and not value:
            self.error(f"{path} cannot be empty")
        return value

    def require_fields(self, obj: dict[str, Any], path: str, fields: tuple[str, ...]) -> None:
        for field in fields:
            if field not in obj or obj[field] in (None, ""):
                self.error(f"{path}.{field} is required")

    def parse_time(self, value: Any, path: str) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            self.error(f"{path} must be ISO-8601")
            return None

    def check_gate(self, gates: dict[str, Any], name: str) -> str:
        gate = self.require_dict(gates.get(name), f"human_gates.{name}")
        status = gate.get("status")
        if status not in GATE_STATUSES:
            self.error(f"human_gates.{name}.status must be pending, approved, or rejected")
            return ""
        if status == "approved":
            self.require_fields(gate, f"human_gates.{name}", ("approved_by", "approved_at"))
            self.parse_time(gate.get("approved_at"), f"human_gates.{name}.approved_at")
        return status

    def check_art198(self, art: dict[str, Any]) -> None:
        self.require_fields(
            art,
            "artifacts.ART-198",
            (
                "experiment_id",
                "design_version",
                "decision_question",
                "hypothesis_ids",
                "population",
                "control",
                "variants",
                "randomization_unit",
                "analysis_unit",
                "assignment",
                "exposure_rule",
                "estimand",
                "metrics",
                "practical_threshold",
                "error_control",
                "sample_size_plan",
                "stopping_rule",
                "multiplicity_plan",
                "missingness_plan",
                "interference_plan",
                "human_owner",
            ),
        )
        self.require_list(art.get("hypothesis_ids"), "artifacts.ART-198.hypothesis_ids", nonempty=True)
        self.require_list(art.get("variants"), "artifacts.ART-198.variants", nonempty=True)
        metrics = self.require_dict(art.get("metrics"), "artifacts.ART-198.metrics")
        self.require_list(metrics.get("primary"), "artifacts.ART-198.metrics.primary", nonempty=True)
        self.require_list(metrics.get("guardrails"), "artifacts.ART-198.metrics.guardrails")
        assignment = self.require_dict(art.get("assignment"), "artifacts.ART-198.assignment")
        self.require_fields(assignment, "artifacts.ART-198.assignment", ("method", "planned_proportions", "algorithm_version"))
        proportions = assignment.get("planned_proportions")
        if isinstance(proportions, dict):
            try:
                values = [float(value) for value in proportions.values()]
                if any(value <= 0 for value in values) or abs(sum(values) - 1) > 1e-9:
                    self.error("artifacts.ART-198.assignment.planned_proportions must be positive and sum to 1")
            except (TypeError, ValueError):
                self.error("artifacts.ART-198.assignment.planned_proportions values must be numeric")
        else:
            self.error("artifacts.ART-198.assignment.planned_proportions must be an object")
        error_control = self.require_dict(art.get("error_control"), "artifacts.ART-198.error_control")
        self.require_fields(error_control, "artifacts.ART-198.error_control", ("alpha", "power", "sidedness"))
        for field in ("alpha", "power"):
            value = error_control.get(field)
            if not isinstance(value, (int, float)) or not 0 < value < 1:
                self.error(f"artifacts.ART-198.error_control.{field} must be numeric in (0, 1)")
        if error_control.get("alpha") == 0.05:
            self.warn("alpha=0.05 is allowed only if justified and human-approved; it is not a universal ATOM-063 default")
        threshold = self.require_dict(art.get("practical_threshold"), "artifacts.ART-198.practical_threshold")
        self.require_fields(threshold, "artifacts.ART-198.practical_threshold", ("metric_id", "value", "unit", "approved_by"))
        stopping = self.require_dict(art.get("stopping_rule"), "artifacts.ART-198.stopping_rule")
        if stopping.get("mode") not in {"fixed", "sequential"}:
            self.error("artifacts.ART-198.stopping_rule.mode must be fixed or sequential")
        if stopping.get("mode") == "sequential" and not stopping.get("method"):
            self.error("sequential stopping requires artifacts.ART-198.stopping_rule.method")
        if art.get("randomization_unit") != art.get("analysis_unit") and not art.get("dependency_adjustment"):
            self.warn("randomization_unit differs from analysis_unit; document dependency_adjustment")

    def check_art018(self, art: dict[str, Any]) -> None:
        self.require_fields(
            art,
            "artifacts.ART-018",
            (
                "experiment_id",
                "dataset_version",
                "role",
                "randomization_unit",
                "analysis_unit",
                "raw_export_ref",
                "checksum",
                "frozen_at",
                "data_fields",
                "transformations",
            ),
        )
        if art.get("role") not in {"исходный снимок", "аналитическая выборка"}:
            self.error("artifacts.ART-018.role must be исходный снимок or аналитическая выборка")
        self.require_list(art.get("data_fields"), "artifacts.ART-018.data_fields", nonempty=True)
        self.require_list(art.get("transformations"), "artifacts.ART-018.transformations")
        self.parse_time(art.get("frozen_at"), "artifacts.ART-018.frozen_at")

    def check_art199(self, art: dict[str, Any]) -> None:
        self.require_fields(art, "artifacts.ART-199", ("integrity_version", "design_version", "dataset_version", "checks", "causal_interpretation"))
        checks = self.require_list(art.get("checks"), "artifacts.ART-199.checks", nonempty=True)
        for index, check_raw in enumerate(checks):
            check = self.require_dict(check_raw, f"artifacts.ART-199.checks[{index}]")
            self.require_fields(check, f"artifacts.ART-199.checks[{index}]", ("name", "status", "severity", "evidence_ref"))
            if check.get("severity") not in {"none", "warning", "substantial", "blocking"}:
                self.error(f"artifacts.ART-199.checks[{index}].severity is invalid")
        if art.get("causal_interpretation") not in {"allowed", "restricted", "blocked"}:
            self.error("artifacts.ART-199.causal_interpretation must be allowed, restricted, or blocked")

    def check_art200(self, art: dict[str, Any]) -> None:
        self.require_fields(
            art,
            "artifacts.ART-200",
            (
                "analysis_version",
                "design_version",
                "dataset_version",
                "integrity_version",
                "analysis_population",
                "estimand",
                "method",
                "effect_estimate",
                "uncertainty_interval",
                "practical_threshold_comparison",
                "code_ref",
                "environment",
                "hypothesis_results",
                "exploratory_analyses",
            ),
        )
        effect = self.require_dict(art.get("effect_estimate"), "artifacts.ART-200.effect_estimate")
        self.require_fields(effect, "artifacts.ART-200.effect_estimate", ("value", "unit"))
        interval = self.require_dict(art.get("uncertainty_interval"), "artifacts.ART-200.uncertainty_interval")
        self.require_fields(interval, "artifacts.ART-200.uncertainty_interval", ("level", "lower", "upper"))
        lower, upper = interval.get("lower"), interval.get("upper")
        if isinstance(lower, (int, float)) and isinstance(upper, (int, float)):
            if lower > upper:
                self.error("artifacts.ART-200.uncertainty_interval.lower cannot exceed upper")
        else:
            self.error("artifacts.ART-200 uncertainty bounds must be numeric")
        results = self.require_list(art.get("hypothesis_results"), "artifacts.ART-200.hypothesis_results", nonempty=True)
        for index, result_raw in enumerate(results):
            result = self.require_dict(result_raw, f"artifacts.ART-200.hypothesis_results[{index}]")
            self.require_fields(result, f"artifacts.ART-200.hypothesis_results[{index}]", ("hypothesis_id", "status", "reason"))
            if result.get("status") not in HYPOTHESIS_STATUSES:
                self.error(f"artifacts.ART-200.hypothesis_results[{index}].status is invalid")
        self.require_list(art.get("exploratory_analyses"), "artifacts.ART-200.exploratory_analyses")

    def check_art201(self, art: dict[str, Any]) -> None:
        self.require_fields(
            art,
            "artifacts.ART-201",
            (
                "result_version",
                "summary",
                "integrity_decision",
                "metric_results",
                "hypothesis_statuses",
                "human_field_record",
                "limitations",
                "routes",
            ),
        )
        self.require_list(art.get("metric_results"), "artifacts.ART-201.metric_results", nonempty=True)
        statuses = self.require_list(art.get("hypothesis_statuses"), "artifacts.ART-201.hypothesis_statuses", nonempty=True)
        for index, status_raw in enumerate(statuses):
            status = self.require_dict(status_raw, f"artifacts.ART-201.hypothesis_statuses[{index}]")
            self.require_fields(status, f"artifacts.ART-201.hypothesis_statuses[{index}]", ("hypothesis_id", "status"))
            if status.get("status") not in HYPOTHESIS_STATUSES:
                self.error(f"artifacts.ART-201.hypothesis_statuses[{index}].status is invalid")
        self.require_list(art.get("limitations"), "artifacts.ART-201.limitations")
        self.require_list(art.get("routes"), "artifacts.ART-201.routes")

    def validate(self) -> tuple[list[str], list[str]]:
        if self.package.get("atom") != "063":
            self.error("atom must equal 063")
        if self.package.get("version") != "0.2":
            self.error("version must equal 0.2")
        status = self.package.get("status")
        if status not in STATUSES:
            self.error(f"status must be one of: {', '.join(sorted(STATUSES))}")

        gates = self.require_dict(self.package.get("human_gates"), "human_gates")
        gate_statuses = {name: self.check_gate(gates, name) for name in GATE_NAMES}
        artifacts = self.require_dict(self.package.get("artifacts"), "artifacts")

        needs_198 = status not in {"qualifying"}
        needs_design_approval = status in {
            "planning", "draft_pending_human_launch", "field_execution", "data_frozen",
            "diagnosing", "blocked_integrity", "analyzing",
            "draft_pending_human_interpretation", "complete",
        }
        needs_launch_approval = status in {
            "field_execution", "data_frozen", "diagnosing", "blocked_integrity",
            "analyzing", "draft_pending_human_interpretation", "complete",
        }
        needs_018 = status in {
            "data_frozen", "diagnosing", "blocked_integrity", "analyzing",
            "draft_pending_human_interpretation", "complete",
        }
        needs_199 = status in {
            "diagnosing", "blocked_integrity", "analyzing",
            "draft_pending_human_interpretation", "complete",
        }
        needs_200 = status in {"analyzing", "draft_pending_human_interpretation", "complete"}
        needs_201 = status in {"draft_pending_human_interpretation", "complete"}

        art198 = artifacts.get("ART-198")
        art018 = artifacts.get("ART-018")
        art199 = artifacts.get("ART-199")
        art200 = artifacts.get("ART-200")
        art201 = artifacts.get("ART-201")

        if needs_198 and not isinstance(art198, dict):
            self.error(f"status {status} requires artifacts.ART-198")
        if isinstance(art198, dict):
            self.check_art198(art198)
        if needs_018 and not isinstance(art018, dict):
            self.error(f"status {status} requires artifacts.ART-018")
        if isinstance(art018, dict):
            self.check_art018(art018)
        if needs_199 and not isinstance(art199, dict):
            self.error(f"status {status} requires artifacts.ART-199")
        if isinstance(art199, dict):
            self.check_art199(art199)
        if needs_200 and not isinstance(art200, dict):
            self.error(f"status {status} requires artifacts.ART-200")
        if isinstance(art200, dict):
            self.check_art200(art200)
        if needs_201 and not isinstance(art201, dict):
            self.error(f"status {status} requires artifacts.ART-201")
        if isinstance(art201, dict):
            self.check_art201(art201)

        if needs_design_approval and gate_statuses.get("design") != "approved":
            self.error(f"status {status} requires an approved design gate")
        if needs_launch_approval and gate_statuses.get("launch") != "approved":
            self.error(f"status {status} requires an approved launch gate")
        if status in {"analyzing", "draft_pending_human_interpretation", "complete"} and gate_statuses.get("field_confirmation") != "approved":
            self.error(f"status {status} requires approved field_confirmation")
        if status == "complete" and gate_statuses.get("interpretation") != "approved":
            self.error("complete status requires approved interpretation")

        causal = art199.get("causal_interpretation") if isinstance(art199, dict) else None
        if status == "blocked_integrity" and causal != "blocked":
            self.error("blocked_integrity status requires ART-199.causal_interpretation=blocked")
        if status in {"analyzing", "draft_pending_human_interpretation", "complete"} and causal == "blocked":
            self.error(f"status {status} is incompatible with blocked causal interpretation")

        if isinstance(art198, dict) and isinstance(art018, dict):
            approved = self.parse_time(art198.get("approved_at"), "artifacts.ART-198.approved_at")
            first_exposure = self.parse_time(art018.get("first_exposure_at"), "artifacts.ART-018.first_exposure_at")
            if approved and first_exposure:
                try:
                    if approved > first_exposure:
                        self.error("ART-198 approval occurred after first exposure")
                except TypeError:
                    self.warn("ART-198.approved_at and ART-018.first_exposure_at use incompatible timezone forms")

        if not isinstance(self.package.get("routes", []), list):
            self.error("routes must be an array")
        return self.errors, self.warnings


def valid_complete_package() -> dict[str, Any]:
    gate = {"status": "approved", "approved_by": "human-owner", "approved_at": "2026-01-01T09:00:00Z"}
    return {
        "atom": "063",
        "version": "0.2",
        "status": "complete",
        "human_gates": {name: copy.deepcopy(gate) for name in GATE_NAMES},
        "artifacts": {
            "ART-198": {
                "experiment_id": "EXP-1", "design_version": "1", "decision_question": "Ship variant?",
                "hypothesis_ids": ["H-1"], "population": "eligible units",
                "control": {"id": "C", "version": "1"}, "variants": [{"id": "T", "version": "1"}],
                "randomization_unit": "unit", "analysis_unit": "unit",
                "assignment": {"method": "random", "planned_proportions": {"C": 0.5, "T": 0.5}, "algorithm_version": "1"},
                "exposure_rule": "first eligible exposure", "estimand": "difference in means",
                "metrics": {"primary": ["M-1"], "guardrails": ["G-1"]},
                "practical_threshold": {"metric_id": "M-1", "value": 1, "unit": "pp", "approved_by": "human-owner"},
                "error_control": {"alpha": 0.05, "power": 0.8, "sidedness": "two"},
                "sample_size_plan": {"method": "documented", "total": 1000},
                "stopping_rule": {"mode": "fixed", "total": 1000},
                "multiplicity_plan": "one primary", "missingness_plan": "report by arm",
                "interference_plan": "none expected; monitor", "human_owner": "human-owner",
                "approved_at": "2026-01-01T09:00:00Z",
            },
            "ART-018": {
                "experiment_id": "EXP-1", "dataset_version": "1", "role": "исходный снимок",
                "randomization_unit": "unit", "analysis_unit": "unit", "raw_export_ref": "store://raw/1",
                "checksum": "sha256:test", "frozen_at": "2026-01-10T00:00:00Z",
                "first_exposure_at": "2026-01-02T00:00:00Z", "data_fields": ["unit", "variant", "outcome"],
                "transformations": [],
            },
            "ART-199": {
                "integrity_version": "1", "design_version": "1", "dataset_version": "1",
                "checks": [{"name": "allocation", "status": "pass", "severity": "none", "evidence_ref": "diag://1"}],
                "causal_interpretation": "allowed",
            },
            "ART-200": {
                "analysis_version": "1", "design_version": "1", "dataset_version": "1", "integrity_version": "1",
                "analysis_population": "assigned units", "estimand": "difference in means", "method": "pre-specified",
                "effect_estimate": {"value": 1.5, "unit": "pp"},
                "uncertainty_interval": {"level": 0.95, "lower": 0.2, "upper": 2.8},
                "practical_threshold_comparison": "interval crosses threshold",
                "code_ref": "code://analysis/1", "environment": "python",
                "hypothesis_results": [{"hypothesis_id": "H-1", "status": "поддерживается", "reason": "effect above zero"}],
                "exploratory_analyses": [],
            },
            "ART-201": {
                "result_version": "1", "summary": "qualified effect", "integrity_decision": "allowed",
                "metric_results": [{"metric_id": "M-1", "effect": 1.5}],
                "hypothesis_statuses": [{"hypothesis_id": "H-1", "status": "поддерживается"}],
                "human_field_record": "confirmed", "limitations": ["local population"], "routes": ["067"],
            },
        },
        "routes": ["067"],
    }


def self_test() -> int:
    package = valid_complete_package()
    errors, _ = Validator(package).validate()
    if errors:
        print(json.dumps({"self_test": "failed", "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    broken = copy.deepcopy(package)
    broken["atom"] = "062"
    broken["artifacts"]["ART-199"]["causal_interpretation"] = "blocked"
    errors, _ = Validator(broken).validate()
    if len(errors) < 2:
        print(json.dumps({"self_test": "failed", "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"self_test": "passed", "detected_errors": len(errors)}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not args.package:
        parser.error("package path is required unless --self-test is used")
    try:
        data = json.loads(Path(args.package).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)], "warnings": []}, ensure_ascii=False, indent=2))
        return 1
    if not isinstance(data, dict):
        print(json.dumps({"valid": False, "errors": ["root must be an object"], "warnings": []}, ensure_ascii=False, indent=2))
        return 1
    errors, warnings = Validator(data).validate()
    print(json.dumps({"valid": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
