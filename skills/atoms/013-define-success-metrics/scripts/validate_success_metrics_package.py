#!/usr/bin/env python3
"""Validate an ATOM-013 success-metrics JSON package (ART-120..123)."""

from __future__ import annotations

import argparse
import copy
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


STATUSES = {
    "qualifying",
    "designing_contract",
    "specifying_measurement",
    "data_gap",
    "pending_human_approval",
    "blocked_inputs",
    "conflict_escalation",
    "reentry_required",
    "causal_validation_required",
    "not_applicable",
    "blocked",
    "complete",
}
MODES = {"standard", "review_existing_metrics", "pb001_disrupt"}
APPROVALS = {"pending", "approved", "approved_with_changes", "rejected", "not_required"}
APPROVED = {"approved", "approved_with_changes"}
RECORD_TYPES = {"success_criterion", "metric"}
METRIC_ROLES = {"primary", "diagnostic", "guardrail"}
MEASUREMENT_TYPES = {"direct", "proxy", "qualitative_protocol"}
DIRECTIONS = {"increase", "decrease", "maintain", "target_range", "contextual"}
BASELINE_STATUSES = {"measured", "not_measured", "not_applicable"}
TARGET_STATUSES = {"approved", "pending", "not_set"}
TARGET_KINDS = {"absolute", "relative", "range", "directional", "threshold", "none"}
COVERAGE_TYPES = {"direct", "partial", "proxy", "not_covered"}
GAP_STATUSES = {"open", "planned", "in_progress", "resolved", "accepted"}
HANDOFF_STATUSES = {"proposed", "ready", "sent", "blocked"}
ROUTABLE_ATOMS = {
    *{str(i).zfill(3) for i in range(9, 70)},
    *{str(i).zfill(3) for i in range(77, 89)},
    "human_owner",
    "data_owner",
    "legal_owner",
    "security_owner",
}


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def is_mapping(value: Any) -> bool:
    return isinstance(value, dict)


def require_mapping(parent: dict[str, Any], key: str, path: str, report: Report) -> dict[str, Any]:
    value = parent.get(key)
    if not is_mapping(value):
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
    if not isinstance(value, str) or not value.strip():
        report.error(f"{path}.{key} must be a non-empty string")
        return ""
    return value.strip()


def validate_string_list(
    value: Any,
    path: str,
    report: Report,
    *,
    allow_empty: bool = True,
) -> list[str]:
    if not isinstance(value, list):
        report.error(f"{path} must be an array")
        return []
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            report.error(f"{path}[{index}] must be a non-empty string")
        else:
            result.append(item.strip())
    if not allow_empty and not result:
        report.error(f"{path} must not be empty")
    return result


def validate_artifact_id(value: str, expected: str, path: str, report: Report) -> None:
    if value != expected and not value.startswith(expected + "-") and not value.startswith(expected + "@"):
        report.error(f"{path} must be {expected} or a versioned identifier starting with {expected}")


def normalize_atom(value: Any) -> str:
    text = str(value).strip()
    return text.zfill(3) if text.isdigit() else text


def validate_approval(
    value: Any,
    path: str,
    report: Report,
    *,
    strict: bool = False,
) -> str:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return ""
    status = value.get("status")
    if status not in APPROVALS:
        report.error(f"{path}.status must be one of {sorted(APPROVALS)}")
        return ""
    if status not in {"pending", "not_required"}:
        require_text(value, "approver", path, report)
        require_text(value, "role", path, report)
        require_text(value, "date", path, report)
        require_text(value, "rationale", path, report)
        validate_string_list(value.get("changes"), f"{path}.changes", report)
    if strict and status not in APPROVED:
        report.error(f"{path}.status must record human approval")
    return str(status)


def validate_execution_context(
    value: Any,
    status: str,
    report: Report,
) -> tuple[set[str], set[str], set[str]]:
    path = "$.execution_context"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), set(), set()

    require_text(value, "purpose", path, report)
    require_text(value, "supported_decision", path, report)
    require_text(value, "owner", path, report)

    frame = require_mapping(value, "frame", path, report)
    frame_id = require_text(frame, "id", f"{path}.frame", report)
    frame_version = require_text(frame, "version", f"{path}.frame", report)
    frame_status = frame.get("approval_status")
    if frame_status not in APPROVALS:
        report.error(f"{path}.frame.approval_status must be one of {sorted(APPROVALS)}")
    if frame_status in APPROVED:
        require_text(frame, "approved_by", f"{path}.frame", report)
        require_text(frame, "approval_date", f"{path}.frame", report)
    if status == "complete" and frame_status not in APPROVED:
        report.error(f"{path}.frame must be human-approved for status complete")

    outcomes = require_list(value, "desired_outcomes", path, report)
    outcome_ids: set[str] = set()
    for index, item in enumerate(outcomes):
        item_path = f"{path}.desired_outcomes[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        outcome_id = require_text(item, "id", item_path, report)
        require_text(item, "statement", item_path, report)
        validate_string_list(item.get("source_refs"), f"{item_path}.source_refs", report, allow_empty=False)
        require_text(item, "status", item_path, report)
        if outcome_id in outcome_ids:
            report.error(f"duplicate desired outcome id: {outcome_id}")
        if outcome_id:
            outcome_ids.add(outcome_id)
    if status == "complete" and not outcome_ids:
        report.error(f"{path}.desired_outcomes must not be empty for status complete")

    input_artifacts = set(
        validate_string_list(value.get("input_artifacts"), f"{path}.input_artifacts", report)
    )
    data_sources = require_list(value, "data_sources", path, report)
    data_source_ids: set[str] = set()
    for index, item in enumerate(data_sources):
        item_path = f"{path}.data_sources[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        source_id = require_text(item, "id", item_path, report)
        require_text(item, "version", item_path, report)
        require_text(item, "kind", item_path, report)
        require_text(item, "owner", item_path, report)
        require_text(item, "locator", item_path, report)
        require_text(item, "access_status", item_path, report)
        if source_id in data_source_ids:
            report.error(f"duplicate data source id: {source_id}")
        if source_id:
            data_source_ids.add(source_id)

    frame_refs = {frame_id, f"{frame_id}@{frame_version}"} if frame_id else set()
    return outcome_ids, input_artifacts | frame_refs, data_source_ids


