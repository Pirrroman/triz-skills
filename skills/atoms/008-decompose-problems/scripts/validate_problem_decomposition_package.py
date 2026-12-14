#!/usr/bin/env python3
"""Validate a machine-readable ATOM-008 problem-decomposition package."""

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
    "candidate_core_pending_approval",
    "structuring",
    "branch_review",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
REQUIRED_CHECKPOINTS = {
    "working_core",
    "boundary",
    "disputed_semantics",
    "final_sufficiency",
}
ALLOWED_MODES = {"structural", "causal_hypothesis", "combined"}
ALLOWED_NODE_TYPES = {
    "core",
    "observable_manifestation",
    "subproblem",
    "contributing_factor",
    "consequence",
    "unknown_or_disputed",
}
ALLOWED_EPISTEMIC_STATUSES = {
    "confirmed_fact",
    "source_claim",
    "hypothesis",
    "assumption",
    "unknown",
    "disputed",
}
ALLOWED_EDGE_TYPES = {"part_of", "supposedly_contributes_to", "supposedly_leads_to"}
CAUSAL_EDGE_TYPES = {"supposedly_contributes_to", "supposedly_leads_to"}
ALLOWED_VERIFICATION_STATUSES = {"verified", "partially_verified", "unverified", "contradicted"}
ALLOWED_CHECK_RESULTS = {"passed", "failed", "pending", "not_applicable"}
REQUIRED_QUALITY_CHECKS = {
    "original_preserved",
    "one_claim_per_node",
    "link_semantics",
    "epistemic_status",
    "duplicates",
    "cross_links_cycles",
    "boundary",
    "no_solutioning",
    "routing",
    "human_review",
}
SOLUTION_PREFIXES = (
    "нет системы",
    "нет автоматизации",
    "нет платформы",
    "нет отдела",
    "нужно внедрить",
    "нужно создать",
    "необходимо внедрить",
    "необходимо создать",
)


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


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    for key in REQUIRED_CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and value not in {"approved", "not_applicable"}:
            report.error(f"complete package requires approved or not_applicable checkpoint: {key}")
    if status == "complete" and checkpoints.get("working_core") != "approved":
        report.error("complete package requires human approval of the working core")
    if status == "complete" and checkpoints.get("boundary") != "approved":
        report.error("complete package requires human approval of the boundary")
    if status == "complete" and checkpoints.get("final_sufficiency") != "approved":
        report.error("complete package requires human approval of final sufficiency")


def validate_input(data: dict[str, Any], status: str, report: Report) -> dict[str, Any]:
    input_data = require_mapping(data, "input", "$", report)
    for key in ("original_statement", "purpose", "owner", "context", "perspective"):
        require_text(input_data, key, "$.input", report)
    if status == "complete" and not is_nonempty(input_data.get("assignment_decision_ref")):
        report.error("complete package requires $.input.assignment_decision_ref (ART-252)")
    if not isinstance(input_data.get("source_refs"), list):
        report.error("$.input.source_refs must be an array")
    return input_data


def validate_execution_flags(data: dict[str, Any], status: str, report: Report) -> None:
    flags = require_mapping(data, "execution_flags", "$", report)
    keys = (
        "external_search_performed",
        "new_data_collection_performed",
        "solution_generation_performed",
        "full_route_selected",
    )
    for key in keys:
        if not isinstance(flags.get(key), bool):
            report.error(f"$.execution_flags.{key} must be a boolean")
        if status == "complete" and flags.get(key) is not False:
            report.error(f"complete ATOM-008 package requires $.execution_flags.{key}=false")


