#!/usr/bin/env python3
"""Validate the machine-readable AТОМ-080 package structure and references."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


RELATIONS = {
    "convergence",
    "complementarity",
    "divergence",
    "direct_contradiction",
    "not_comparable",
    "gap",
    "not_evaluated",
}
DEPENDENCIES = {"independent", "partially_dependent", "dependent", "unknown"}
CONCLUSION_TYPES = {
    "synthesized_conclusion",
    "complementary_conclusion",
    "open_divergence",
    "direct_contradiction",
    "gap",
    "research_request",
}
CONCLUSION_STATUSES = {
    "robust",
    "qualified",
    "uncertain",
    "needs_validation",
    "resolved_by_new_research",
    "open",
}
PACKAGE_STATUSES = {
    "qualifying",
    "pending_human_scope",
    "specifying",
    "registering_claims",
    "mapping_dependencies",
    "comparing",
    "pending_human_resolution",
    "packaging",
    "complete",
    "complete_with_open_conflicts",
    "blocked",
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
    return value is not None and value != ""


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


def require_fields(obj: dict[str, Any], fields: list[str], path: str, report: Report) -> None:
    for field in fields:
        if field not in obj or not is_nonempty(obj[field]):
            report.error(f"{path}.{field}: missing or empty")


def identifier(item: Any) -> str:
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict):
        for key in ("id", "artifact_id", "package_id", "source_artifact"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def validate_art_085(data: Any, report: Report) -> dict[str, Any]:
    art = require_mapping(data, "art_085", report)
    require_fields(
        art,
        [
            "id", "version", "synthesis_question", "user", "scope",
            "integration_level", "input_packages", "synthesis_units",
            "key_concepts", "comparability_rules", "dependency_rules",
            "relation_taxonomy", "evidence_strength_policy",
            "epistemic_type_policy", "human_gates",
            "unresolved_conflict_policy", "stop_rule", "routing_rules",
        ],
        "art_085",
        report,
    )
    inputs = require_list(art.get("input_packages"), "art_085.input_packages", report)
    distinct_inputs = {identifier(item) for item in inputs if identifier(item)}
    if len(distinct_inputs) < 2:
        report.error("art_085.input_packages: at least two distinct qualified packages required")
    taxonomy = set(require_list(art.get("relation_taxonomy"), "art_085.relation_taxonomy", report))
    missing = sorted(RELATIONS - taxonomy)
    if missing:
        report.error(f"art_085.relation_taxonomy: missing {', '.join(missing)}")
    return art


def validate_art_086(data: Any, report: Report) -> tuple[list[dict[str, Any]], set[str]]:
    rows = require_list(data, "art_086", report)
    if not rows:
        report.error("art_086: at least one evidence claim required")
    valid_rows: list[dict[str, Any]] = []
    claim_ids: set[str] = set()
    required = [
        "claim_id", "source_atom", "source_artifact", "source_result_id",
        "original_text_or_reference", "normalized_claim", "epistemic_type",
        "concept_indicator", "object_population_case", "context_geography",
        "period", "method_measurement", "evidence_basis", "uncertainty",
        "source_limitations", "dependencies", "human_review_status",
        "usage_rights", "inclusion_status",
    ]
    for index, value in enumerate(rows):
        path = f"art_086[{index}]"
        row = require_mapping(value, path, report)
        require_fields(row, required, path, report)
        claim_id = row.get("claim_id")
        if isinstance(claim_id, str) and claim_id:
            if claim_id in claim_ids:
                report.error(f"{path}.claim_id: duplicate {claim_id}")
            claim_ids.add(claim_id)
        if row.get("inclusion_status") == "excluded" and not is_nonempty(row.get("exclusion_reason")):
            report.error(f"{path}.exclusion_reason: required for excluded claim")
        valid_rows.append(row)
    return valid_rows, claim_ids


def validate_art_087(
    data: Any, claim_ids: set[str], report: Report
) -> tuple[list[dict[str, Any]], set[str]]:
    rows = require_list(data, "art_087", report)
    matrix_ids: set[str] = set()
    valid_rows: list[dict[str, Any]] = []
    required = [
        "row_id", "question_concept", "claim_ids", "comparison_axis",
        "comparability_status", "comparability_basis", "dependency_status",
        "relation", "relation_explanation", "context_or_method_hypothesis",
        "counterevidence", "resolution_needed", "human_review_status",
        "source_references",
    ]
    for index, value in enumerate(rows):
        path = f"art_087[{index}]"
        row = require_mapping(value, path, report)
        require_fields(row, required, path, report)
        row_id = row.get("row_id")
        if isinstance(row_id, str) and row_id:
            if row_id in matrix_ids:
                report.error(f"{path}.row_id: duplicate {row_id}")
            matrix_ids.add(row_id)
        relation = row.get("relation")
        if relation not in RELATIONS:
            report.error(f"{path}.relation: unsupported value {relation!r}")
        dependency = row.get("dependency_status")
        if dependency not in DEPENDENCIES:
            report.error(f"{path}.dependency_status: unsupported value {dependency!r}")
        refs = require_list(row.get("claim_ids"), f"{path}.claim_ids", report)
        unknown_refs = sorted({ref for ref in refs if ref not in claim_ids})
        if unknown_refs:
            report.error(f"{path}.claim_ids: unknown references {', '.join(unknown_refs)}")
        if relation in {"convergence", "complementarity", "divergence", "direct_contradiction", "not_comparable"} and len(set(refs)) < 2:
            report.error(f"{path}.claim_ids: relation {relation} requires at least two claims")
        if relation == "convergence" and dependency in {"dependent", "unknown"}:
            report.warn(f"{path}: convergence does not establish independent confirmation ({dependency})")
        valid_rows.append(row)
    return valid_rows, matrix_ids


def validate_art_088(
    data: Any, claim_ids: set[str], matrix_ids: set[str], report: Report
) -> tuple[list[dict[str, Any]], set[str]]:
    rows = require_list(data, "art_088", report)
    if not rows:
        report.error("art_088: at least one conclusion, conflict, or gap required")
    conclusion_ids: set[str] = set()
    valid_rows: list[dict[str, Any]] = []
    required = [
        "conclusion_id", "version", "type", "statement", "question_concept",
        "supporting_claim_ids", "contradicting_or_limiting_claim_ids",
        "matrix_row_ids", "dependency_structure", "scope",
        "added_by_synthesis", "alternative_explanations", "method_limitations",
        "evidence_support_status", "cannot_claim", "human_approval_required",
        "human_approval_status", "route", "status",
    ]
    for index, value in enumerate(rows):
        path = f"art_088[{index}]"
        row = require_mapping(value, path, report)
        require_fields(row, required, path, report)
        conclusion_id = row.get("conclusion_id")
        if isinstance(conclusion_id, str) and conclusion_id:
            if conclusion_id in conclusion_ids:
                report.error(f"{path}.conclusion_id: duplicate {conclusion_id}")
            conclusion_ids.add(conclusion_id)
        if row.get("type") not in CONCLUSION_TYPES:
            report.error(f"{path}.type: unsupported value {row.get('type')!r}")
        if row.get("status") not in CONCLUSION_STATUSES:
            report.error(f"{path}.status: unsupported value {row.get('status')!r}")
        for key in ("supporting_claim_ids", "contradicting_or_limiting_claim_ids"):
            refs = require_list(row.get(key), f"{path}.{key}", report)
            unknown = sorted({ref for ref in refs if ref not in claim_ids})
            if unknown:
                report.error(f"{path}.{key}: unknown references {', '.join(unknown)}")
        matrix_refs = require_list(row.get("matrix_row_ids"), f"{path}.matrix_row_ids", report)
        unknown_matrix = sorted({ref for ref in matrix_refs if ref not in matrix_ids})
        if unknown_matrix:
            report.error(f"{path}.matrix_row_ids: unknown references {', '.join(unknown_matrix)}")
        if row.get("human_approval_required") is True and row.get("human_approval_status") != "approved":
            report.warn(f"{path}: human approval required but status is not approved")
        valid_rows.append(row)
    return valid_rows, conclusion_ids


def validate_art_089(
    data: Any,
    art_085: dict[str, Any],
    conclusion_ids: set[str],
    report: Report,
) -> dict[str, Any]:
    art = require_mapping(data, "art_089", report)
    require_fields(
        art,
        [
            "package_id", "version", "question", "art_085_version",
            "included_inputs", "excluded_inputs", "concept_population_period_map",
            "dependency_map", "art_086_reference", "key_matrix_rows",
            "conclusion_ids", "convergence", "complementarity", "divergences",
            "contradictions", "incomparable_results", "gaps",
            "method_limitations", "transfer_boundaries", "not_synthesized",
            "human_decisions", "next_routes", "model_instruction_version",
            "traceability",
        ],
        "art_089",
        report,
    )
    included = require_list(art.get("included_inputs"), "art_089.included_inputs", report)
    if len({identifier(item) for item in included if identifier(item)}) < 2:
        report.error("art_089.included_inputs: at least two distinct inputs required")
    refs = require_list(art.get("conclusion_ids"), "art_089.conclusion_ids", report)
    unknown = sorted({ref for ref in refs if ref not in conclusion_ids})
    if unknown:
        report.error(f"art_089.conclusion_ids: unknown references {', '.join(unknown)}")
    if art.get("art_085_version") != art_085.get("version"):
        report.error("art_089.art_085_version: does not match art_085.version")
    return art


def validate_package(data: Any) -> Report:
    report = Report()
    package = require_mapping(data, "root", report)
    require_fields(
        package,
        ["atom", "atom_version", "mode", "status", "art_085", "art_086", "art_087", "art_088", "art_089"],
        "root",
        report,
    )
    if str(package.get("atom")) != "080":
        report.error("root.atom: expected '080'")
    if str(package.get("atom_version")) != "0.5":
        report.warn("root.atom_version: source method version is 0.5")
    if package.get("mode") not in {"synthesis", "triangulation", "combined", "audit"}:
        report.error(f"root.mode: unsupported value {package.get('mode')!r}")
    if package.get("status") not in PACKAGE_STATUSES:
        report.error(f"root.status: unsupported value {package.get('status')!r}")

    art_085 = validate_art_085(package.get("art_085"), report)
    _, claim_ids = validate_art_086(package.get("art_086"), report)
    _, matrix_ids = validate_art_087(package.get("art_087"), claim_ids, report)
    _, conclusion_ids = validate_art_088(package.get("art_088"), claim_ids, matrix_ids, report)
    validate_art_089(package.get("art_089"), art_085, conclusion_ids, report)
    return report


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: validate_synthesis_package.py PACKAGE.json", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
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