def validate_baseline(
    value: Any,
    path: str,
    report: Report,
) -> str:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return ""
    status = value.get("status")
    if status not in BASELINE_STATUSES:
        report.error(f"{path}.status must be one of {sorted(BASELINE_STATUSES)}")
        return ""
    require_text(value, "note", path, report)
    if status == "measured":
        if value.get("value") is None or value.get("value") == "":
            report.error(f"{path}.value is required for measured baseline")
        require_text(value, "unit", path, report)
        require_text(value, "source_ref", path, report)
        require_text(value, "period", path, report)
    elif status == "not_measured" and value.get("value") not in {None, ""}:
        report.error(f"{path}.value must be empty when baseline is not_measured")
    return str(status)


def validate_target(
    value: Any,
    path: str,
    status: str,
    report: Report,
) -> str:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return ""
    target_status = value.get("status")
    if target_status not in TARGET_STATUSES:
        report.error(f"{path}.status must be one of {sorted(TARGET_STATUSES)}")
        target_status = ""
    kind = value.get("kind")
    if kind not in TARGET_KINDS:
        report.error(f"{path}.kind must be one of {sorted(TARGET_KINDS)}")
    require_text(value, "basis", path, report)
    require_text(value, "owner", path, report)
    require_text(value, "effective_period", path, report)
    if target_status == "approved" and value.get("value") is None:
        report.error(f"{path}.value is required for an approved target")
    if target_status == "not_set" and kind not in {"none", "directional"}:
        report.warn(f"{path}.kind is usually none or directional when target is not_set")
    validate_approval(
        value.get("human_approval"),
        f"{path}.human_approval",
        report,
        strict=(status == "complete"),
    )
    if status == "complete" and target_status == "pending":
        report.error(f"{path}.status cannot remain pending for status complete")
    return str(target_status)