def validate_nodes(
    problem_map: dict[str, Any], status: str, report: Report
) -> tuple[set[str], dict[str, dict[str, Any]]]:
    nodes = require_list(problem_map, "nodes", "$.problem_map", report)
    node_ids: set[str] = set()
    by_id: dict[str, dict[str, Any]] = {}
    if not nodes:
        report.error("$.problem_map.nodes must contain at least one node")
    if status == "complete" and len(nodes) < 2:
        report.error("complete decomposition requires a core and at least one distinct branch node")
    for index, node in enumerate(nodes):
        path = f"$.problem_map.nodes[{index}]"
        if not isinstance(node, dict):
            report.error(f"{path} must be an object")
            continue
        node_id = require_text(node, "id", path, report)
        statement = require_text(node, "statement", path, report)
        node_type = node.get("type")
        epistemic = node.get("epistemic_status")
        if node_type not in ALLOWED_NODE_TYPES:
            report.error(f"{path}.type must be one of {sorted(ALLOWED_NODE_TYPES)}")
        if epistemic not in ALLOWED_EPISTEMIC_STATUSES:
            report.error(f"{path}.epistemic_status must be one of {sorted(ALLOWED_EPISTEMIC_STATUSES)}")
        source_refs = node.get("source_refs")
        if not isinstance(source_refs, list):
            report.error(f"{path}.source_refs must be an array")
            source_refs = []
        if epistemic in {"confirmed_fact", "source_claim"} and not source_refs:
            report.error(f"{path}: confirmed fact or source claim requires source_refs")
        require_text(node, "scope", path, report)
        if node.get("human_review_status") not in ALLOWED_APPROVALS:
            report.error(f"{path}.human_review_status must be one of {sorted(ALLOWED_APPROVALS)}")
        if node_id in node_ids:
            report.error(f"duplicate node id: {node_id}")
        if statement.lower().strip().startswith(SOLUTION_PREFIXES):
            report.warn(f"{path}.statement may describe absence or choice of a solution rather than a problem state")
        node_ids.add(node_id)
        by_id[node_id] = node

    core_id = problem_map.get("working_core_node_id")
    if not is_nonempty(core_id):
        report.error("$.problem_map.working_core_node_id must be a non-empty string")
    elif core_id not in node_ids:
        report.error(f"$.problem_map.working_core_node_id references unknown node: {core_id}")
    elif by_id.get(core_id, {}).get("type") != "core":
        report.error("$.problem_map.working_core_node_id must reference a core node")
    return node_ids, by_id


def validate_edges(
    problem_map: dict[str, Any], node_ids: set[str], status: str, report: Report
) -> tuple[set[str], list[dict[str, Any]]]:
    raw_edges = require_list(problem_map, "edges", "$.problem_map", report)
    edge_ids: set[str] = set()
    edges: list[dict[str, Any]] = []
    if status == "complete" and not raw_edges:
        report.error("complete decomposition requires at least one typed edge")
    for index, edge in enumerate(raw_edges):
        path = f"$.problem_map.edges[{index}]"
        if not isinstance(edge, dict):
            report.error(f"{path} must be an object")
            continue
        edge_id = require_text(edge, "id", path, report)
        source = require_text(edge, "source_node_id", path, report)
        target = require_text(edge, "target_node_id", path, report)
        edge_type = edge.get("type")
        epistemic = edge.get("epistemic_status")
        if source and source not in node_ids:
            report.error(f"{path}.source_node_id references unknown node: {source}")
        if target and target not in node_ids:
            report.error(f"{path}.target_node_id references unknown node: {target}")
        if source and source == target:
            report.error(f"{path} must not be a self-loop")
        if edge_id in edge_ids:
            report.error(f"duplicate edge id: {edge_id}")
        if edge_type not in ALLOWED_EDGE_TYPES:
            report.error(f"{path}.type must be one of {sorted(ALLOWED_EDGE_TYPES)}")
        if epistemic not in ALLOWED_EPISTEMIC_STATUSES:
            report.error(f"{path}.epistemic_status must be one of {sorted(ALLOWED_EPISTEMIC_STATUSES)}")
        require_text(edge, "basis", path, report)
        source_refs = edge.get("source_refs")
        if not isinstance(source_refs, list):
            report.error(f"{path}.source_refs must be an array")
            source_refs = []
        verification = edge.get("verification_status")
        if verification not in ALLOWED_VERIFICATION_STATUSES:
            report.error(f"{path}.verification_status must be one of {sorted(ALLOWED_VERIFICATION_STATUSES)}")
        if edge_type in CAUSAL_EDGE_TYPES:
            require_text(edge, "alternative_explanation", path, report)
            imported_ref = edge.get("imported_verified_result_ref")
            if epistemic == "confirmed_fact" and not is_nonempty(imported_ref):
                report.error(f"{path}: confirmed causal relation requires imported_verified_result_ref")
            if verification == "verified" and not is_nonempty(imported_ref):
                report.error(f"{path}: verified causal relation requires imported_verified_result_ref")
        if epistemic in {"confirmed_fact", "source_claim"} and not source_refs:
            report.error(f"{path}: confirmed fact or source claim requires source_refs")
        edge_ids.add(edge_id)
        edges.append(edge)
    return edge_ids, edges


