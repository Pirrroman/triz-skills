#!/usr/bin/env python3
"""Validate the structural contract of an ATOM-012 task-conditions JSON package."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_inputs",
    "extracting_conditions",
    "structuring_contract",
    "external_verification_required",
    "pending_human_approval",
    "conflict_escalation",
    "reentry_required",
    "not_applicable",
    "complete",
    "blocked",
}
ALLOWED_MODES = {"standard", "pb001_disrupt", "pb003_assessment"}
ALLOWED_TYPES = {
    "constraint",
    "assumption",
    "boundary_condition",
    "external_dependency",
    "fact",
    "preference",
    "risk",
    "unclear",
}
ALLOWED_RECORD_STATUSES = {
    "candidate",
    "approved",
    "supported",
    "disputed",
    "refuted",
    "retired",
    "unknown",
}
ALLOWED_APPROVALS = {
    "approved",
    "approved_with_changes",
    "pending",
    "rejected",
    "escalated",
    "not_required",
}
ALLOWED_BASIS_TYPES = {
    "law",
    "regulation",
    "contract",
    "mandate",
    "policy",
    "ethics",
    "safety",
    "physical",
    "technical",
    "resource",
    "organizational",
    "agreed_decision",
    "unknown",
}
ALLOWED_CHANGEABILITY = {
    "immutable_in_scope",
    "authorized_change",
    "negotiable",
    "unknown",
}
ALLOWED_KNOWLEDGE = {
    "confirmed",
    "working",
    "supported",
    "hypothesis",
    "disputed",
    "refuted",
    "unknown",
    "not_applicable",
}
ALLOWED_BOUNDARY_DIMENSIONS = {
    "performer",
    "stakeholders",
    "geography",
    "jurisdiction",
    "time",
    "lifecycle",
    "organization",
    "process",
    "technology",
    "channel",
    "data",
    "access",
    "system",
    "environment",
    "ethics",
    "safety",
    "legal_entity",
    "observation_scope",
    "other",
}
ALLOWED_RELATIONS = {
    "requires",
    "constrains",
    "assumes",
    "applicable_if",
    "excludes",
    "conflicts_with",
}
ALLOWED_SEVERITY = {"low", "medium", "high", "critical", "unknown"}
ALLOWED_COMPATIBILITY = {"compatible", "conflict", "unknown"}
ALLOWED_RESOLUTION = {"resolved", "reentry_required", "infeasible", "pending"}
ALLOWED_RETURN_ATOMS = {"008", "009", "010", "011"}
ALLOWED_VERIFICATION_ATOMS = {"014", *{str(i).zfill(3) for i in range(17, 29)}, "078", "080"}
DIRECT_DOWNSTREAM_ATOMS = {
    "013",
    "014",
    "015",
    "016",
    *{str(i).zfill(3) for i in range(41, 63)},
    "064",
    "067",
    "068",
    "069",
    "070",
    "085",
    "086",
    "087",
}
CONTEXT_DOWNSTREAM_ATOMS = {
    *{str(i).zfill(3) for i in range(17, 41)},
    *{str(i).zfill(3) for i in range(78, 85)},
}
REQUIRED_OUT_OF_SCOPE = {
    "metrics_013",
    "external_context_014",
    "solution_generation_015",
    "route_selection_016",
    "risk_management",
    "toc_optimization",
}
PB003_BOUNDARIES = {"legal_entity", "organization", "time", "observation_scope"}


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
    value: Any, path: str, report: Report, *, allow_empty: bool = True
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


def normalize_atom(value: Any) -> str:
    text = str(value).strip()
    return text.zfill(3) if text.isdigit() else text


def canonical_artifact(value: str) -> str:
    text = value.strip()
    if text.startswith("АРТ-") and len(text) >= 7 and text[4:7].isdigit():
        return text[:7]
    return text


def validate_artifact_id(value: str, expected: str, path: str, report: Report) -> None:
    if value != expected and not value.startswith(expected + "-") and not value.startswith(expected + "@"):
        report.error(f"{path} must be {expected} or a versioned identifier starting with {expected}")


def validate_human_approval(
    value: Any, path: str, report: Report, *, strict: bool = False
) -> str:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return ""
    status = value.get("status")
    if status not in ALLOWED_APPROVALS:
        report.error(f"{path}.status must be one of {sorted(ALLOWED_APPROVALS)}")
        return ""
    if status not in {"not_required", "pending"}:
        require_text(value, "approver", path, report)
        require_text(value, "role", path, report)
        require_text(value, "date", path, report)
    if strict and status not in {"approved", "approved_with_changes"}:
        report.error(f"{path}.status must record human approval")
    return str(status)


def validate_execution_context(
    value: Any, status: str, report: Report
) -> tuple[set[str], set[str]]:
    path = "$.execution_context"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), set()
    require_text(value, "purpose", path, report)
    require_text(value, "owner", path, report)

    frame = require_mapping(value, "frame", path, report)
    require_text(frame, "id", f"{path}.frame", report)
    require_text(frame, "version", f"{path}.frame", report)
    frame_status = frame.get("approval_status")
    if frame_status not in ALLOWED_APPROVALS:
        report.error(f"{path}.frame.approval_status must be one of {sorted(ALLOWED_APPROVALS)}")
    if status == "complete" and frame_status not in {"approved", "approved_with_changes"}:
        report.error(f"{path}.frame must be human-approved for status complete")
    if frame_status in {"approved", "approved_with_changes"}:
        require_text(frame, "approved_by", f"{path}.frame", report)
        require_text(frame, "approval_date", f"{path}.frame", report)

    input_artifacts = validate_string_list(
        value.get("input_artifacts"), f"{path}.input_artifacts", report
    )
    source_materials = require_list(value, "source_materials", path, report)
    source_ids: set[str] = set()
    for index, item in enumerate(source_materials):
        item_path = f"{path}.source_materials[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        source_id = require_text(item, "id", item_path, report)
        require_text(item, "version", item_path, report)
        require_text(item, "kind", item_path, report)
        require_text(item, "owner_or_issuer", item_path, report)
        require_text(item, "locator", item_path, report)
        require_text(item, "access_status", item_path, report)
        if source_id:
            source_ids.add(source_id)
    return set(input_artifacts), source_ids


def validate_condition(
    item: Any, index: int, status: str, report: Report
) -> tuple[str, str, bool, set[str], str]:
    path = f"$.art_117.conditions[{index}]"
    if not is_mapping(item):
        report.error(f"{path} must be an object")
        return "", "", False, set(), ""

    condition_id = require_text(item, "id", path, report)
    require_text(item, "version", path, report)
    condition_type = item.get("type")
    if condition_type not in ALLOWED_TYPES:
        report.error(f"{path}.type must be one of {sorted(ALLOWED_TYPES)}")
        condition_type = ""
    require_text(item, "subtype", path, report)
    require_text(item, "statement", path, report)
    require_text(item, "original_wording", path, report)

    record_status = item.get("record_status")
    if record_status not in ALLOWED_RECORD_STATUSES:
        report.error(f"{path}.record_status must be one of {sorted(ALLOWED_RECORD_STATUSES)}")
    critical = item.get("critical")
    if not isinstance(critical, bool):
        report.error(f"{path}.critical must be a boolean")
        critical = False

    validate_string_list(item.get("frame_refs"), f"{path}.frame_refs", report)
    validate_string_list(item.get("job_refs"), f"{path}.job_refs", report)
    source_refs = validate_string_list(
        item.get("source_refs"), f"{path}.source_refs", report, allow_empty=False
    )
    conflict_refs = set(
        validate_string_list(item.get("conflicts_with"), f"{path}.conflicts_with", report)
    )
    validate_string_list(item.get("tags"), f"{path}.tags", report)
    require_text(item, "scope", path, report)
    require_text(item, "review_trigger", path, report)
    approval_status = validate_human_approval(
        item.get("human_approval"),
        f"{path}.human_approval",
        report,
        strict=(status == "complete" and (critical or condition_type == "constraint")),
    )

    if status == "complete" and condition_type == "unclear":
        report.error(f"{path}.type cannot remain unclear for status complete")
    if status == "complete" and record_status in {"candidate", "unknown"} and condition_type == "constraint":
        report.error(f"{path} cannot be an unresolved constraint for status complete")

    if condition_type == "constraint":
        authority = require_mapping(item, "authority", path, report)
        require_text(authority, "source", f"{path}.authority", report)
        basis_type = authority.get("basis_type")
        if basis_type not in ALLOWED_BASIS_TYPES:
            report.error(f"{path}.authority.basis_type must be one of {sorted(ALLOWED_BASIS_TYPES)}")
        require_text(authority, "owner", f"{path}.authority", report)
        changeability = authority.get("changeability")
        if changeability not in ALLOWED_CHANGEABILITY:
            report.error(
                f"{path}.authority.changeability must be one of {sorted(ALLOWED_CHANGEABILITY)}"
            )
        require_text(authority, "change_consequence", f"{path}.authority", report)
        if status == "complete" and (basis_type == "unknown" or changeability == "unknown"):
            report.error(f"{path}.authority cannot remain unknown for status complete")

    elif condition_type == "assumption":
        assumption = require_mapping(item, "assumption", path, report)
        require_text(assumption, "basis", f"{path}.assumption", report)
        knowledge_status = assumption.get("knowledge_status")
        if knowledge_status not in ALLOWED_KNOWLEDGE:
            report.error(
                f"{path}.assumption.knowledge_status must be one of {sorted(ALLOWED_KNOWLEDGE)}"
            )
        depends_on = validate_string_list(
            assumption.get("depends_on"), f"{path}.assumption.depends_on", report
        )
        validate_string_list(
            assumption.get("falsifiers"),
            f"{path}.assumption.falsifiers",
            report,
            allow_empty=False,
        )
        route = require_mapping(assumption, "verification_route", f"{path}.assumption", report)
        require_text(route, "question", f"{path}.assumption.verification_route", report)
        require_text(route, "required_evidence", f"{path}.assumption.verification_route", report)
        require_text(route, "atom_or_owner", f"{path}.assumption.verification_route", report)
        require_text(route, "due_or_trigger", f"{path}.assumption.verification_route", report)
        require_text(assumption, "owner", f"{path}.assumption", report)
        require_text(assumption, "review_trigger", f"{path}.assumption", report)
        if critical and not depends_on:
            report.error(f"{path}.assumption.depends_on must not be empty for a critical assumption")

    elif condition_type == "boundary_condition":
        boundary = require_mapping(item, "boundary", path, report)
        dimension = boundary.get("dimension")
        if dimension not in ALLOWED_BOUNDARY_DIMENSIONS:
            report.error(
                f"{path}.boundary.dimension must be one of {sorted(ALLOWED_BOUNDARY_DIMENSIONS)}"
            )
        validate_string_list(
            boundary.get("included"), f"{path}.boundary.included", report, allow_empty=False
        )
        validate_string_list(
            boundary.get("excluded"), f"{path}.boundary.excluded", report, allow_empty=False
        )
        require_text(boundary, "rationale", f"{path}.boundary", report)
        validate_string_list(
            boundary.get("affected_parties"), f"{path}.boundary.affected_parties", report
        )
        validate_string_list(
            boundary.get("exclusion_risks"), f"{path}.boundary.exclusion_risks", report
        )
        require_text(boundary, "review_trigger", f"{path}.boundary", report)

    elif condition_type == "external_dependency":
        dependency = require_mapping(item, "dependency", path, report)
        require_text(dependency, "object", f"{path}.dependency", report)
        require_text(dependency, "controller", f"{path}.dependency", report)
        require_text(dependency, "availability_status", f"{path}.dependency", report)
        require_text(dependency, "interface_or_commitment", f"{path}.dependency", report)
        validate_string_list(
            dependency.get("linked_assumption_ids"),
            f"{path}.dependency.linked_assumption_ids",
            report,
        )
        require_text(dependency, "failure_consequence", f"{path}.dependency", report)

    elif condition_type == "fact" and not source_refs:
        report.error(f"{path}.source_refs must support a fact")
    elif condition_type == "preference":
        require_text(item, "preference_owner", path, report)
    elif condition_type == "risk":
        require_text(item, "risk_route", path, report)
    elif condition_type == "unclear":
        require_text(item, "clarification_question", path, report)

    return condition_id, str(condition_type), bool(critical), conflict_refs, approval_status


def validate_art_117(
    value: Any, status: str, report: Report
) -> tuple[dict[str, str], set[str], dict[str, str], set[str]]:
    path = "$.art_117"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return {}, set(), {}, set()
    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-117", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "frame_id", path, report)
    conditions = require_list(value, "conditions", path, report)
    if status == "complete" and not conditions:
        report.error(f"{path}.conditions must not be empty for status complete")

    type_by_id: dict[str, str] = {}
    critical_ids: set[str] = set()
    approval_by_id: dict[str, str] = {}
    conflict_refs_by_id: dict[str, set[str]] = {}
    for index, item in enumerate(conditions):
        condition_id, condition_type, critical, conflict_refs, approval_status = validate_condition(
            item, index, status, report
        )
        if not condition_id:
            continue
        if condition_id in type_by_id:
            report.error(f"duplicate condition id: {condition_id}")
        type_by_id[condition_id] = condition_type
        approval_by_id[condition_id] = approval_status
        conflict_refs_by_id[condition_id] = conflict_refs
        if critical:
            critical_ids.add(condition_id)

    for condition_id, conflict_refs in conflict_refs_by_id.items():
        for ref in conflict_refs:
            if ref not in type_by_id:
                report.error(f"condition {condition_id} conflicts with unknown condition {ref}")
            if ref == condition_id:
                report.error(f"condition {condition_id} cannot conflict with itself")
    boundary_dimensions = {
        item.get("boundary", {}).get("dimension")
        for item in conditions
        if is_mapping(item) and item.get("type") == "boundary_condition" and is_mapping(item.get("boundary"))
    }
    return type_by_id, critical_ids, approval_by_id, {str(x) for x in boundary_dimensions if x}


def validate_verification(value: Any, path: str, report: Report) -> None:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return
    require_text(value, "question", path, report)
    require_text(value, "required_evidence", path, report)
    require_text(value, "route_atom_or_owner", path, report)
    require_text(value, "owner", path, report)
    require_text(value, "due_or_trigger", path, report)


def validate_art_118(
    value: Any,
    status: str,
    condition_types: dict[str, str],
    critical_ids: set[str],
    report: Report,
) -> tuple[set[str], set[str]]:
    path = "$.art_118"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), set()
    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-118", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "art_117_ref", path, report)
    links = require_list(value, "links", path, report)
    conflict_groups = require_list(value, "conflict_groups", path, report)
    verification_queue = require_list(value, "verification_queue", path, report)

    linked_condition_ids: set[str] = set()
    conflict_ids: set[str] = set()
    for index, item in enumerate(links):
        item_path = f"{path}.links[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        require_text(item, "id", item_path, report)
        condition_id = require_text(item, "condition_id", item_path, report)
        if condition_id and condition_id not in condition_types:
            report.error(f"{item_path}.condition_id references unknown condition {condition_id}")
        if condition_id:
            linked_condition_ids.add(condition_id)
        require_text(item, "dependent_object_id", item_path, report)
        require_text(item, "dependent_object_type", item_path, report)
        if item.get("relation") not in ALLOWED_RELATIONS:
            report.error(f"{item_path}.relation must be one of {sorted(ALLOWED_RELATIONS)}")
        require_text(item, "direction", item_path, report)
        require_text(item, "consequence", item_path, report)
        if item.get("severity") not in ALLOWED_SEVERITY:
            report.error(f"{item_path}.severity must be one of {sorted(ALLOWED_SEVERITY)}")
        if item.get("knowledge_status") not in ALLOWED_KNOWLEDGE:
            report.error(f"{item_path}.knowledge_status must be one of {sorted(ALLOWED_KNOWLEDGE)}")
        validate_verification(item.get("verification"), f"{item_path}.verification", report)

    for index, item in enumerate(conflict_groups):
        item_path = f"{path}.conflict_groups[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        conflict_id = require_text(item, "id", item_path, report)
        if conflict_id in conflict_ids:
            report.error(f"duplicate conflict group id: {conflict_id}")
        if conflict_id:
            conflict_ids.add(conflict_id)
        condition_ids = validate_string_list(
            item.get("condition_ids"), f"{item_path}.condition_ids", report, allow_empty=False
        )
        for condition_id in condition_ids:
            if condition_id not in condition_types:
                report.error(f"{item_path} references unknown condition {condition_id}")
        compatibility = item.get("compatibility_status")
        resolution = item.get("resolution_status")
        if compatibility not in ALLOWED_COMPATIBILITY:
            report.error(
                f"{item_path}.compatibility_status must be one of {sorted(ALLOWED_COMPATIBILITY)}"
            )
        if resolution not in ALLOWED_RESOLUTION:
            report.error(f"{item_path}.resolution_status must be one of {sorted(ALLOWED_RESOLUTION)}")
        strict_decision = compatibility == "conflict" and resolution == "resolved"
        validate_human_approval(
            item.get("human_decision"), f"{item_path}.human_decision", report, strict=strict_decision
        )
        require_text(item, "resolution_route", item_path, report)
        if status == "complete" and resolution in {"pending", "infeasible"}:
            report.error(f"{item_path}.resolution_status is incompatible with status complete")
        if status == "complete" and compatibility == "unknown":
            report.error(f"{item_path}.compatibility_status cannot remain unknown")

    queued_condition_ids: set[str] = set()
    for index, item in enumerate(verification_queue):
        item_path = f"{path}.verification_queue[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        require_text(item, "id", item_path, report)
        condition_ids = validate_string_list(
            item.get("condition_ids"), f"{item_path}.condition_ids", report, allow_empty=False
        )
        for condition_id in condition_ids:
            if condition_id not in condition_types:
                report.error(f"{item_path} references unknown condition {condition_id}")
            queued_condition_ids.add(condition_id)
        require_text(item, "question", item_path, report)
        require_text(item, "required_evidence", item_path, report)
        require_text(item, "route_atom_or_owner", item_path, report)
        require_text(item, "priority_basis", item_path, report)
        require_text(item, "owner", item_path, report)
        require_text(item, "due_or_trigger", item_path, report)
        require_text(item, "status", item_path, report)

    for condition_id in sorted(critical_ids - linked_condition_ids - queued_condition_ids):
        report.error(f"critical condition {condition_id} has no dependency link or verification item")
    return conflict_ids, queued_condition_ids


def validate_id_list(
    value: Any,
    path: str,
    report: Report,
    condition_types: dict[str, str],
    expected_type: str | None = None,
) -> set[str]:
    result = set(validate_string_list(value, path, report))
    for condition_id in result:
        actual_type = condition_types.get(condition_id)
        if actual_type is None:
            report.error(f"{path} references unknown condition {condition_id}")
        elif expected_type and actual_type != expected_type:
            report.error(f"{path} references {condition_id} of type {actual_type}, expected {expected_type}")
    return result


def validate_art_119(
    value: Any,
    status: str,
    condition_types: dict[str, str],
    critical_ids: set[str],
    approval_by_id: dict[str, str],
    conflict_ids: set[str],
    report: Report,
) -> tuple[set[str], set[str], set[str]]:
    path = "$.art_119"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), set(), set()
    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-119", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "frame_ref", path, report)
    validate_string_list(value.get("focus_job_refs"), f"{path}.focus_job_refs", report)
    require_text(value, "art_117_ref", path, report)
    require_text(value, "art_118_ref", path, report)

    mandatory = validate_id_list(
        value.get("mandatory_constraint_ids"),
        f"{path}.mandatory_constraint_ids",
        report,
        condition_types,
        "constraint",
    )
    negotiable = validate_id_list(
        value.get("negotiable_condition_ids"),
        f"{path}.negotiable_condition_ids",
        report,
        condition_types,
    )
    critical_assumptions = validate_id_list(
        value.get("critical_assumption_ids"),
        f"{path}.critical_assumption_ids",
        report,
        condition_types,
        "assumption",
    )
    boundaries = validate_id_list(
        value.get("boundary_condition_ids"),
        f"{path}.boundary_condition_ids",
        report,
        condition_types,
        "boundary_condition",
    )
    dependencies = validate_id_list(
        value.get("external_dependency_ids"),
        f"{path}.external_dependency_ids",
        report,
        condition_types,
        "external_dependency",
    )
    package_conflicts = set(
        validate_string_list(value.get("conflict_group_ids"), f"{path}.conflict_group_ids", report)
    )
    for conflict_id in package_conflicts:
        if conflict_id not in conflict_ids:
            report.error(f"{path}.conflict_group_ids references unknown group {conflict_id}")

    return_atoms: set[str] = set()
    verification_atoms: set[str] = set()
    downstream_atoms: set[str] = set()

    for index, item in enumerate(require_list(value, "research_questions", path, report)):
        item_path = f"{path}.research_questions[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        require_text(item, "question", item_path, report)
        validate_id_list(item.get("condition_ids"), f"{item_path}.condition_ids", report, condition_types)
        require_text(item, "required_evidence", item_path, report)
        route = require_text(item, "route_atom_or_owner", item_path, report)
        require_text(item, "decision_impact", item_path, report)
        atom = normalize_atom(route)
        if atom.isdigit():
            verification_atoms.add(atom)

    for index, item in enumerate(require_list(value, "reentry_requests", path, report)):
        item_path = f"{path}.reentry_requests[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        atom = normalize_atom(require_text(item, "atom", item_path, report))
        if atom not in ALLOWED_RETURN_ATOMS:
            report.error(f"{item_path}.atom must be one of {sorted(ALLOWED_RETURN_ATOMS)}")
        if atom:
            return_atoms.add(atom)
        validate_id_list(item.get("condition_ids"), f"{item_path}.condition_ids", report, condition_types)
        require_text(item, "reason", item_path, report)
        require_text(item, "required_update", item_path, report)
        request_status = require_text(item, "status", item_path, report)
        if status == "complete" and request_status not in {"resolved", "not_required"}:
            report.error(f"{item_path}.status is incompatible with status complete")

    for index, item in enumerate(require_list(value, "downstream_handoffs", path, report)):
        item_path = f"{path}.downstream_handoffs[{index}]"
        if not is_mapping(item):
            report.error(f"{item_path} must be an object")
            continue
        atom = normalize_atom(require_text(item, "atom", item_path, report))
        if atom:
            downstream_atoms.add(atom)
        validate_string_list(item.get("artifact_refs"), f"{item_path}.artifact_refs", report)
        validate_id_list(item.get("condition_ids"), f"{item_path}.condition_ids", report, condition_types)
        require_text(item, "instructions", item_path, report)
        require_text(item, "applicability", item_path, report)

    out_of_scope = set(
        validate_string_list(value.get("out_of_scope_confirmed"), f"{path}.out_of_scope_confirmed", report)
    )
    checkpoint_status = validate_human_approval(
        value.get("human_checkpoint"),
        f"{path}.human_checkpoint",
        report,
        strict=(status == "complete"),
    )
    checkpoint = value.get("human_checkpoint") if is_mapping(value.get("human_checkpoint")) else {}
    validate_string_list(checkpoint.get("decisions"), f"{path}.human_checkpoint.decisions", report)
    validate_string_list(
        checkpoint.get("accepted_residual_uncertainty"),
        f"{path}.human_checkpoint.accepted_residual_uncertainty",
        report,
    )
    validate_string_list(
        checkpoint.get("remaining_disagreements"),
        f"{path}.human_checkpoint.remaining_disagreements",
        report,
    )
    require_list(value, "change_log", path, report)

    if status == "complete":
        missing_scope = sorted(REQUIRED_OUT_OF_SCOPE - out_of_scope)
        for code in missing_scope:
            report.error(f"{path}.out_of_scope_confirmed is missing {code}")
        all_constraints = {cid for cid, ctype in condition_types.items() if ctype == "constraint"}
        for condition_id in sorted(all_constraints - mandatory - negotiable):
            report.error(f"constraint {condition_id} is absent from mandatory/negotiable lists")
        for condition_id in sorted(mandatory):
            if approval_by_id.get(condition_id) not in {"approved", "approved_with_changes"}:
                report.error(f"mandatory constraint {condition_id} lacks human approval")
        expected_critical_assumptions = {
            cid for cid in critical_ids if condition_types.get(cid) == "assumption"
        }
        for condition_id in sorted(expected_critical_assumptions - critical_assumptions):
            report.error(f"critical assumption {condition_id} is absent from ART-119")
        expected_boundaries = {
            cid for cid, ctype in condition_types.items() if ctype == "boundary_condition"
        }
        for condition_id in sorted(expected_boundaries - boundaries):
            report.error(f"boundary condition {condition_id} is absent from ART-119")
        expected_dependencies = {
            cid for cid, ctype in condition_types.items() if ctype == "external_dependency"
        }
        for condition_id in sorted(expected_dependencies - dependencies):
            report.error(f"external dependency {condition_id} is absent from ART-119")
        if checkpoint_status not in {"approved", "approved_with_changes"}:
            report.error(f"{path}.human_checkpoint must be approved for status complete")

    return return_atoms, verification_atoms, downstream_atoms


def validate_routing(value: Any, report: Report) -> tuple[set[str], set[str], set[str]]:
    path = "$.routing"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), set(), set()
    return_atoms = {normalize_atom(x) for x in validate_string_list(value.get("return_atoms"), f"{path}.return_atoms", report)}
    verification_atoms = {
        normalize_atom(x)
        for x in validate_string_list(value.get("verification_atoms"), f"{path}.verification_atoms", report)
    }
    downstream_atoms = {
        normalize_atom(x)
        for x in validate_string_list(value.get("downstream_atoms"), f"{path}.downstream_atoms", report)
    }
    for atom in return_atoms:
        if atom not in ALLOWED_RETURN_ATOMS:
            report.error(f"{path}.return_atoms contains unsupported atom {atom}")
    for atom in verification_atoms:
        if atom not in ALLOWED_VERIFICATION_ATOMS:
            report.warn(f"{path}.verification_atoms contains non-canonical route {atom}")
    for atom in downstream_atoms:
        if atom not in DIRECT_DOWNSTREAM_ATOMS | CONTEXT_DOWNSTREAM_ATOMS:
            report.warn(f"{path}.downstream_atoms contains non-canonical consumer {atom}")
    return return_atoms, verification_atoms, downstream_atoms


def validate_package(data: Any) -> Report:
    report = Report()
    if not is_mapping(data):
        report.error("$ must be a JSON object")
        return report

    if normalize_atom(data.get("atom")) != "012":
        report.error("$.atom must be 012")
    if str(data.get("card_version", "")).strip() != "0.2":
        report.error("$.card_version must be 0.2")
    if str(data.get("system_version", "")).strip() != "1.14":
        report.warn("$.system_version differs from the source standard 1.14")

    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = ""
    mode = data.get("mode")
    if mode not in ALLOWED_MODES:
        report.error(f"$.mode must be one of {sorted(ALLOWED_MODES)}")
        mode = ""

    input_artifacts, _ = validate_execution_context(data.get("execution_context"), str(status), report)

    if status == "not_applicable":
        require_text(data, "not_applicable_reason", "$", report)
        validate_routing(data.get("routing"), report)
        return report

    condition_types, critical_ids, approval_by_id, boundary_dimensions = validate_art_117(
        data.get("art_117"), str(status), report
    )
    conflict_ids, queued_condition_ids = validate_art_118(
        data.get("art_118"), str(status), condition_types, critical_ids, report
    )
    art119_returns, art119_verification, art119_downstream = validate_art_119(
        data.get("art_119"),
        str(status),
        condition_types,
        critical_ids,
        approval_by_id,
        conflict_ids,
        report,
    )
    route_returns, route_verification, route_downstream = validate_routing(
        data.get("routing"), report
    )

    if art119_returns - route_returns:
        report.warn("$.routing.return_atoms omits reentry requests present in ART-119")
    if art119_verification - route_verification:
        report.warn("$.routing.verification_atoms omits research routes present in ART-119")
    if art119_downstream - route_downstream:
        report.warn("$.routing.downstream_atoms omits handoffs present in ART-119")

    if status == "external_verification_required" and not (queued_condition_ids or route_verification):
        report.error("status external_verification_required requires a verification item or route")
    if status == "reentry_required" and not (art119_returns or route_returns):
        report.error("status reentry_required requires a return to 008/009/010/011")
    if status == "conflict_escalation" and not conflict_ids:
        report.error("status conflict_escalation requires at least one conflict group")
    if status == "complete" and not route_downstream:
        report.warn("$.routing.downstream_atoms is empty for a completed package")

    if mode == "pb001_disrupt":
        required_inputs = {"АРТ-114", "АРТ-115", "АРТ-116"}
        normalized_inputs = {canonical_artifact(value) for value in input_artifacts}
        for artifact_id in sorted(required_inputs - normalized_inputs):
            report.error(f"pb001_disrupt requires input artifact {artifact_id}")
        tags = {
            tag
            for item in data.get("art_117", {}).get("conditions", [])
            if is_mapping(item)
            for tag in item.get("tags", [])
            if isinstance(tag, str)
        }
        if "incumbent_assumption" not in tags:
            report.warn("pb001_disrupt has no condition tagged incumbent_assumption")
        if "013" not in route_downstream:
            report.error("pb001_disrupt must hand off to atom 013")

    if mode == "pb003_assessment":
        missing_boundaries = sorted(PB003_BOUNDARIES - boundary_dimensions)
        for dimension in missing_boundaries:
            report.error(f"pb003_assessment is missing boundary dimension {dimension}")
        if "014" not in route_downstream:
            report.error("pb003_assessment must hand off to atom 014")
        normalized_inputs = {canonical_artifact(value) for value in input_artifacts}
        if not ({"АРТ-133", "АРТ-134"} & normalized_inputs):
            report.warn("pb003_assessment has no explicit ART-133/134 input from the PRE gate 016")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path, help="Path to the ATOM-012 JSON package")
    args = parser.parse_args()

    try:
        data = json.loads(args.json_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.json_file}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(
            f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            file=sys.stderr,
        )
        return 2

    report = validate_package(data)
    for message in report.errors:
        print(f"ERROR: {message}")
    for message in report.warnings:
        print(f"WARNING: {message}")

    if report.errors:
        print(f"FAIL: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