def validate_art_120(
    value: Any,
    status: str,
    outcome_ids: set[str],
    report: Report,
) -> dict[str, Any]:
    path = "$.art_120"
    result: dict[str, Any] = {
        "criteria": {},
        "metrics": {},
        "criterion_metric_refs": {},
        "metric_criterion_refs": {},
        "not_measured": set(),
        "proxy": set(),
        "incentive": set(),
        "approved_targets": set(),
        "required_segments": set(),
    }
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return result
    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-120", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "frame_ref", path, report)
    records = require_list(value, "records", path, report)
    if status == "complete" and not records:
        report.error(f"{path}.records must not be empty for status complete")

    seen: set[str] = set()
    raw_records: dict[str, tuple[dict[str, Any], str]] = {}
    for index, item in enumerate(records):
        item_path = f"{path}.records[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        record_id = require_text(item, "id", item_path, report)
        require_text(item, "version", item_path, report)
        record_type = item.get("record_type")
        if record_type not in RECORD_TYPES:
            report.error(f"{item_path}.record_type must be one of {sorted(RECORD_TYPES)}")
            record_type = ""
        outcome_ref = require_text(item, "desired_outcome_ref", item_path, report)
        if outcome_ref and outcome_ref not in outcome_ids:
            report.error(f"{item_path}.desired_outcome_ref references unknown outcome {outcome_ref}")
        require_text(item, "construct", item_path, report)
        require_text(item, "status", item_path, report)
        validate_string_list(item.get("stakeholder_refs"), f"{item_path}.stakeholder_refs", report)
        validate_string_list(item.get("job_refs"), f"{item_path}.job_refs", report)
        validate_string_list(item.get("condition_refs"), f"{item_path}.condition_refs", report)
        if record_id in seen:
            report.error(f"duplicate ART-120 record id: {record_id}")
        if record_id:
            seen.add(record_id)
            raw_records[record_id] = (item, item_path)
        if record_type == "success_criterion" and record_id:
            result["criteria"][record_id] = item
        elif record_type == "metric" and record_id:
            result["metrics"][record_id] = item

    for record_id, (item, item_path) in raw_records.items():
        record_type = item.get("record_type")
        if record_type == "success_criterion":
            require_text(item, "statement", item_path, report)
            require_text(item, "interpretation", item_path, report)
            refs = validate_string_list(item.get("metric_refs"), f"{item_path}.metric_refs", report)
            result["criterion_metric_refs"][record_id] = set(refs)
            for ref in refs:
                if ref not in result["metrics"]:
                    report.error(f"{item_path}.metric_refs references unknown metric {ref}")
            validate_approval(
                item.get("human_approval"),
                f"{item_path}.human_approval",
                report,
                strict=(status == "complete"),
            )
            continue

        if record_type != "metric":
            continue
        require_text(item, "name", item_path, report)
        criterion_refs = validate_string_list(
            item.get("criterion_refs"), f"{item_path}.criterion_refs", report, allow_empty=False
        )
        result["metric_criterion_refs"][record_id] = set(criterion_refs)
        for ref in criterion_refs:
            if ref not in result["criteria"]:
                report.error(f"{item_path}.criterion_refs references unknown criterion {ref}")
        role = item.get("role")
        if role not in METRIC_ROLES:
            report.error(f"{item_path}.role must be one of {sorted(METRIC_ROLES)}")
        measurement_type = item.get("measurement_type")
        if measurement_type not in MEASUREMENT_TYPES:
            report.error(
                f"{item_path}.measurement_type must be one of {sorted(MEASUREMENT_TYPES)}"
            )
        if item.get("direction") not in DIRECTIONS:
            report.error(f"{item_path}.direction must be one of {sorted(DIRECTIONS)}")
        require_text(item, "unit", item_path, report)
        require_text(item, "population", item_path, report)
        segments = validate_string_list(item.get("segments"), f"{item_path}.segments", report)
        result["required_segments"].update(segments)
        require_text(item, "time_window", item_path, report)
        incentive_linked = item.get("incentive_linked")
        if not isinstance(incentive_linked, bool):
            report.error(f"{item_path}.incentive_linked must be a boolean")
        elif incentive_linked:
            result["incentive"].add(record_id)

        baseline_status = validate_baseline(item.get("baseline"), f"{item_path}.baseline", report)
        if baseline_status == "not_measured":
            result["not_measured"].add(record_id)
        target_status = validate_target(item.get("target"), f"{item_path}.target", status, report)
        if target_status == "approved":
            result["approved_targets"].add(record_id)

        decision_rule = require_mapping(item, "decision_rule", item_path, report)
        require_text(decision_rule, "condition", f"{item_path}.decision_rule", report)
        require_text(decision_rule, "action", f"{item_path}.decision_rule", report)
        require_text(decision_rule, "owner", f"{item_path}.decision_rule", report)
        require_text(
            decision_rule, "interpretation_limit", f"{item_path}.decision_rule", report
        )

        proxy_rationale = item.get("proxy_rationale")
        threats = validate_string_list(
            item.get("validity_threats"), f"{item_path}.validity_threats", report
        )
        validate_string_list(
            item.get("gaming_scenarios"), f"{item_path}.gaming_scenarios", report
        )
        validate_string_list(
            item.get("interpretation_limits"),
            f"{item_path}.interpretation_limits",
            report,
            allow_empty=False,
        )
        if measurement_type == "proxy":
            result["proxy"].add(record_id)
            if not isinstance(proxy_rationale, str) or not proxy_rationale.strip():
                report.error(f"{item_path}.proxy_rationale is required for a proxy metric")
            if not threats:
                report.error(f"{item_path}.validity_threats must not be empty for a proxy metric")

        strict_approval = status == "complete" and (
            role in {"primary", "guardrail"} or measurement_type == "proxy"
        )
        validate_approval(
            item.get("human_approval"),
            f"{item_path}.human_approval",
            report,
            strict=strict_approval,
        )

    for criterion_id, metric_refs in result["criterion_metric_refs"].items():
        for metric_ref in metric_refs:
            if criterion_id not in result["metric_criterion_refs"].get(metric_ref, set()):
                report.warn(
                    f"criterion {criterion_id} references metric {metric_ref}, but the metric does not link back"
                )
    return result