def validate_problem_map(
    data: dict[str, Any], status: str, report: Report
) -> tuple[dict[str, Any], set[str]]:
    problem_map = require_mapping(data, "problem_map", "$", report)
    artifact_id = require_text(problem_map, "artifact_id", "$.problem_map", report)
    validate_prefix(artifact_id, "АРТ-105", "$.problem_map.artifact_id", report)
    require_text(problem_map, "version", "$.problem_map", report)
    if problem_map.get("source_of_truth") != "typed_map":
        report.error("$.problem_map.source_of_truth must equal 'typed_map'")
    if problem_map.get("mode") not in ALLOWED_MODES:
        report.error(f"$.problem_map.mode must be one of {sorted(ALLOWED_MODES)}")
    require_text(problem_map, "boundary", "$.problem_map", report)
    node_ids, _ = validate_nodes(problem_map, status, report)
    edge_ids, _ = validate_edges(problem_map, node_ids, status, report)
    for key in ("derived_views", "excluded_branches", "change_log"):
        if not isinstance(problem_map.get(key), list):
            report.error(f"$.problem_map.{key} must be an array")
    if status == "complete" and not problem_map.get("derived_views"):
        report.error("complete package requires at least one derived tree view")
    return problem_map, node_ids | edge_ids


def validate_branch_registry(
    data: dict[str, Any],
    status: str,
    item_ids: set[str],
    problem_map: dict[str, Any],
    report: Report,
) -> None:
    registry = require_mapping(data, "branch_registry", "$", report)
    artifact_id = require_text(registry, "artifact_id", "$.branch_registry", report)
    validate_prefix(artifact_id, "АРТ-106", "$.branch_registry.artifact_id", report)
    require_text(registry, "version", "$.branch_registry", report)
    require_text(registry, "map_ref", "$.branch_registry", report)
    entries = require_list(registry, "entries", "$.branch_registry", report)
    entry_ids: set[str] = set()
    referenced: set[str] = set()
    for index, entry in enumerate(entries):
        path = f"$.branch_registry.entries[{index}]"
        if not isinstance(entry, dict):
            report.error(f"{path} must be an object")
            continue
        entry_id = require_text(entry, "id", path, report)
        item_ref = require_text(entry, "item_ref", path, report)
        for key in (
            "statement",
            "what_is_known",
            "what_is_unknown",
            "decision_relevance",
            "confirming_or_weakening_evidence",
            "required_input_or_decision",
            "recommended_route",
        ):
            require_text(entry, key, path, report)
        if entry.get("epistemic_status") not in ALLOWED_EPISTEMIC_STATUSES:
            report.error(f"{path}.epistemic_status must be one of {sorted(ALLOWED_EPISTEMIC_STATUSES)}")
        if item_ref and item_ref not in item_ids:
            report.error(f"{path}.item_ref references unknown node or edge: {item_ref}")
        if not isinstance(entry.get("dependencies"), list):
            report.error(f"{path}.dependencies must be an array")
        if not isinstance(entry.get("blocking"), bool):
            report.error(f"{path}.blocking must be a boolean")
        if entry.get("human_review_status") not in ALLOWED_APPROVALS:
            report.error(f"{path}.human_review_status must be one of {sorted(ALLOWED_APPROVALS)}")
        if entry_id in entry_ids:
            report.error(f"duplicate branch registry id: {entry_id}")
        entry_ids.add(entry_id)
        referenced.add(item_ref)

    unresolved = {
        node.get("id")
        for node in problem_map.get("nodes", [])
        if isinstance(node, dict) and node.get("epistemic_status") in {"unknown", "disputed"}
    }
    unresolved |= {
        edge.get("id")
        for edge in problem_map.get("edges", [])
        if isinstance(edge, dict) and edge.get("epistemic_status") in {"unknown", "disputed"}
    }
    missing = sorted(item for item in unresolved if item and item not in referenced)
    if status == "complete" and missing:
        report.error(f"complete package requires ART-106 entries for unresolved items: {missing}")


