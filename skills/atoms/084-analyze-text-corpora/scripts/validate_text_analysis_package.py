#!/usr/bin/env python3
"""Validate the machine-readable ATOM-084 text-analysis package."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any


MODES = {
    "lexical",
    "dictionary",
    "latent_topic",
    "contextual_embeddings",
    "semantic_similarity",
    "semantic_retrieval",
    "clustering",
    "supervised_classification",
    "llm_annotation",
    "llm_extraction",
    "validated_feature_export",
    "audit",
}
CONTROLLED_MODES = {
    "supervised_classification",
    "llm_annotation",
    "llm_extraction",
}
LLM_MODES = {"llm_annotation", "llm_extraction"}
SEMANTIC_REVIEW_MODES = {
    "latent_topic",
    "contextual_embeddings",
    "semantic_similarity",
    "semantic_retrieval",
    "clustering",
    "llm_annotation",
    "llm_extraction",
}
PACKAGE_STATUSES = {"complete", "complete_with_limitations", "blocked"}
CLAIM_CLASSES = {"descriptive", "exploratory", "predictive"}
STABILITY_STATUSES = {"stable", "sensitive", "unstable", "not_checked"}
HUMAN_STATUSES = {"pending", "reviewed", "approved", "rejected", "not_applicable"}
CHECK_STATUSES = {"pass", "warning", "fail", "not_applicable", "unknown"}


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


def finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def validate_art_100(
    value: Any, status: str, report: Report
) -> tuple[set[str], bool, dict[str, Any]]:
    spec = require_mapping(value, "art_100", report)
    require_nonempty(
        spec,
        [
            "spec_id",
            "version",
            "research_task_ref",
            "question",
            "intended_use",
            "allowed_claim_class",
            "text_unit",
            "languages",
            "corpus_boundary",
            "rights",
            "analysis_modes",
            "preprocessing_plan",
            "representation_plan",
            "validation_plan",
            "sensitivity_plan",
            "environment",
        ],
        "art_100",
        report,
    )

    claim_class = spec.get("allowed_claim_class")
    if claim_class not in CLAIM_CLASSES:
        report.error(f"art_100.allowed_claim_class: unsupported value {claim_class!r}")

    languages = require_list(spec.get("languages"), "art_100.languages", report)
    if not languages or any(not nonempty(item) for item in languages):
        report.error("art_100.languages: include at least one non-empty language")

    boundary = require_mapping(spec.get("corpus_boundary"), "art_100.corpus_boundary", report)
    require_present(
        boundary,
        ["period", "inclusion_rules", "exclusion_rules", "metadata_fields"],
        "art_100.corpus_boundary",
        report,
    )
    for field in ["inclusion_rules", "exclusion_rules", "metadata_fields"]:
        require_list(boundary.get(field), f"art_100.corpus_boundary.{field}", report)

    rights = require_mapping(spec.get("rights"), "art_100.rights", report)
    require_present(
        rights,
        ["processing_allowed", "external_transfer_allowed", "environment"],
        "art_100.rights",
        report,
    )
    if status != "blocked" and rights.get("processing_allowed") is not True:
        report.error("art_100.rights.processing_allowed: must be true before analysis")
    if status == "blocked" and rights.get("processing_allowed") not in {True, False, None}:
        report.error("art_100.rights.processing_allowed: expected boolean or null")
    if not isinstance(rights.get("external_transfer_allowed"), bool):
        report.error("art_100.rights.external_transfer_allowed: expected boolean")
    require_nonempty(rights, ["environment"], "art_100.rights", report)

    modes_raw = require_list(spec.get("analysis_modes"), "art_100.analysis_modes", report)
    modes = {str(mode) for mode in modes_raw}
    if not modes:
        report.error("art_100.analysis_modes: include at least one mode")
    for mode in modes:
        if mode not in MODES:
            report.error(f"art_100.analysis_modes: unsupported mode {mode!r}")

    require_list(spec.get("preprocessing_plan"), "art_100.preprocessing_plan", report)
    require_list(spec.get("representation_plan"), "art_100.representation_plan", report)
    sensitivity = require_list(spec.get("sensitivity_plan"), "art_100.sensitivity_plan", report)
    if not sensitivity and status != "blocked":
        report.warn("art_100.sensitivity_plan: empty; explain why sensitivity is not applicable")

    validation = require_mapping(spec.get("validation_plan"), "art_100.validation_plan", report)
    require_present(
        validation,
        [
            "human_reference_id",
            "benchmark_ref",
            "split_strategy",
            "leakage_controls",
            "metrics",
            "baseline",
            "machine_labels_ground_truth",
        ],
        "art_100.validation_plan",
        report,
    )
    leakage = require_list(
        validation.get("leakage_controls"),
        "art_100.validation_plan.leakage_controls",
        report,
    )
    metrics = require_list(validation.get("metrics"), "art_100.validation_plan.metrics", report)
    controlled = bool(modes & CONTROLLED_MODES)
    if controlled and status != "blocked":
        if not (
            nonempty(validation.get("human_reference_id"))
            or nonempty(validation.get("benchmark_ref"))
        ):
            report.error(
                "art_100.validation_plan: controlled modes require a human reference or task-specific benchmark"
            )
        if not metrics:
            report.error("art_100.validation_plan.metrics: required for controlled modes")
        if validation.get("machine_labels_ground_truth") is not False:
            report.error(
                "art_100.validation_plan.machine_labels_ground_truth: must be false"
            )
    if "supervised_classification" in modes and status != "blocked":
        if validation.get("split_strategy") in {None, "", "not_applicable"}:
            report.error(
                "art_100.validation_plan.split_strategy: required for supervised classification"
            )
        if not leakage:
            report.error(
                "art_100.validation_plan.leakage_controls: required for supervised classification"
            )

    return modes, bool(rights.get("external_transfer_allowed")), validation


def validate_art_101(value: Any, status: str, report: Report) -> tuple[set[str], bool]:
    manifest = require_mapping(value, "art_101", report)
    require_nonempty(
        manifest,
        ["manifest_id", "version", "corpus_version", "source_snapshot_hash"],
        "art_101",
        report,
    )
    records = require_list(manifest.get("records"), "art_101.records", report)
    if not records and status != "blocked":
        report.error("art_101.records: non-blocked package requires corpus records")

    unit_ids: set[str] = set()
    all_transferable = True
    for index, item in enumerate(records):
        path = f"art_101.records[{index}]"
        record = require_mapping(item, path, report)
        require_present(
            record,
            [
                "unit_id",
                "source_ref",
                "source_version",
                "unit_ref",
                "language",
                "date_context",
                "metadata",
                "included",
                "exclusion_reason",
                "sensitivity",
                "external_transfer_allowed",
                "content_hash",
            ],
            path,
            report,
        )
        require_nonempty(
            record,
            ["unit_id", "source_ref", "source_version", "unit_ref", "language", "sensitivity"],
            path,
            report,
        )
        unit_id = str(record.get("unit_id", ""))
        if unit_id:
            if unit_id in unit_ids:
                report.error(f"{path}.unit_id: duplicate {unit_id!r}")
            unit_ids.add(unit_id)
        require_mapping(record.get("metadata"), f"{path}.metadata", report)
        if not isinstance(record.get("included"), bool):
            report.error(f"{path}.included: expected boolean")
        if record.get("included") is True and not nonempty(record.get("content_hash")):
            report.error(f"{path}.content_hash: required for included records")
        if record.get("included") is False and not nonempty(record.get("exclusion_reason")):
            report.error(f"{path}.exclusion_reason: required for excluded records")
        if not isinstance(record.get("external_transfer_allowed"), bool):
            report.error(f"{path}.external_transfer_allowed: expected boolean")
        if record.get("included") is True and record.get("external_transfer_allowed") is not True:
            all_transferable = False

    return unit_ids, all_transferable


def validate_art_102(
    value: Any,
    status: str,
    modes: set[str],
    rights_external: bool,
    all_records_transferable: bool,
    report: Report,
) -> tuple[set[str], bool]:
    registry = require_mapping(value, "art_102", report)
    require_nonempty(registry, ["registry_id", "version"], "art_102", report)
    steps = require_list(registry.get("steps"), "art_102.steps", report)
    if not steps and status != "blocked":
        report.error("art_102.steps: non-blocked package requires transformation steps")

    step_ids: set[str] = set()
    used_external_transfer = False
    found_llm_step = False
    for index, item in enumerate(steps):
        path = f"art_102.steps[{index}]"
        step = require_mapping(item, path, report)
        require_present(
            step,
            [
                "step_id",
                "step_version",
                "input_ref",
                "operation",
                "parameters",
                "representation_type",
                "tool_or_model",
                "tool_or_model_version",
                "tokenizer_or_dictionary",
                "output_ref",
                "environment",
                "external_transfer",
                "external_transfer_policy",
                "code_ref",
            ],
            path,
            report,
        )
        require_nonempty(
            step,
            [
                "step_id",
                "step_version",
                "input_ref",
                "operation",
                "representation_type",
                "tool_or_model",
                "tool_or_model_version",
                "output_ref",
                "environment",
                "code_ref",
            ],
            path,
            report,
        )
        step_id = str(step.get("step_id", ""))
        if step_id:
            if step_id in step_ids:
                report.error(f"{path}.step_id: duplicate {step_id!r}")
            step_ids.add(step_id)
        require_mapping(step.get("parameters"), f"{path}.parameters", report)
        if not isinstance(step.get("external_transfer"), bool):
            report.error(f"{path}.external_transfer: expected boolean")
        if step.get("external_transfer") is True:
            used_external_transfer = True
            if not rights_external:
                report.error(f"{path}: external transfer conflicts with ART-100 rights")
            if not all_records_transferable:
                report.error(f"{path}: at least one included record prohibits external transfer")
            if not nonempty(step.get("external_transfer_policy")):
                report.error(f"{path}.external_transfer_policy: required for external transfer")

        signature = " ".join(
            str(step.get(field, "")).lower()
            for field in ["operation", "representation_type", "tool_or_model"]
        )
        is_llm = "llm" in signature or "language model" in signature
        if is_llm:
            found_llm_step = True
            require_nonempty(
                step,
                [
                    "provider",
                    "tool_or_model",
                    "tool_or_model_version",
                    "prompt_or_instruction",
                    "output_schema",
                    "external_transfer_policy",
                ],
                path,
                report,
            )
            require_mapping(step.get("parameters"), f"{path}.parameters", report)
            require_mapping(step.get("output_schema"), f"{path}.output_schema", report)

    if modes & LLM_MODES and not found_llm_step and status != "blocked":
        report.error("art_102.steps: LLM mode requires a fully versioned LLM step")
    return step_ids, used_external_transfer


def validate_art_103(
    value: Any,
    status: str,
    modes: set[str],
    validation_plan: dict[str, Any],
    report: Report,
) -> set[str]:
    registry = require_mapping(value, "art_103", report)
    require_nonempty(registry, ["registry_id", "version"], "art_103", report)
    results = require_list(registry.get("results"), "art_103.results", report)
    if not results and status != "blocked":
        report.error("art_103.results: non-blocked package requires results")

    result_ids: set[str] = set()
    for index, item in enumerate(results):
        path = f"art_103.results[{index}]"
        result = require_mapping(item, path, report)
        require_present(
            result,
            [
                "result_id",
                "mode",
                "model_ref",
                "unit_or_group",
                "object",
                "value",
                "metric_or_quality",
                "preprocessing_version",
                "check_examples",
                "human_interpretation_status",
                "stability_status",
                "error_analysis",
                "limitations",
            ],
            path,
            report,
        )
        require_nonempty(
            result,
            [
                "result_id",
                "mode",
                "unit_or_group",
                "object",
                "preprocessing_version",
                "human_interpretation_status",
                "stability_status",
            ],
            path,
            report,
        )
        result_id = str(result.get("result_id", ""))
        if result_id:
            if result_id in result_ids:
                report.error(f"{path}.result_id: duplicate {result_id!r}")
            result_ids.add(result_id)
        mode = result.get("mode")
        if mode not in MODES:
            report.error(f"{path}.mode: unsupported mode {mode!r}")
        elif mode not in modes:
            report.error(f"{path}.mode: not declared in art_100.analysis_modes")
        metric = result.get("metric_or_quality")
        if not isinstance(metric, (dict, list, int, float, str)) and metric is not None:
            report.error(f"{path}.metric_or_quality: unsupported type")
        if isinstance(metric, (int, float)) and not finite_number(metric):
            report.error(f"{path}.metric_or_quality: expected finite number")
        for field in ["check_examples", "error_analysis", "limitations"]:
            require_list(result.get(field), f"{path}.{field}", report)
        human_status = result.get("human_interpretation_status")
        if human_status not in HUMAN_STATUSES:
            report.error(f"{path}.human_interpretation_status: unsupported value {human_status!r}")
        if (
            status == "complete"
            and mode in SEMANTIC_REVIEW_MODES
            and human_status not in {"reviewed", "approved"}
        ):
            report.error(f"{path}: completed semantic result requires human review")
        stability = result.get("stability_status")
        if stability not in STABILITY_STATUSES:
            report.error(f"{path}.stability_status: unsupported value {stability!r}")

        if mode in LLM_MODES:
            ref_validation = require_mapping(
                result.get("reference_validation"),
                f"{path}.reference_validation",
                report,
            )
            require_present(
                ref_validation,
                ["human_reference_id", "benchmark_ref", "metrics", "errors"],
                f"{path}.reference_validation",
                report,
            )
            if not (
                nonempty(ref_validation.get("human_reference_id"))
                or nonempty(ref_validation.get("benchmark_ref"))
            ):
                report.error(f"{path}.reference_validation: independent reference required")
            if not require_list(
                ref_validation.get("metrics"),
                f"{path}.reference_validation.metrics",
                report,
            ):
                report.error(f"{path}.reference_validation.metrics: required")
            require_list(
                ref_validation.get("errors"),
                f"{path}.reference_validation.errors",
                report,
            )

    return result_ids


def validate_art_104(
    value: Any,
    status: str,
    controlled: bool,
    external_transfer_used: bool,
    report: Report,
) -> None:
    package = require_mapping(value, "art_104", report)
    require_nonempty(package, ["package_id", "version"], "art_104", report)
    require_present(
        package,
        [
            "code_and_environment",
            "validation_summary",
            "interpretations",
            "negative_or_unstable_results",
            "limitations",
            "privacy_and_transfer",
            "human_decisions",
            "routes",
        ],
        "art_104",
        report,
    )
    for field in [
        "code_and_environment",
        "interpretations",
        "negative_or_unstable_results",
        "limitations",
        "privacy_and_transfer",
        "human_decisions",
        "routes",
    ]:
        require_list(package.get(field), f"art_104.{field}", report)

    if status != "blocked" and not package.get("code_and_environment"):
        report.error("art_104.code_and_environment: required for non-blocked package")
    if status == "blocked" and not package.get("limitations"):
        report.error("art_104.limitations: blocked package requires blocking reason")
    if status == "blocked" and not package.get("routes"):
        report.error("art_104.routes: blocked package requires next route")
    if not package.get("negative_or_unstable_results"):
        report.warn(
            "art_104.negative_or_unstable_results: empty; confirm that negative and unstable results were retained"
        )

    summary = require_mapping(
        package.get("validation_summary"), "art_104.validation_summary", report
    )
    require_present(
        summary,
        [
            "status",
            "metrics",
            "benchmark_ref",
            "leakage_status",
            "sensitivity_summary",
            "human_validation_status",
        ],
        "art_104.validation_summary",
        report,
    )
    if summary.get("status") not in CHECK_STATUSES:
        report.error(
            f"art_104.validation_summary.status: unsupported value {summary.get('status')!r}"
        )
    if summary.get("leakage_status") not in CHECK_STATUSES:
        report.error(
            "art_104.validation_summary.leakage_status: unsupported value"
        )
    require_list(summary.get("metrics"), "art_104.validation_summary.metrics", report)
    if controlled and status != "blocked":
        if summary.get("leakage_status") != "pass":
            report.error("art_104.validation_summary.leakage_status: controlled mode must pass")
        if summary.get("human_validation_status") not in {"reviewed", "approved"}:
            report.error(
                "art_104.validation_summary.human_validation_status: controlled mode requires human validation"
            )
        if not nonempty(summary.get("benchmark_ref")):
            report.error("art_104.validation_summary.benchmark_ref: required for controlled mode")
    if external_transfer_used and not package.get("privacy_and_transfer"):
        report.error("art_104.privacy_and_transfer: document external transfer")


def validate_package(data: Any) -> Report:
    report = Report()
    root = require_mapping(data, "$", report)
    require_present(
        root,
        ["atom", "atom_version", "status", "art_100", "art_101", "art_102", "art_103", "art_104"],
        "$",
        report,
    )
    if root.get("atom") != "084":
        report.error("$.atom: expected '084'")
    if root.get("atom_version") != "0.3":
        report.error("$.atom_version: expected '0.3'")
    status = str(root.get("status", ""))
    if status not in PACKAGE_STATUSES:
        report.error(f"$.status: unsupported value {status!r}")

    modes, rights_external, validation_plan = validate_art_100(
        root.get("art_100"), status, report
    )
    _, all_records_transferable = validate_art_101(root.get("art_101"), status, report)
    _, external_transfer_used = validate_art_102(
        root.get("art_102"),
        status,
        modes,
        rights_external,
        all_records_transferable,
        report,
    )
    validate_art_103(root.get("art_103"), status, modes, validation_plan, report)
    validate_art_104(
        root.get("art_104"),
        status,
        bool(modes & CONTROLLED_MODES),
        external_transfer_used,
        report,
    )
    return report


def valid_fixture() -> dict[str, Any]:
    return {
        "atom": "084",
        "atom_version": "0.3",
        "status": "complete",
        "art_100": {
            "spec_id": "ART-100-demo",
            "version": "1.0",
            "research_task_ref": "ART-001-demo",
            "question": "Classify support requests",
            "intended_use": "Routing audit",
            "allowed_claim_class": "predictive",
            "text_unit": "message",
            "languages": ["ru"],
            "corpus_boundary": {
                "period": "2026-Q2",
                "inclusion_rules": ["resolved requests"],
                "exclusion_rules": ["spam"],
                "metadata_fields": ["author_group"],
            },
            "rights": {
                "processing_allowed": True,
                "external_transfer_allowed": False,
                "environment": "approved-local",
            },
            "analysis_modes": ["supervised_classification"],
            "preprocessing_plan": ["model-compatible tokenizer"],
            "representation_plan": ["tfidf"],
            "validation_plan": {
                "human_reference_id": "gold-v1",
                "benchmark_ref": "holdout-v1",
                "split_strategy": "grouped_by_author",
                "leakage_controls": ["author groups kept together"],
                "metrics": ["macro_f1"],
                "baseline": "majority-class",
                "machine_labels_ground_truth": False,
            },
            "sensitivity_plan": ["tokenizer variant"],
            "environment": "python-3.11",
        },
        "art_101": {
            "manifest_id": "ART-101-demo",
            "version": "1.0",
            "corpus_version": "corpus-v1",
            "source_snapshot_hash": "sha256:corpus",
            "records": [
                {
                    "unit_id": "u1",
                    "source_ref": "source-1",
                    "source_version": "1",
                    "unit_ref": "row-1",
                    "language": "ru",
                    "date_context": "2026-04-01",
                    "metadata": {"author_group": "a1"},
                    "included": True,
                    "exclusion_reason": None,
                    "sensitivity": "internal",
                    "external_transfer_allowed": False,
                    "content_hash": "sha256:u1",
                }
            ],
        },
        "art_102": {
            "registry_id": "ART-102-demo",
            "version": "1.0",
            "steps": [
                {
                    "step_id": "s1",
                    "step_version": "1.0",
                    "input_ref": "ART-101-demo",
                    "operation": "tfidf classification",
                    "parameters": {"ngram": [1, 2]},
                    "representation_type": "tfidf",
                    "tool_or_model": "logistic-regression",
                    "tool_or_model_version": "1",
                    "tokenizer_or_dictionary": "tokenizer-v1",
                    "output_ref": "features-v1",
                    "environment": "python-3.11",
                    "external_transfer": False,
                    "external_transfer_policy": "local-only",
                    "code_ref": "analysis.py@sha256:demo",
                }
            ],
        },
        "art_103": {
            "registry_id": "ART-103-demo",
            "version": "1.0",
            "results": [
                {
                    "result_id": "r1",
                    "mode": "supervised_classification",
                    "model_ref": "logistic-regression@1",
                    "unit_or_group": "holdout-v1",
                    "object": "request_class",
                    "value": {"macro_f1": 0.81},
                    "metric_or_quality": {"macro_f1": 0.81},
                    "preprocessing_version": "s1@1.0",
                    "check_examples": ["u1"],
                    "human_interpretation_status": "approved",
                    "stability_status": "stable",
                    "error_analysis": ["minor class confusion"],
                    "limitations": ["single product"],
                }
            ],
        },
        "art_104": {
            "package_id": "ART-104-demo",
            "version": "1.0",
            "code_and_environment": ["analysis.py@sha256:demo", "python-3.11"],
            "validation_summary": {
                "status": "pass",
                "metrics": [{"macro_f1": 0.81}],
                "benchmark_ref": "holdout-v1",
                "leakage_status": "pass",
                "sensitivity_summary": "stable",
                "human_validation_status": "approved",
            },
            "interpretations": ["Suitable for routing audit"],
            "negative_or_unstable_results": ["minor class confusion"],
            "limitations": ["single product"],
            "privacy_and_transfer": ["local-only"],
            "human_decisions": ["label scheme approved"],
            "routes": ["080"],
        },
    }


def run_self_test() -> int:
    valid = validate_package(valid_fixture())
    if valid.errors:
        print("SELF-TEST FAIL: valid fixture rejected")
        for error in valid.errors:
            print(f"ERROR: {error}")
        return 1

    invalid = valid_fixture()
    invalid["art_102"]["steps"][0]["external_transfer"] = True
    invalid_report = validate_package(invalid)
    if not any("external transfer" in error for error in invalid_report.errors):
        print("SELF-TEST FAIL: transfer-rights violation was not detected")
        return 1

    missing_reference = valid_fixture()
    missing_reference["art_100"]["validation_plan"]["human_reference_id"] = None
    missing_reference["art_100"]["validation_plan"]["benchmark_ref"] = None
    reference_report = validate_package(missing_reference)
    if not any("human reference" in error for error in reference_report.errors):
        print("SELF-TEST FAIL: missing controlled-mode reference was not detected")
        return 1

    blocked = valid_fixture()
    blocked["status"] = "blocked"
    blocked["art_100"]["rights"]["processing_allowed"] = False
    blocked_report = validate_package(blocked)
    if blocked_report.errors:
        print("SELF-TEST FAIL: methodologically documented blocked package was rejected")
        for error in blocked_report.errors:
            print(f"ERROR: {error}")
        return 1

    print("SELF-TEST PASS")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "--self-test":
        return run_self_test()
    if len(argv) != 2:
        print(f"Usage: {Path(argv[0]).name} PACKAGE.json | --self-test", file=sys.stderr)
        return 2

    path = Path(argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2

    report = validate_package(data)
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")
    if report.errors:
        print(f"FAIL: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
