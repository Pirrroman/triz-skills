#!/usr/bin/env python3
"""Validate a machine-readable ATOM-009 stakeholder analysis package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_inputs",
    "mapping",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
REQUIRED_CHECKPOINTS = {
    "scope_and_aggregation",
    "sensitive_interpretations",
    "representation_sufficiency",
    "engagement_decisions",
    "final_sufficiency",
}
EXECUTION_FLAGS = {
    "external_data_collection_performed",
    "direct_communication_performed",
    "quantitative_network_analysis_performed",
    "hidden_profiling_performed",
}
ALLOWED_FRAME_SOURCES = {"atom_008", "equivalent_approved_context"}
ALLOWED_ENTITY_TYPES = {
    "person",
    "role",
    "group",
    "organizational_unit",
    "organization",
    "community",
}
ALLOWED_ROLE_TYPES = {
    "affected",
    "decision_maker",
    "blocker",
    "implementer",
    "resource_controller",
    "intermediary",
    "rights_or_duties_holder",
    "user_or_beneficiary",
    "representative",
    "other",
}
ALLOWED_EXISTENCE_STATUSES = {"confirmed", "source_claim", "hypothesis", "unknown", "disputed"}
ALLOWED_INTEREST_STATUSES = {"declared", "inferred", "mixed", "unknown"}
ALLOWED_INFERENCE_STATUSES = {"requires_validation", "validated", "rejected"}
ALLOWED_POSITIONS = {"support", "neutral", "resist", "mixed", "unknown"}
ALLOWED_AFFECTEDNESS_TYPES = {
    "benefit",
    "harm",
    "risk",
    "right_change",
    "duty_change",
    "mixed",
    "none_or_unknown",
}
ALLOWED_URGENCY = {"critical", "high", "medium", "low", "none", "unknown"}
ALLOWED_RELATION_TYPES = {
    "dependency",
    "cooperation",
    "conflict",
    "mediation",
    "representation",
    "unknown",
}
ALLOWED_EPISTEMIC_STATUSES = {"confirmed", "source_claim", "hypothesis", "unknown", "disputed"}
ALLOWED_SENSITIVITY = {"normal", "sensitive", "highly_sensitive"}
ALLOWED_CHECK_RESULTS = {"passed", "failed", "pending", "not_applicable"}
REQUIRED_QUALITY_CHECKS = {
    "role_coverage",
    "granularity",
    "provenance",
    "dimensions_separated",
    "time_scope",
    "affected_party_fairness",
    "privacy",
    "human_review",
    "research_boundary",
}
FORBIDDEN_CONTACT_FIELDS = {
    "email",
    "phone",
    "personal_address",
    "passport",
    "snils",
}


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


def require_text(parent: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = parent.get(key)
    if not is_nonempty(value):
        report.error(f"{path}.{key} must be a non-empty string")
        return ""
    return value.strip()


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


def validate_prefix(value: str, prefix: str, path: str, report: Report) -> None:
    if value and not value.upper().startswith(prefix.upper()):
        report.error(f"{path} must start with {prefix}")


def validate_string_list(value: Any, path: str, report: Report, nonempty: bool = False) -> list[str]:
    if not isinstance(value, list):
        report.error(f"{path} must be an array")
        return []
    clean: list[str] = []
    for index, item in enumerate(value):
        if not is_nonempty(item):
            report.error(f"{path}[{index}] must be a non-empty string")
        else:
            clean.append(item.strip())
    if nonempty and not clean:
        report.error(f"{path} must contain at least one item")
    return clean


def validate_context(data: dict[str, Any], report: Report) -> dict[str, Any]:
    context = require_mapping(data, "context", "$", report)
    for key in ("purpose", "focus", "problem_frame_ref", "owner", "scope", "as_of"):
        require_text(context, key, "$.context", report)
    if context.get("problem_frame_source") not in ALLOWED_FRAME_SOURCES:
        report.error(f"$.context.problem_frame_source must be one of {sorted(ALLOWED_FRAME_SOURCES)}")
    validate_string_list(context.get("source_refs"), "$.context.source_refs", report)
    return context


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    for key in REQUIRED_CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and value not in {"approved", "not_applicable"}:
            report.error(f"complete package requires approved or not_applicable checkpoint: {key}")
    if status == "complete" and checkpoints.get("scope_and_aggregation") != "approved":
        report.error("complete package requires human approval of scope and aggregation")
    if status == "complete" and checkpoints.get("representation_sufficiency") != "approved":
        report.error("complete package requires human approval of representation sufficiency")
    if status == "complete" and checkpoints.get("final_sufficiency") != "approved":
        report.error("complete package requires human approval of final sufficiency")


def validate_execution_flags(data: dict[str, Any], status: str, report: Report) -> None:
    flags = require_mapping(data, "execution_flags", "$", report)
    for key in EXECUTION_FLAGS:
        value = flags.get(key)
        if not isinstance(value, bool):
            report.error(f"$.execution_flags.{key} must be a boolean")
        if status == "complete" and value is not False:
            report.error(f"complete ATOM-009 package requires $.execution_flags.{key}=false")


def validate_registry(data: dict[str, Any], status: str, report: Report) -> set[str]:
    registry = require_mapping(data, "stakeholder_registry", "$", report)
    artifact_id = require_text(registry, "artifact_id", "$.stakeholder_registry", report)
    validate_prefix(artifact_id, "АРТ-108", "$.stakeholder_registry.artifact_id", report)
    require_text(registry, "version", "$.stakeholder_registry", report)
    stakeholders = require_list(registry, "stakeholders", "$.stakeholder_registry", report)
    require_list(registry, "change_log", "$.stakeholder_registry", report)
    if status == "complete" and not stakeholders:
        report.error("complete package requires at least one stakeholder")

    ids: set[str] = set()
    for index, stakeholder in enumerate(stakeholders):
        path = f"$.stakeholder_registry.stakeholders[{index}]"
        if not isinstance(stakeholder, dict):
            report.error(f"{path} must be an object")
            continue
        stakeholder_id = require_text(stakeholder, "id", path, report)
        require_text(stakeholder, "label_or_pseudonym", path, report)
        if stakeholder.get("entity_type") not in ALLOWED_ENTITY_TYPES:
            report.error(f"{path}.entity_type must be one of {sorted(ALLOWED_ENTITY_TYPES)}")
        require_text(stakeholder, "aggregation_level", path, report)
        require_text(stakeholder, "representation_rule", path, report)
        validate_string_list(stakeholder.get("problem_branch_refs"), f"{path}.problem_branch_refs", report, True)
        require_text(stakeholder, "inclusion_basis", path, report)
        sources = validate_string_list(stakeholder.get("source_refs"), f"{path}.source_refs", report)
        role_types = validate_string_list(stakeholder.get("role_types"), f"{path}.role_types", report, True)
        unknown_roles = sorted(set(role_types) - ALLOWED_ROLE_TYPES)
        if unknown_roles:
            report.error(f"{path}.role_types contains unsupported values: {unknown_roles}")
        for key in ("represents", "subgroup_notes"):
            if key not in stakeholder or not isinstance(stakeholder.get(key), str):
                report.error(f"{path}.{key} must be a string")
        existence_status = stakeholder.get("existence_or_role_status")
        if existence_status not in ALLOWED_EXISTENCE_STATUSES:
            report.error(f"{path}.existence_or_role_status must be one of {sorted(ALLOWED_EXISTENCE_STATUSES)}")
        sensitivity = stakeholder.get("sensitivity")
        if sensitivity not in ALLOWED_SENSITIVITY:
            report.error(f"{path}.sensitivity must be one of {sorted(ALLOWED_SENSITIVITY)}")
        if not isinstance(stakeholder.get("pii_minimized"), bool):
            report.error(f"{path}.pii_minimized must be a boolean")
        if status == "complete" and stakeholder.get("pii_minimized") is not True:
            report.error(f"complete package requires {path}.pii_minimized=true")
        review_status = stakeholder.get("human_review_status")
        if review_status not in ALLOWED_APPROVALS:
            report.error(f"{path}.human_review_status must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and sensitivity in {"sensitive", "highly_sensitive"} and review_status != "approved":
            report.error(f"complete package requires human approval of sensitive stakeholder: {stakeholder_id}")
        if status == "complete" and not sources:
            report.error(f"complete package requires source_refs for stakeholder: {stakeholder_id}")
        forbidden = sorted(FORBIDDEN_CONTACT_FIELDS.intersection(stakeholder.keys()))
        if forbidden:
            report.error(f"{path} contains unnecessary direct contact/identifier fields: {forbidden}")
        if stakeholder_id in ids:
            report.error(f"duplicate stakeholder id: {stakeholder_id}")
        ids.add(stakeholder_id)
    return ids


def validate_declared_interest(value: Any, path: str, report: Report) -> bool:
    if value is None:
        return False
    if not isinstance(value, dict):
        report.error(f"{path} must be an object or null")
        return False
    require_text(value, "value", path, report)
    validate_string_list(value.get("source_refs"), f"{path}.source_refs", report, True)
    return True


def validate_inferred_interest(value: Any, path: str, report: Report) -> bool:
    if value is None:
        return False
    if not isinstance(value, dict):
        report.error(f"{path} must be an object or null")
        return False
    for key in ("hypothesis", "basis", "alternative_explanation"):
        require_text(value, key, path, report)
    if value.get("validation_status") not in ALLOWED_INFERENCE_STATUSES:
        report.error(f"{path}.validation_status must be one of {sorted(ALLOWED_INFERENCE_STATUSES)}")
    return True


def validate_assessments(
    stakeholder_map: dict[str, Any], stakeholder_ids: set[str], status: str, report: Report
) -> set[str]:
    assessments = require_list(stakeholder_map, "assessments", "$.stakeholder_map", report)
    assessment_ids: set[str] = set()
    covered_stakeholders: set[str] = set()
    for index, assessment in enumerate(assessments):
        path = f"$.stakeholder_map.assessments[{index}]"
        if not isinstance(assessment, dict):
            report.error(f"{path} must be an object")
            continue
        assessment_id = require_text(assessment, "id", path, report)
        stakeholder_id = require_text(assessment, "stakeholder_id", path, report)
        require_text(assessment, "problem_branch_ref", path, report)
        require_text(assessment, "time_context", path, report)
        if stakeholder_id and stakeholder_id not in stakeholder_ids:
            report.error(f"{path}.stakeholder_id references unknown stakeholder: {stakeholder_id}")
        interest_status = assessment.get("interest_status")
        if interest_status not in ALLOWED_INTEREST_STATUSES:
            report.error(f"{path}.interest_status must be one of {sorted(ALLOWED_INTEREST_STATUSES)}")
        has_declared = validate_declared_interest(assessment.get("declared_interest"), f"{path}.declared_interest", report)
        has_inferred = validate_inferred_interest(assessment.get("inferred_interest"), f"{path}.inferred_interest", report)
        if interest_status == "declared" and (not has_declared or has_inferred):
            report.error(f"{path}: declared status requires declared_interest and no inferred_interest")
        if interest_status == "inferred" and (not has_inferred or has_declared):
            report.error(f"{path}: inferred status requires inferred_interest and no declared_interest")
        if interest_status == "mixed" and (not has_declared or not has_inferred):
            report.error(f"{path}: mixed status requires both declared_interest and inferred_interest")
        if interest_status == "unknown" and (has_declared or has_inferred):
            report.error(f"{path}: unknown status requires both interest fields to be null")
        for key in ("desired_outcomes", "undesired_outcomes", "influence_resources", "legitimacy_or_rights", "source_refs"):
            validate_string_list(assessment.get(key), f"{path}.{key}", report)
        position = assessment.get("position")
        if position not in ALLOWED_POSITIONS:
            report.error(f"{path}.position must be one of {sorted(ALLOWED_POSITIONS)}")
        position_sources = validate_string_list(
            assessment.get("position_source_refs"), f"{path}.position_source_refs", report
        )
        if position in {"support", "neutral", "resist", "mixed"} and not position_sources:
            report.error(f"{path}: non-unknown position requires position_source_refs")
        affectedness = require_mapping(assessment, "affectedness", path, report)
        if affectedness.get("type") not in ALLOWED_AFFECTEDNESS_TYPES:
            report.error(f"{path}.affectedness.type must be one of {sorted(ALLOWED_AFFECTEDNESS_TYPES)}")
        require_text(affectedness, "description", f"{path}.affectedness", report)
        require_text(affectedness, "scale", f"{path}.affectedness", report)
        validate_string_list(affectedness.get("source_refs"), f"{path}.affectedness.source_refs", report)
        authority = require_mapping(assessment, "formal_authority", path, report)
        require_text(authority, "description", f"{path}.formal_authority", report)
        validate_string_list(authority.get("source_refs"), f"{path}.formal_authority.source_refs", report)
        dependencies = require_mapping(assessment, "dependencies", path, report)
        validate_string_list(
            dependencies.get("stakeholder_on_solution"),
            f"{path}.dependencies.stakeholder_on_solution",
            report,
        )
        validate_string_list(
            dependencies.get("solution_on_stakeholder"),
            f"{path}.dependencies.solution_on_stakeholder",
            report,
        )
        if assessment.get("urgency") not in ALLOWED_URGENCY:
            report.error(f"{path}.urgency must be one of {sorted(ALLOWED_URGENCY)}")
        if not isinstance(assessment.get("confidence_by_dimension"), dict):
            report.error(f"{path}.confidence_by_dimension must be an object")
        sensitivity = assessment.get("sensitivity")
        if sensitivity not in ALLOWED_SENSITIVITY:
            report.error(f"{path}.sensitivity must be one of {sorted(ALLOWED_SENSITIVITY)}")
        review_status = assessment.get("human_review_status")
        if review_status not in ALLOWED_APPROVALS:
            report.error(f"{path}.human_review_status must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and sensitivity in {"sensitive", "highly_sensitive"} and review_status != "approved":
            report.error(f"complete package requires human approval of sensitive assessment: {assessment_id}")
        if assessment_id in assessment_ids:
            report.error(f"duplicate assessment id: {assessment_id}")
        assessment_ids.add(assessment_id)
        covered_stakeholders.add(stakeholder_id)

    if status == "complete":
        missing = sorted(stakeholder_ids - covered_stakeholders)
        if missing:
            report.error(f"complete package requires at least one assessment for stakeholders: {missing}")
    return assessment_ids


def validate_relations(stakeholder_map: dict[str, Any], stakeholder_ids: set[str], report: Report) -> None:
    relations = require_list(stakeholder_map, "relations", "$.stakeholder_map", report)
    relation_ids: set[str] = set()
    for index, relation in enumerate(relations):
        path = f"$.stakeholder_map.relations[{index}]"
        if not isinstance(relation, dict):
            report.error(f"{path} must be an object")
            continue
        relation_id = require_text(relation, "id", path, report)
        source = require_text(relation, "source_stakeholder_id", path, report)
        target = require_text(relation, "target_stakeholder_id", path, report)
        if source and source not in stakeholder_ids:
            report.error(f"{path}.source_stakeholder_id references unknown stakeholder: {source}")
        if target and target not in stakeholder_ids:
            report.error(f"{path}.target_stakeholder_id references unknown stakeholder: {target}")
        if source and source == target:
            report.error(f"{path} must not be a self-relation")
        if relation.get("type") not in ALLOWED_RELATION_TYPES:
            report.error(f"{path}.type must be one of {sorted(ALLOWED_RELATION_TYPES)}")
        require_text(relation, "basis", path, report)
        require_text(relation, "time_context", path, report)
        sources = validate_string_list(relation.get("source_refs"), f"{path}.source_refs", report)
        epistemic = relation.get("epistemic_status")
        if epistemic not in ALLOWED_EPISTEMIC_STATUSES:
            report.error(f"{path}.epistemic_status must be one of {sorted(ALLOWED_EPISTEMIC_STATUSES)}")
        if epistemic in {"confirmed", "source_claim"} and not sources:
            report.error(f"{path}: confirmed relation or source claim requires source_refs")
        if relation.get("human_review_status") not in ALLOWED_APPROVALS:
            report.error(f"{path}.human_review_status must be one of {sorted(ALLOWED_APPROVALS)}")
        if relation_id in relation_ids:
            report.error(f"duplicate relation id: {relation_id}")
        relation_ids.add(relation_id)


def validate_derived_views(stakeholder_map: dict[str, Any], assessment_ids: set[str], report: Report) -> None:
    views = require_list(stakeholder_map, "derived_views", "$.stakeholder_map", report)
    for index, view in enumerate(views):
        path = f"$.stakeholder_map.derived_views[{index}]"
        if not isinstance(view, dict):
            report.error(f"{path} must be an object")
            continue
        require_text(view, "id", path, report)
        require_text(view, "type", path, report)
        require_text(view, "purpose", path, report)
        require_text(view, "axes_and_thresholds", path, report)
        require_text(view, "warning", path, report)
        refs = validate_string_list(view.get("source_assessment_ids"), f"{path}.source_assessment_ids", report, True)
        missing = sorted(set(refs) - assessment_ids)
        if missing:
            report.error(f"{path}.source_assessment_ids references unknown assessments: {missing}")


def validate_map(data: dict[str, Any], stakeholder_ids: set[str], status: str, report: Report) -> None:
    stakeholder_map = require_mapping(data, "stakeholder_map", "$", report)
    artifact_id = require_text(stakeholder_map, "artifact_id", "$.stakeholder_map", report)
    validate_prefix(artifact_id, "АРТ-109", "$.stakeholder_map.artifact_id", report)
    require_text(stakeholder_map, "version", "$.stakeholder_map", report)
    require_text(stakeholder_map, "registry_ref", "$.stakeholder_map", report)
    assessment_ids = validate_assessments(stakeholder_map, stakeholder_ids, status, report)
    validate_relations(stakeholder_map, stakeholder_ids, report)
    validate_derived_views(stakeholder_map, assessment_ids, report)


def validate_handoff(data: dict[str, Any], context: dict[str, Any], status: str, report: Report) -> None:
    handoff = require_mapping(data, "handoff", "$", report)
    artifact_id = require_text(handoff, "artifact_id", "$.handoff", report)
    validate_prefix(artifact_id, "АРТ-110", "$.handoff.artifact_id", report)
    for key in ("version", "registry_ref", "map_ref", "focus", "summary"):
        require_text(handoff, key, "$.handoff", report)
    if handoff.get("focus") != context.get("focus"):
        report.error("$.handoff.focus must match $.context.focus")
    list_fields = (
        "declared_interests",
        "inferred_interests",
        "conflicts_and_alignments",
        "representation_gaps",
        "sensitive_items",
        "validation_questions",
        "recommended_routes",
        "explicit_non_actions",
        "limitations",
        "material_changes",
    )
    for key in list_fields:
        if not isinstance(handoff.get(key), list):
            report.error(f"$.handoff.{key} must be an array")
    if handoff.get("representation_gaps") and not handoff.get("validation_questions"):
        report.warn("representation gaps exist but $.handoff.validation_questions is empty")
    if status == "complete" and not handoff.get("recommended_routes") and not is_nonempty(
        handoff.get("stop_decision")
    ):
        report.error("complete package requires recommended_routes or an explicit stop_decision")


def validate_quality(data: dict[str, Any], status: str, report: Report) -> None:
    checks = require_mapping(data, "quality_checks", "$", report)
    for key in REQUIRED_QUALITY_CHECKS:
        value = checks.get(key)
        if value not in ALLOWED_CHECK_RESULTS:
            report.error(f"$.quality_checks.{key} must be one of {sorted(ALLOWED_CHECK_RESULTS)}")
        if status == "complete" and value not in {"passed", "not_applicable"}:
            report.error(f"complete package requires passed or not_applicable quality check: {key}")


def validate(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$ must be a JSON object")
        return report
    if data.get("atom_id") != "009":
        report.error("$.atom_id must equal '009'")
    require_text(data, "analysis_id", "$", report)
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = ""
    context = validate_context(data, report)
    validate_checkpoints(data, status, report)
    validate_execution_flags(data, status, report)
    stakeholder_ids = validate_registry(data, status, report)
    validate_map(data, stakeholder_ids, status, report)
    validate_handoff(data, context, status, report)
    validate_quality(data, status, report)
    for key in ("limitations", "sources"):
        if not isinstance(data.get(key), list):
            report.error(f"$.{key} must be an array")

    rendered = json.dumps(data, ensure_ascii=False).lower()
    score_patterns = (
        "overall_score",
        "importance_score",
        "stakeholder_score",
        "universal_score",
        "единый балл важности",
        "универсальный рейтинг",
    )
    if any(pattern in rendered for pattern in score_patterns):
        report.warn("package may collapse independent stakeholder dimensions into a universal score")
    if re.search(r"(?:низк\w*\s+(?:власт|влияни|интерес)).{0,100}(?:игнор|исключ)", rendered):
        report.warn("package may use a low-power/low-interest quadrant as an exclusion rule")
    if any(term in rendered for term in ("психопрофил", "скрытая лояльность", "политическая лояльность")):
        report.warn("package may contain hidden profiling or unsupported sensitive inference")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to the ATOM-009 JSON package")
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