def validate_art_121(
    value: Any,
    status: str,
    metric_ids: set[str],
    data_source_ids: set[str],
    report: Report,
) -> tuple[dict[str, str], set[str]]:
    path = "$.art_121"
    spec_by_metric: dict[str, str] = {}
    spec_ids: set[str] = set()
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return spec_by_metric, spec_ids
    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-121", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "art_120_ref", path, report)
    specs = require_list(value, "specifications", path, report)

    for index, item in enumerate(specs):
        item_path = f"{path}.specifications[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        spec_id = require_text(item, "id", item_path, report)
        require_text(item, "version", item_path, report)
        metric_ref = require_text(item, "metric_ref", item_path, report)
        if metric_ref and metric_ref not in metric_ids:
            report.error(f"{item_path}.metric_ref references unknown metric {metric_ref}")
        if spec_id in spec_ids:
            report.error(f"duplicate ART-121 specification id: {spec_id}")
        if metric_ref in spec_by_metric:
            report.error(f"metric {metric_ref} has more than one ART-121 specification")
        if spec_id:
            spec_ids.add(spec_id)
        if metric_ref:
            spec_by_metric[metric_ref] = spec_id

        require_text(item, "operational_definition", item_path, report)
        source_ref = require_text(item, "source_ref", item_path, report)
        if source_ref not in data_source_ids and not source_ref.startswith("GAP-"):
            report.warn(f"{item_path}.source_ref is not listed in execution_context.data_sources")
        validate_string_list(item.get("fields"), f"{item_path}.fields", report)
        validate_string_list(item.get("keys"), f"{item_path}.keys", report)
        require_text(item, "observation_unit", item_path, report)
        require_text(item, "numerator", item_path, report)
        require_text(item, "denominator", item_path, report)
        require_text(item, "formula_or_protocol", item_path, report)
        require_text(item, "unit", item_path, report)
        validate_string_list(item.get("inclusion_rules"), f"{item_path}.inclusion_rules", report)
        validate_string_list(item.get("exclusion_rules"), f"{item_path}.exclusion_rules", report)
        require_text(item, "deduplication", item_path, report)
        require_text(item, "missing_values", item_path, report)

        temporal = require_mapping(item, "temporal_semantics", item_path, report)
        for key in ("event_time", "recording_time", "window", "lag", "periodicity"):
            require_text(temporal, key, f"{item_path}.temporal_semantics", report)
        require_text(item, "aggregation", item_path, report)
        validate_string_list(item.get("required_segments"), f"{item_path}.required_segments", report)
        validate_string_list(item.get("weights"), f"{item_path}.weights", report)
        validate_string_list(item.get("transformations"), f"{item_path}.transformations", report)
        require_text(item, "precision", item_path, report)
        validate_string_list(
            item.get("quality_checks"), f"{item_path}.quality_checks", report, allow_empty=False
        )
        require_text(item, "data_schema_version", item_path, report)
        require_text(item, "definition_owner", item_path, report)
        require_text(item, "effective_from", item_path, report)
        require_text(item, "effective_to", item_path, report)
        validate_string_list(item.get("change_log"), f"{item_path}.change_log", report)
        require_text(item, "code_ref", item_path, report)

    if status == "complete":
        missing_specs = metric_ids - set(spec_by_metric)
        for metric_id in sorted(missing_specs):
            report.error(f"metric {metric_id} has no ART-121 specification")
    return spec_by_metric, spec_ids