def validate_handoff(
    data: dict[str, Any],
    status: str,
    input_data: dict[str, Any],
    problem_map: dict[str, Any],
    report: Report,
) -> None:
    handoff = require_mapping(data, "handoff", "$", report)
    artifact_id = require_text(handoff, "artifact_id", "$.handoff", report)
    validate_prefix(artifact_id, "АРТ-107", "$.handoff.artifact_id", report)
    for key in (
        "version",
        "map_ref",
        "branch_registry_ref",
        "original_statement",
        "working_core",
        "boundary",
        "summary",
    ):
        require_text(handoff, key, "$.handoff", report)
    if handoff.get("original_statement") != input_data.get("original_statement"):
        report.error("$.handoff.original_statement must exactly preserve $.input.original_statement")
    core_id = problem_map.get("working_core_node_id")
    core_statement = next(
        (
            node.get("statement")
            for node in problem_map.get("nodes", [])
            if isinstance(node, dict) and node.get("id") == core_id
        ),
        None,
    )
    if core_statement and handoff.get("working_core") != core_statement:
        report.error("$.handoff.working_core must match the working core node statement")
    list_fields = (
        "confirmed_elements",
        "hypotheses",
        "assumptions",
        "unknowns",
        "disagreements",
        "cross_links_and_cycles",
        "explicit_non_actions",
        "questions_to_owner",
        "recommended_routes",
        "material_changes",
    )
    for key in list_fields:
        if not isinstance(handoff.get(key), list):
            report.error(f"$.handoff.{key} must be an array")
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
    if data.get("atom_id") != "008":
        report.error("$.atom_id must equal '008'")
    require_text(data, "decomposition_id", "$", report)
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = ""
    input_data = validate_input(data, status, report)
    validate_checkpoints(data, status, report)
    validate_execution_flags(data, status, report)
    problem_map, item_ids = validate_problem_map(data, status, report)
    validate_branch_registry(data, status, item_ids, problem_map, report)
    validate_handoff(data, status, input_data, problem_map, report)
    validate_quality(data, status, report)
    for key in ("limitations", "sources"):
        if not isinstance(data.get(key), list):
            report.error(f"$.{key} must be an array")

    rendered = json.dumps(data, ensure_ascii=False).lower()
    overclaims = (
        "дерево доказывает причин",
        "карта доказывает причин",
        "единственная истинная корневая причина",
        "причинность доказана деревом",
    )
    if any(term in rendered for term in overclaims):
        report.warn("package may overstate problem decomposition as causal proof")
    if re.search(r"(?:ровно|обязательно)\s+\d+\s+(?:уровн|почему)", rendered):
        report.warn("package may impose a universal depth or fixed number of why-iterations")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to the ATOM-008 JSON package")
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
