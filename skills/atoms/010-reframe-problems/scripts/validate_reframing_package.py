#!/usr/bin/env python3
"""Validate a machine-readable ATOM-010 reframing package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_inputs",
    "diagnosing_frame",
    "generating_alternatives",
    "comparing_frames",
    "pending_human_approval",
    "reentry_required",
    "complete",
    "blocked",
}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
ALLOWED_CHECK_RESULTS = {"passed", "failed", "pending", "not_applicable"}
ALLOWED_FRAME_STATUSES = {
    "original",
    "candidate",
    "working",
    "additional_lens",
    "deferred",
    "rejected",
}
REQUIRED_CHECKPOINTS = {
    "sensitive_semantic_shifts",
    "working_frame_selection",
    "material_change_assessment",
    "final_sufficiency",
}
EXECUTION_FLAGS = {
    "external_research_performed",
    "solution_generation_performed",
    "success_metrics_defined",
    "constraints_formalized",
    "causal_claims_proven",
    "original_statement_overwritten",
}
REQUIRED_QUALITY_CHECKS = {
    "provenance",
    "material_difference",
    "evidence_separation",
    "hidden_solution",
    "perspectives_and_rights",
    "comparison_transparency",
    "human_approval",
    "reentry",
    "atom_boundary",
}
FRAME_LIST_FIELDS = {
    "value_focus",
    "implicit_explanations_and_means",
    "changed_elements",
    "inherited_fact_refs",
    "new_hypotheses",
    "assumptions",
    "unknowns",
    "stakeholder_refs",
    "makes_visible",
    "may_hide_or_exclude",
    "research_questions",
    "downstream_effects",
    "risk_and_sensitivity",
}
COMPARISON_FIELDS = {
    "evidence_compatibility",
    "assumption_load",
    "perspectives_and_rights",
    "boundary_integrity",
    "researchability",
    "generative_value",
    "hidden_solution_risk",
    "causal_error_vulnerability",
    "downstream_effects",
    "strengths",
    "weaknesses",
}
DOWNSTREAM_KEYS = {
    "atom_011",
    "atom_012",
    "atom_013",
    "atom_014",
    "atom_015",
    "atom_016",
    "research_017_028",
    "analysis_029_plus",
}
HANDOFF_LIST_FIELDS = {
    "approved_working_frame_refs",
    "parallel_or_competing_frame_refs",
    "rejected_frame_refs",
    "stakeholder_disagreements",
    "assumption_changes",
    "material_changes",
    "reentry_atoms",
    "explicit_non_actions",
    "limitations",
    "version_log",
}
FORBIDDEN_SCORE_KEYS = {"total_score", "overall_score", "weighted_score", "rank"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def is_nonempty_text(value: Any) -> bool:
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
    if not is_nonempty_text(value):
        report.error(f"{path}.{key} must be a non-empty string")
        return ""
    return value.strip()


def validate_string_list(value: Any, path: str, report: Report, nonempty: bool = False) -> list[str]:
    if not isinstance(value, list):
        report.error(f"{path} must be an array")
        return []
    clean: list[str] = []
    for index, item in enumerate(value):
        if not is_nonempty_text(item):
            report.error(f"{path}[{index}] must be a non-empty string")
        else:
            clean.append(item.strip())
    if nonempty and not clean:
        report.error(f"{path} must contain at least one item")
    return clean


def validate_prefix(value: str, prefix: str, path: str, report: Report) -> None:
    if value and not value.upper().startswith(prefix.upper()):
        report.error(f"{path} must start with {prefix}")


def validate_context(data: dict[str, Any], report: Report) -> dict[str, Any]:
    context = require_mapping(data, "context", "$", report)
    for key in (
        "purpose",
        "owner",
        "as_of",
        "scope",
        "original_statement",
        "original_statement_version",
    ):
        require_text(context, key, "$.context", report)
    validate_string_list(context.get("source_refs"), "$.context.source_refs", report, True)
    return context


def validate_inputs(data: dict[str, Any], report: Report) -> None:
    inputs = require_mapping(data, "inputs", "$", report)
    for key in ("decomposition_package_ref", "stakeholder_package_ref"):
        value = inputs.get(key)
        if value is not None and not is_nonempty_text(value):
            report.error(f"$.inputs.{key} must be null or a non-empty string")
    validate_string_list(inputs.get("equivalent_context_refs"), "$.inputs.equivalent_context_refs", report)
    validate_string_list(inputs.get("evidence_refs"), "$.inputs.evidence_refs", report, True)


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    for key in REQUIRED_CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")

    if status in {"complete", "reentry_required"}:
        for key in ("working_frame_selection", "material_change_assessment", "final_sufficiency"):
            if checkpoints.get(key) != "approved":
                report.error(f"{status} package requires $.human_checkpoints.{key}=approved")
        if checkpoints.get("sensitive_semantic_shifts") not in {"approved", "not_applicable"}:
            report.error(
                f"{status} package requires sensitive_semantic_shifts approved or not_applicable"
            )


def validate_execution_flags(data: dict[str, Any], report: Report) -> None:
    flags = require_mapping(data, "execution_flags", "$", report)
    for key in EXECUTION_FLAGS:
        value = flags.get(key)
        if not isinstance(value, bool):
            report.error(f"$.execution_flags.{key} must be a boolean")
        elif value:
            report.error(f"ATOM-010 boundary requires $.execution_flags.{key}=false")


def validate_frame_registry(
    data: dict[str, Any], context: dict[str, Any], status: str, report: Report
) -> tuple[set[str], list[str]]:
    registry = require_mapping(data, "frame_registry", "$", report)
    artifact_id = require_text(registry, "artifact_id", "$.frame_registry", report)
    validate_prefix(artifact_id, "АРТ-111", "$.frame_registry.artifact_id", report)
    require_text(registry, "version", "$.frame_registry", report)
    no_alternative = registry.get("no_material_alternative_found")
    if not isinstance(no_alternative, bool):
        report.error("$.frame_registry.no_material_alternative_found must be a boolean")
        no_alternative = False
    tested_axes = validate_string_list(
        registry.get("tested_shift_axes"), "$.frame_registry.tested_shift_axes", report
    )
    frames = require_list(registry, "frames", "$.frame_registry", report)
    require_list(registry, "change_log", "$.frame_registry", report)

    ids: set[str] = set()
    original_ids: list[str] = []
    materially_changed_ids: list[str] = []
    for index, frame in enumerate(frames):
        path = f"$.frame_registry.frames[{index}]"
        if not isinstance(frame, dict):
            report.error(f"{path} must be an object")
            continue
        frame_id = require_text(frame, "id", path, report)
        if frame_id in ids:
            report.error(f"duplicate frame id: {frame_id}")
        ids.add(frame_id)

        frame_status = frame.get("status")
        if frame_status not in ALLOWED_FRAME_STATUSES:
            report.error(f"{path}.status must be one of {sorted(ALLOWED_FRAME_STATUSES)}")
        statement = require_text(frame, "statement", path, report)
        for key in (
            "perspective",
            "focal_state",
            "change_direction",
            "system_level_and_boundary",
            "time_horizon",
            "agency_locus",
            "provenance",
        ):
            require_text(frame, key, path, report)
        for key in FRAME_LIST_FIELDS:
            validate_string_list(frame.get(key), f"{path}.{key}", report)
        review = frame.get("human_review_status")
        if review not in ALLOWED_APPROVALS:
            report.error(f"{path}.human_review_status must be one of {sorted(ALLOWED_APPROVALS)}")

        original_ref = frame.get("original_frame_ref")
        if original_ref is not None and not is_nonempty_text(original_ref):
            report.error(f"{path}.original_frame_ref must be null or a non-empty string")

        changed = frame.get("changed_elements") if isinstance(frame.get("changed_elements"), list) else []
        if frame_status == "original":
            original_ids.append(frame_id)
            if statement and statement != context.get("original_statement"):
                report.error(f"{path}.statement must preserve $.context.original_statement literally")
            if changed:
                report.error(f"{path}.changed_elements must be empty for original frame")
        else:
            if not is_nonempty_text(original_ref):
                report.error(f"{path}.original_frame_ref is required for non-original frame")
            if changed:
                materially_changed_ids.append(frame_id)

    advanced = status in {
        "comparing_frames",
        "pending_human_approval",
        "reentry_required",
        "complete",
    }
    if advanced and len(original_ids) != 1:
        report.error("advanced package requires exactly one original frame")
    if no_alternative:
        if not tested_axes:
            report.error("no_material_alternative_found=true requires tested_shift_axes")
        if materially_changed_ids:
            report.error("no_material_alternative_found conflicts with materially changed frames")
    elif advanced and not materially_changed_ids:
        report.error("advanced package requires a materially changed frame or no_material_alternative_found=true")
    return ids, original_ids


def has_forbidden_score_keys(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key in FORBIDDEN_SCORE_KEYS:
                found.add(key)
            found.update(has_forbidden_score_keys(child))
    elif isinstance(value, list):
        for child in value:
            found.update(has_forbidden_score_keys(child))
    return found


def validate_comparison(
    data: dict[str, Any], frame_ids: set[str], status: str, report: Report
) -> None:
    comparison = require_mapping(data, "comparison", "$", report)
    artifact_id = require_text(comparison, "artifact_id", "$.comparison", report)
    validate_prefix(artifact_id, "АРТ-112", "$.comparison.artifact_id", report)
    require_text(comparison, "version", "$.comparison", report)
    assessments = require_list(comparison, "assessments", "$.comparison", report)
    require_list(comparison, "decision_log", "$.comparison", report)
    scoring_model = comparison.get("scoring_model")

    assessed: set[str] = set()
    for index, assessment in enumerate(assessments):
        path = f"$.comparison.assessments[{index}]"
        if not isinstance(assessment, dict):
            report.error(f"{path} must be an object")
            continue
        frame_ref = require_text(assessment, "frame_ref", path, report)
        if frame_ref and frame_ref not in frame_ids:
            report.error(f"{path}.frame_ref references unknown frame: {frame_ref}")
        if frame_ref in assessed:
            report.error(f"duplicate comparison assessment for frame: {frame_ref}")
        assessed.add(frame_ref)
        for key in COMPARISON_FIELDS:
            if key not in assessment or assessment.get(key) in (None, "", [], {}):
                report.error(f"{path}.{key} must be present and non-empty")

    if scoring_model is None:
        forbidden = has_forbidden_score_keys(assessments)
        if forbidden:
            report.error(f"comparison contains forbidden ungoverned score keys: {sorted(forbidden)}")
    elif not isinstance(scoring_model, dict):
        report.error("$.comparison.scoring_model must be null or an object")
    else:
        for key in ("owner", "criteria_definitions", "weights", "sensitivity_analysis", "limitation"):
            if scoring_model.get(key) in (None, "", [], {}):
                report.error(f"$.comparison.scoring_model.{key} is required")
        report.warn("numeric scoring model present: verify explicit human authorization and necessity")

    if status in {"pending_human_approval", "reentry_required", "complete"} and not assessments:
        registry = data.get("frame_registry", {})
        if not registry.get("no_material_alternative_found"):
            report.error(f"{status} package requires comparison assessments")


def validate_handoff(
    data: dict[str, Any], frame_ids: set[str], original_ids: list[str], status: str, report: Report
) -> None:
    handoff = require_mapping(data, "handoff", "$", report)
    artifact_id = require_text(handoff, "artifact_id", "$.handoff", report)
    validate_prefix(artifact_id, "АРТ-113", "$.handoff.artifact_id", report)
    for key in ("version", "registry_ref", "comparison_ref"):
        require_text(handoff, key, "$.handoff", report)
    for key in HANDOFF_LIST_FIELDS:
        validate_string_list(handoff.get(key), f"$.handoff.{key}", report)
    if not isinstance(handoff.get("reentry_required"), bool):
        report.error("$.handoff.reentry_required must be a boolean")
    if not isinstance(handoff.get("reentry_reason"), str):
        report.error("$.handoff.reentry_reason must be a string")

    approved_refs = handoff.get("approved_working_frame_refs")
    if isinstance(approved_refs, list):
        for frame_ref in approved_refs:
            if frame_ref not in frame_ids:
                report.error(f"$.handoff.approved_working_frame_refs contains unknown frame: {frame_ref}")
    if status in {"complete", "reentry_required"}:
        if not approved_refs:
            report.error(f"{status} package requires at least one approved working frame")
        require_text(handoff, "decision_rationale", "$.handoff", report)

    reentry_atoms = handoff.get("reentry_atoms") if isinstance(handoff.get("reentry_atoms"), list) else []
    invalid_reentry = sorted(set(reentry_atoms) - {"008", "009"})
    if invalid_reentry:
        report.error(f"$.handoff.reentry_atoms contains unsupported atoms: {invalid_reentry}")
    if status == "reentry_required":
        if handoff.get("reentry_required") is not True:
            report.error("reentry_required status requires $.handoff.reentry_required=true")
        if not reentry_atoms:
            report.error("reentry_required status requires atom 008 and/or 009")
        if not is_nonempty_text(handoff.get("reentry_reason")):
            report.error("reentry_required status requires $.handoff.reentry_reason")
    if status == "complete" and handoff.get("reentry_required") is not False:
        report.error("complete status requires $.handoff.reentry_required=false")

    downstream = require_mapping(handoff, "downstream", "$.handoff", report)
    for key in DOWNSTREAM_KEYS:
        validate_string_list(downstream.get(key), f"$.handoff.downstream.{key}", report)

    approval = require_mapping(handoff, "human_approval", "$.handoff", report)
    if approval.get("status") not in ALLOWED_APPROVALS:
        report.error(f"$.handoff.human_approval.status must be one of {sorted(ALLOWED_APPROVALS)}")
    actor = approval.get("actor_or_role")
    if not isinstance(actor, str):
        report.error("$.handoff.human_approval.actor_or_role must be a string")
    date = approval.get("date")
    if date is not None and not is_nonempty_text(date):
        report.error("$.handoff.human_approval.date must be null or a non-empty string")
    if status in {"complete", "reentry_required"}:
        if approval.get("status") != "approved":
            report.error(f"{status} package requires approved human_approval")
        if not is_nonempty_text(actor) or not is_nonempty_text(date):
            report.error(f"{status} package requires human actor_or_role and date")
        explicit_non_actions = handoff.get("explicit_non_actions")
        if not isinstance(explicit_non_actions, list) or not explicit_non_actions:
            report.error(f"{status} package requires explicit_non_actions")

    if original_ids and not frame_ids.issuperset(original_ids):
        report.error("internal frame reference inconsistency")


def validate_quality(data: dict[str, Any], status: str, report: Report) -> None:
    quality = require_mapping(data, "quality_checks", "$", report)
    for key in REQUIRED_QUALITY_CHECKS:
        value = quality.get(key)
        if value not in ALLOWED_CHECK_RESULTS:
            report.error(f"$.quality_checks.{key} must be one of {sorted(ALLOWED_CHECK_RESULTS)}")
        if status in {"complete", "reentry_required"} and value not in {"passed", "not_applicable"}:
            report.error(f"{status} package requires passed or not_applicable quality check: {key}")
    if status == "reentry_required" and quality.get("reentry") != "passed":
        report.error("reentry_required package requires $.quality_checks.reentry=passed")


def validate_package(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$ must be a JSON object")
        return report
    if data.get("atom_id") != "010":
        report.error("$.atom_id must equal '010'")
    require_text(data, "reframing_id", "$", report)
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = "blocked"

    context = validate_context(data, report)
    validate_inputs(data, report)
    validate_checkpoints(data, status, report)
    validate_execution_flags(data, report)
    frame_ids, original_ids = validate_frame_registry(data, context, status, report)
    validate_comparison(data, frame_ids, status, report)
    validate_handoff(data, frame_ids, original_ids, status, report)
    validate_quality(data, status, report)
    require_list(data, "limitations", "$", report)
    require_list(data, "sources", "$", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to reframing package JSON")
    args = parser.parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        return 2

    report = validate_package(data)
    for message in report.errors:
        print(f"ERROR: {message}")
    for message in report.warnings:
        print(f"WARNING: {message}")
    print(f"SUMMARY: errors={len(report.errors)} warnings={len(report.warnings)}")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