def validate_art_122(
    value: Any,
    status: str,
    outcome_ids: set[str],
    criterion_ids: set[str],
    metric_ids: set[str],
    report: Report,
) -> dict[str, Any]:
    path = "$.art_122"
    result: dict[str, Any] = {
        "covered_outcomes": set(),
        "not_covered_outcomes": set(),
        "gap_ids": set(),
        "gaps_by_metric": {},
        "gaming_metrics": set(),
        "tradeoff_ids": set(),
        "required_segments": set(),
    }
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return result
    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-122", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "art_120_ref", path, report)

    coverage_rows = require_list(value, "coverage_rows", path, report)
    for index, item in enumerate(coverage_rows):
        item_path = f"{path}.coverage_rows[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        require_text(item, "id", item_path, report)
        outcome_ref = require_text(item, "desired_outcome_ref", item_path, report)
        if outcome_ref not in outcome_ids:
            report.error(f"{item_path}.desired_outcome_ref references unknown outcome {outcome_ref}")
        criterion_refs = validate_string_list(
            item.get("criterion_refs"), f"{item_path}.criterion_refs", report
        )
        metric_refs = validate_string_list(item.get("metric_refs"), f"{item_path}.metric_refs", report)
        for ref in criterion_refs:
            if ref not in criterion_ids:
                report.error(f"{item_path}.criterion_refs references unknown criterion {ref}")
        for ref in metric_refs:
            if ref not in metric_ids:
                report.error(f"{item_path}.metric_refs references unknown metric {ref}")
        for key in ("stakeholder_ref", "job_ref", "condition_ref"):
            require_text(item, key, item_path, report)
        coverage_type = item.get("coverage_type")
        if coverage_type not in COVERAGE_TYPES:
            report.error(f"{item_path}.coverage_type must be one of {sorted(COVERAGE_TYPES)}")
        if outcome_ref:
            result["covered_outcomes"].add(outcome_ref)
            if coverage_type == "not_covered":
                result["not_covered_outcomes"].add(outcome_ref)
        hidden = item.get("hidden_by_aggregation")
        if not isinstance(hidden, bool):
            report.error(f"{item_path}.hidden_by_aggregation must be a boolean")
        segments = validate_string_list(item.get("required_segments"), f"{item_path}.required_segments", report)
        result["required_segments"].update(segments)
        validate_string_list(item.get("conflicts"), f"{item_path}.conflicts", report)
        gap_refs = validate_string_list(item.get("data_gap_refs"), f"{item_path}.data_gap_refs", report)
        require_text(item, "human_decision_ref", item_path, report)
        if coverage_type == "not_covered" and not gap_refs:
            report.error(f"{item_path}.data_gap_refs must not be empty for not_covered")

    tradeoffs = require_list(value, "tradeoffs", path, report)
    for index, item in enumerate(tradeoffs):
        item_path = f"{path}.tradeoffs[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        tradeoff_id = require_text(item, "id", item_path, report)
        refs = validate_string_list(
            item.get("metric_refs"), f"{item_path}.metric_refs", report, allow_empty=False
        )
        for ref in refs:
            if ref not in metric_ids:
                report.error(f"{item_path}.metric_refs references unknown metric {ref}")
        require_text(item, "description", item_path, report)
        validate_string_list(
            item.get("affected_parties"), f"{item_path}.affected_parties", report
        )
        require_text(item, "severity", item_path, report)
        validate_string_list(item.get("options"), f"{item_path}.options", report, allow_empty=False)
        validate_approval(
            item.get("human_decision"),
            f"{item_path}.human_decision",
            report,
            strict=(status == "complete"),
        )
        require_text(item, "residual_uncertainty", item_path, report)
        if tradeoff_id:
            result["tradeoff_ids"].add(tradeoff_id)

    gaming_tests = require_list(value, "gaming_tests", path, report)
    for index, item in enumerate(gaming_tests):
        item_path = f"{path}.gaming_tests[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        require_text(item, "id", item_path, report)
        metric_ref = require_text(item, "metric_ref", item_path, report)
        if metric_ref not in metric_ids:
            report.error(f"{item_path}.metric_ref references unknown metric {metric_ref}")
        if metric_ref:
            result["gaming_metrics"].add(metric_ref)
        require_text(item, "gaming_scenario", item_path, report)
        require_text(item, "what_can_worsen", item_path, report)
        detection_refs = validate_string_list(
            item.get("detection_metric_refs"), f"{item_path}.detection_metric_refs", report
        )
        for ref in detection_refs:
            if ref not in metric_ids:
                report.error(f"{item_path}.detection_metric_refs references unknown metric {ref}")
        require_text(item, "audit_rule", item_path, report)
        require_text(item, "residual_risk", item_path, report)
        require_text(item, "human_decision_ref", item_path, report)

    data_gaps = require_list(value, "data_gaps", path, report)
    for index, item in enumerate(data_gaps):
        item_path = f"{path}.data_gaps[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        gap_id = require_text(item, "id", item_path, report)
        metric_ref = require_text(item, "metric_ref", item_path, report)
        if metric_ref not in metric_ids:
            report.error(f"{item_path}.metric_ref references unknown metric {metric_ref}")
        require_text(item, "missing", item_path, report)
        require_text(item, "consequence", item_path, report)
        require_text(item, "required_evidence", item_path, report)
        route = require_text(item, "route_atom_or_owner", item_path, report)
        if route and normalize_atom(route) not in ROUTABLE_ATOMS:
            report.warn(f"{item_path}.route_atom_or_owner is not a known standard route")
        require_text(item, "owner", item_path, report)
        require_text(item, "due_or_trigger", item_path, report)
        gap_status = item.get("status")
        if gap_status not in GAP_STATUSES:
            report.error(f"{item_path}.status must be one of {sorted(GAP_STATUSES)}")
        if gap_id:
            if gap_id in result["gap_ids"]:
                report.error(f"duplicate data gap id: {gap_id}")
            result["gap_ids"].add(gap_id)
        if metric_ref:
            result["gaps_by_metric"].setdefault(metric_ref, set()).add(gap_id)

    if status == "complete":
        for outcome_id in sorted(outcome_ids - result["covered_outcomes"]):
            report.error(f"desired outcome {outcome_id} has no ART-122 coverage row")
    return result


def validate_art_123(
    value: Any,
    status: str,
    criterion_ids: set[str],
    metric_ids: set[str],
    spec_ids: set[str],
    proxy_ids: set[str],
    approved_target_ids: set[str],
    gap_ids: set[str],
    tradeoff_ids: set[str],
    report: Report,
) -> dict[str, set[str]]:
    path = "$.art_123"
    result = {
        "approved_criteria": set(),
        "approved_metrics": set(),
        "approved_targets": set(),
        "spec_refs": set(),
        "proxy_refs": set(),
        "gap_refs": set(),
        "tradeoff_refs": set(),
        "required_segments": set(),
    }
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return result
    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-123", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "frame_ref", path, report)
    require_text(value, "summary", path, report)

    mappings = [
        ("approved_criterion_refs", "approved_criteria", criterion_ids),
        ("approved_metric_refs", "approved_metrics", metric_ids),
        ("approved_target_metric_refs", "approved_targets", metric_ids),
        ("specification_refs", "spec_refs", spec_ids),
        ("tradeoff_refs", "tradeoff_refs", tradeoff_ids),
        ("proxy_metric_refs", "proxy_refs", proxy_ids),
        ("data_gap_refs", "gap_refs", gap_ids),
    ]
    for json_key, result_key, allowed in mappings:
        refs = set(validate_string_list(value.get(json_key), f"{path}.{json_key}", report))
        result[result_key] = refs
        for ref in refs - allowed:
            report.error(f"{path}.{json_key} references unknown id {ref}")

    result["required_segments"] = set(
        validate_string_list(value.get("required_segments"), f"{path}.required_segments", report)
    )
    require_text(value, "coverage_ref", path, report)
    validate_string_list(value.get("update_rules"), f"{path}.update_rules", report, allow_empty=False)
    require_text(value, "causal_disclaimer", path, report)
    validate_approval(
        value.get("human_approval"),
        f"{path}.human_approval",
        report,
        strict=(status == "complete"),
    )

    handoffs = require_list(value, "handoffs", path, report)
    for index, item in enumerate(handoffs):
        item_path = f"{path}.handoffs[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        route = require_text(item, "atom_or_owner", item_path, report)
        if route and normalize_atom(route) not in ROUTABLE_ATOMS:
            report.warn(f"{item_path}.atom_or_owner is not a known standard route")
        require_text(item, "purpose", item_path, report)
        validate_string_list(
            item.get("artifact_refs"), f"{item_path}.artifact_refs", report, allow_empty=False
        )
        require_text(item, "required_decision_or_evidence", item_path, report)
        handoff_status = item.get("status")
        if handoff_status not in HANDOFF_STATUSES:
            report.error(f"{item_path}.status must be one of {sorted(HANDOFF_STATUSES)}")

    if status == "complete":
        for criterion_id in sorted(criterion_ids - result["approved_criteria"]):
            report.error(f"criterion {criterion_id} is missing from ART-123 approved_criterion_refs")
        for metric_id in sorted(metric_ids - result["approved_metrics"]):
            report.error(f"metric {metric_id} is missing from ART-123 approved_metric_refs")
        for spec_id in sorted(spec_ids - result["spec_refs"]):
            report.error(f"specification {spec_id} is missing from ART-123 specification_refs")
        for proxy_id in sorted(proxy_ids - result["proxy_refs"]):
            report.error(f"proxy metric {proxy_id} is missing from ART-123 proxy_metric_refs")
        for target_id in sorted(approved_target_ids - result["approved_targets"]):
            report.error(
                f"metric {target_id} has an approved target but is absent from ART-123 approved_target_metric_refs"
            )
        for gap_id in sorted(gap_ids - result["gap_refs"]):
            report.error(f"data gap {gap_id} is missing from ART-123 data_gap_refs")
        for tradeoff_id in sorted(tradeoff_ids - result["tradeoff_refs"]):
            report.error(f"tradeoff {tradeoff_id} is missing from ART-123 tradeoff_refs")
    return result


def validate_package(data: Any) -> Report:
    report = Report()
    if not is_mapping(data):
        report.error("$ must be a JSON object")
        return report

    require_text(data, "schema_version", "$", report)
    if normalize_atom(data.get("atom")) != "013":
        report.error("$.atom must be 013")
    status = data.get("status")
    if status not in STATUSES:
        report.error(f"$.status must be one of {sorted(STATUSES)}")
        status = ""
    mode = data.get("mode")
    if mode not in MODES:
        report.error(f"$.mode must be one of {sorted(MODES)}")

    outcome_ids, _input_refs, data_source_ids = validate_execution_context(
        data.get("execution_context"), str(status), report
    )
    art_120 = validate_art_120(data.get("art_120"), str(status), outcome_ids, report)
    criterion_ids = set(art_120["criteria"])
    metric_ids = set(art_120["metrics"])
    spec_by_metric, spec_ids = validate_art_121(
        data.get("art_121"), str(status), metric_ids, data_source_ids, report
    )
    art_122 = validate_art_122(
        data.get("art_122"), str(status), outcome_ids, criterion_ids, metric_ids, report
    )
    art_123 = validate_art_123(
        data.get("art_123"),
        str(status),
        criterion_ids,
        metric_ids,
        spec_ids,
        set(art_120["proxy"]),
        set(art_120["approved_targets"]),
        set(art_122["gap_ids"]),
        set(art_122["tradeoff_ids"]),
        report,
    )

    if status == "complete":
        outcome_with_criterion = {
            item.get("desired_outcome_ref")
            for item in art_120["criteria"].values()
            if isinstance(item, dict)
        }
        for outcome_id in sorted(outcome_ids - outcome_with_criterion):
            report.error(f"desired outcome {outcome_id} has no success criterion")

        for criterion_id, metric_refs in art_120["criterion_metric_refs"].items():
            criterion = art_120["criteria"].get(criterion_id, {})
            outcome_ref = criterion.get("desired_outcome_ref")
            if not metric_refs and outcome_ref not in art_122["not_covered_outcomes"]:
                report.error(
                    f"criterion {criterion_id} has no metric and its outcome is not explicitly not_covered"
                )

        for metric_id in sorted(set(art_120["not_measured"])):
            if not art_122["gaps_by_metric"].get(metric_id):
                report.error(f"metric {metric_id} has not_measured baseline but no data gap")

        for metric_id in sorted(set(art_120["incentive"]) - set(art_122["gaming_metrics"])):
            report.error(f"incentive-linked metric {metric_id} has no gaming test")

        all_required_segments = set(art_120["required_segments"]) | set(
            art_122["required_segments"]
        )
        missing_segments = all_required_segments - art_123["required_segments"]
        for segment in sorted(missing_segments):
            report.error(f"required segment {segment} is missing from ART-123")

        for metric_id in sorted(metric_ids - set(spec_by_metric)):
            report.error(f"metric {metric_id} has no reproducible ART-121 specification")

    return report


def approval() -> dict[str, Any]:
    return {
        "status": "approved",
        "approver": "OWNER-1",
        "role": "Владелец решения",
        "date": "2026-08-26",
        "rationale": "Критерий и нормативная цель приняты для решения.",
        "changes": [],
    }


def valid_fixture() -> dict[str, Any]:
    return {
        "schema_version": "0.2",
        "atom": "013",
        "status": "complete",
        "mode": "standard",
        "execution_context": {
            "purpose": "Определить успех пилота до его проверки.",
            "supported_decision": "Продолжить, изменить или остановить пилот.",
            "owner": "OWNER-1",
            "frame": {
                "id": "FRAME-1",
                "version": "1.0",
                "approval_status": "approved",
                "approved_by": "OWNER-1",
                "approval_date": "2026-08-26",
            },
            "desired_outcomes": [
                {
                    "id": "OUT-1",
                    "statement": "Сократить усилие пользователя без роста критических ошибок.",
                    "source_refs": ["FRAME-1@1.0"],
                    "status": "approved",
                }
            ],
            "input_artifacts": ["АРТ-113"],
            "data_sources": [
                {
                    "id": "DS-1",
                    "version": "1.0",
                    "kind": "event_log",
                    "owner": "DATA-OWNER",
                    "locator": "warehouse.events",
                    "access_status": "available",
                }
            ],
        },
        "art_120": {
            "artifact_id": "АРТ-120",
            "version": "1.0",
            "frame_ref": "FRAME-1@1.0",
            "records": [
                {
                    "id": "CRIT-1",
                    "version": "1.0",
                    "record_type": "success_criterion",
                    "desired_outcome_ref": "OUT-1",
                    "construct": "усилие пользователя",
                    "status": "approved",
                    "stakeholder_refs": [],
                    "job_refs": [],
                    "condition_refs": [],
                    "statement": "Пользователь выполняет задачу быстрее без роста критических ошибок.",
                    "interpretation": "Снижение времени считается успехом только при прохождении защитной проверки.",
                    "metric_refs": ["MET-1"],
                    "human_approval": approval(),
                },
                {
                    "id": "MET-1",
                    "version": "1.0",
                    "record_type": "metric",
                    "desired_outcome_ref": "OUT-1",
                    "construct": "активное время выполнения задачи",
                    "status": "approved",
                    "stakeholder_refs": [],
                    "job_refs": [],
                    "condition_refs": [],
                    "name": "Медианное активное время",
                    "criterion_refs": ["CRIT-1"],
                    "role": "primary",
                    "measurement_type": "direct",
                    "direction": "decrease",
                    "unit": "seconds",
                    "population": "Завершённые пользовательские задачи пилота",
                    "segments": ["all_pilot_users"],
                    "time_window": "calendar_week",
                    "incentive_linked": True,
                    "baseline": {
                        "status": "measured",
                        "value": 600,
                        "unit": "seconds",
                        "source_ref": "DS-1",
                        "period": "2026-08-01/2026-08-14",
                        "note": "Предпилотное измерение по той же спецификации.",
                    },
                    "target": {
                        "status": "approved",
                        "kind": "relative",
                        "value": {"decrease_percent": 30},
                        "basis": "Экономика пилота и наблюдаемый baseline.",
                        "owner": "OWNER-1",
                        "effective_period": "pilot",
                        "human_approval": approval(),
                    },
                    "decision_rule": {
                        "condition": "Медиана снижена не менее чем на 30% и защитные проверки пройдены.",
                        "action": "Передать пилот на масштабирование.",
                        "owner": "OWNER-1",
                        "interpretation_limit": "Не считать изменение доказательством причинного эффекта без отдельного дизайна.",
                    },
                    "proxy_rationale": "not_applicable",
                    "validity_threats": ["Изменение состава задач между периодами."],
                    "gaming_scenarios": ["Исключать сложные задачи из учёта."],
                    "interpretation_limits": ["Сравнивать только сопоставимые версии процесса."],
                    "human_approval": approval(),
                },
            ],
        },
        "art_121": {
            "artifact_id": "АРТ-121",
            "version": "1.0",
            "art_120_ref": "АРТ-120@1.0",
            "specifications": [
                {
                    "id": "SPEC-1",
                    "version": "1.0",
                    "metric_ref": "MET-1",
                    "operational_definition": "Медиана суммы активных интервалов по завершённой задаче.",
                    "source_ref": "DS-1",
                    "fields": ["task_id", "active_seconds", "completed_at"],
                    "keys": ["task_id"],
                    "observation_unit": "completed_task",
                    "numerator": "not_applicable",
                    "denominator": "not_applicable",
                    "formula_or_protocol": "median(sum(active_seconds) by task_id)",
                    "unit": "seconds",
                    "inclusion_rules": ["Задача завершена в периоде."],
                    "exclusion_rules": ["Тестовые и отменённые задачи."],
                    "deduplication": "Одна запись на task_id после агрегации интервалов.",
                    "missing_values": "Задачи без завершения исключать и считать отдельно.",
                    "temporal_semantics": {
                        "event_time": "completed_at",
                        "recording_time": "event_ingested_at",
                        "window": "calendar_week",
                        "lag": "24h data maturity",
                        "periodicity": "weekly",
                    },
                    "aggregation": "median by week",
                    "required_segments": ["all_pilot_users"],
                    "weights": [],
                    "transformations": [],
                    "precision": "whole seconds",
                    "quality_checks": ["Не более 1% задач без active_seconds."],
                    "data_schema_version": "events-v1",
                    "definition_owner": "DATA-OWNER",
                    "effective_from": "2026-08-01",
                    "effective_to": "open",
                    "change_log": [],
                    "code_ref": "metrics/active_time.sql",
                }
            ],
        },
        "art_122": {
            "artifact_id": "АРТ-122",
            "version": "1.0",
            "art_120_ref": "АРТ-120@1.0",
            "coverage_rows": [
                {
                    "id": "COV-1",
                    "desired_outcome_ref": "OUT-1",
                    "criterion_refs": ["CRIT-1"],
                    "metric_refs": ["MET-1"],
                    "stakeholder_ref": "not_applicable",
                    "job_ref": "not_applicable",
                    "condition_ref": "not_applicable",
                    "coverage_type": "direct",
                    "hidden_by_aggregation": False,
                    "required_segments": ["all_pilot_users"],
                    "conflicts": [],
                    "data_gap_refs": [],
                    "human_decision_ref": "DEC-1",
                }
            ],
            "tradeoffs": [],
            "gaming_tests": [
                {
                    "id": "GAME-1",
                    "metric_ref": "MET-1",
                    "gaming_scenario": "Исключать сложные задачи из учёта.",
                    "what_can_worsen": "Покрытие реального потока задач.",
                    "detection_metric_refs": [],
                    "audit_rule": "Еженедельно сверять долю исключённых и незавершённых задач.",
                    "residual_risk": "Средний при изменении состава задач.",
                    "human_decision_ref": "DEC-1",
                }
            ],
            "data_gaps": [],
        },
        "art_123": {
            "artifact_id": "АРТ-123",
            "version": "1.0",
            "frame_ref": "FRAME-1@1.0",
            "summary": "Успех пилота измеряется снижением активного времени при прохождении защитных проверок.",
            "approved_criterion_refs": ["CRIT-1"],
            "approved_metric_refs": ["MET-1"],
            "approved_target_metric_refs": ["MET-1"],
            "specification_refs": ["SPEC-1"],
            "coverage_ref": "АРТ-122@1.0",
            "tradeoff_refs": [],
            "proxy_metric_refs": [],
            "required_segments": ["all_pilot_users"],
            "data_gap_refs": [],
            "update_rules": ["Версионировать изменение формулы, сегмента или цели."],
            "causal_disclaimer": "Изменение метрики не доказывает причинный эффект решения без отдельного дизайна.",
            "human_approval": approval(),
            "handoffs": [
                {
                    "atom_or_owner": "016",
                    "purpose": "Выбрать маршрут проверки пилота.",
                    "artifact_refs": ["АРТ-120@1.0", "АРТ-121@1.0", "АРТ-122@1.0", "АРТ-123@1.0"],
                    "required_decision_or_evidence": "Дизайн проверки и источник контрольного сравнения.",
                    "status": "ready",
                }
            ],
        },
    }


def run_self_test() -> int:
    valid = valid_fixture()
    valid_report = validate_package(valid)
    if valid_report.errors:
        print("SELF-TEST FAILED: valid fixture produced errors", file=sys.stderr)
        for error in valid_report.errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    invalid = copy.deepcopy(valid)
    del invalid["art_121"]["specifications"][0]["formula_or_protocol"]
    invalid["art_120"]["records"][1]["baseline"]["status"] = "not_measured"
    invalid["art_120"]["records"][1]["baseline"]["value"] = 600
    invalid["art_122"]["gaming_tests"] = []
    invalid_report = validate_package(invalid)
    if not invalid_report.errors:
        print("SELF-TEST FAILED: invalid fixture produced no errors", file=sys.stderr)
        return 1
    expected_fragments = [
        "formula_or_protocol",
        "value must be empty",
        "no data gap",
        "has no gaming test",
    ]
    missing = [
        fragment
        for fragment in expected_fragments
        if not any(fragment in error for error in invalid_report.errors)
    ]
    if missing:
        print(f"SELF-TEST FAILED: missing expected checks: {missing}", file=sys.stderr)
        return 1
    print("SELF-TEST PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate an ATOM-013 ART-120..123 JSON package."
    )
    parser.add_argument("path", nargs="?", type=Path, help="Path to package JSON")
    parser.add_argument("--self-test", action="store_true", help="Run built-in valid/invalid fixtures")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if args.path is None:
        parser.error("path is required unless --self-test is used")

    try:
        with args.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
        return 2

    report = validate_package(data)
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
