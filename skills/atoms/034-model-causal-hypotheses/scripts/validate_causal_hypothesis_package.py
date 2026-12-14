#!/usr/bin/env python3
"""Validate a machine-readable ATOM-034 causal-hypothesis package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying", "blocked_scope_missing", "hypothesis_only", "collecting_evidence",
    "modeling", "structural_review", "draft_pending_human_validation", "complete", "blocked",
}
ALLOWED_MODES = {
    "hypothesis_map", "dag", "candidate_cause_decomposition", "root_cause_decomposition",
}
DEPRECATED_MODES = {"root_cause_decomposition": "candidate_cause_decomposition"}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}
REQUIRED_CHECKPOINTS = {
    "focus_and_boundary", "node_semantics", "critical_edges", "evidence_status", "final_use",
}
ALLOWED_EDGE_STATUSES = {"hypothesis", "supported", "contradictory", "unresolved"}
ALLOWED_EVIDENCE_TYPES = {
    "experiment", "quasi_experiment", "longitudinal", "mechanism", "process_tracing",
    "observational_association", "expert_judgment", "assumption", "mixed",
}
ALLOWED_CHECK_RESULTS = {"passed", "failed", "pending", "not_applicable"}
REQUIRED_STRUCTURAL_CHECKS = {
    "duplicates", "granularity", "temporal_order", "reverse_causality", "common_causes",
    "competing_structures", "cycle_semantics", "traceability",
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


def validate_checkpoints(data: dict[str, Any], status: str, report: Report) -> None:
    checkpoints = require_mapping(data, "human_checkpoints", "$", report)
    for key in REQUIRED_CHECKPOINTS:
        value = checkpoints.get(key)
        if value not in ALLOWED_APPROVALS:
            report.error(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")
        if status == "complete" and value not in {"approved", "not_applicable"}:
            report.error(f"complete package requires approved or not_applicable checkpoint: {key}")


def validate_nodes(model: dict[str, Any], report: Report) -> set[str]:
    nodes = require_list(model, "nodes", "$.model", report)
    node_ids: set[str] = set()
    if not nodes:
        report.error("$.model.nodes must contain at least one node")
    for index, node in enumerate(nodes):
        path = f"$.model.nodes[{index}]"
        if not isinstance(node, dict):
            report.error(f"{path} must be an object")
            continue
        node_id = require_text(node, "id", path, report)
        for key in ("name", "definition", "type", "observability"):
            require_text(node, key, path, report)
        if not isinstance(node.get("source_refs"), list):
            report.error(f"{path}.source_refs must be an array")
        if node_id in node_ids:
            report.error(f"duplicate node id: {node_id}")
        node_ids.add(node_id)
    focal = model.get("focal_outcome_node_id")
    if not is_nonempty(focal):
        report.error("$.model.focal_outcome_node_id must be a non-empty string")
    elif focal not in node_ids:
        report.error(f"$.model.focal_outcome_node_id references unknown node: {focal}")
    return node_ids


def validate_review_object(
    edge: dict[str, Any], key: str, path: str, report: Report, require_candidates: bool = False
) -> None:
    review = edge.get(key)
    if not isinstance(review, dict):
        report.error(f"{path}.{key} must be an object")
        return
    if not isinstance(review.get("considered"), bool):
        report.error(f"{path}.{key}.considered must be a boolean")
    require_text(review, "notes", f"{path}.{key}", report)
    if require_candidates and not isinstance(review.get("candidates"), list):
        report.error(f"{path}.{key}.candidates must be an array")


def validate_edges(
    model: dict[str, Any], node_ids: set[str], status: str, report: Report
) -> list[dict[str, Any]]:
    raw_edges = require_list(model, "edges", "$.model", report)
    edges: list[dict[str, Any]] = []
    edge_ids: set[str] = set()
    if status == "complete" and not raw_edges:
        report.error("complete package requires at least one causal edge")
    for index, edge in enumerate(raw_edges):
        path = f"$.model.edges[{index}]"
        if not isinstance(edge, dict):
            report.error(f"{path} must be an object")
            continue
        edge_id = require_text(edge, "id", path, report)
        source = require_text(edge, "source_node_id", path, report)
        target = require_text(edge, "target_node_id", path, report)
        for key in ("claim", "mechanism", "temporal_order", "uncertainty", "owner"):
            require_text(edge, key, path, report)
        if source and source not in node_ids:
            report.error(f"{path}.source_node_id references unknown node: {source}")
        if target and target not in node_ids:
            report.error(f"{path}.target_node_id references unknown node: {target}")
        if source and source == target:
            report.error(f"{path} must not be a self-loop")
        if edge_id in edge_ids:
            report.error(f"duplicate edge id: {edge_id}")
        edge_ids.add(edge_id)

        evidence_type = edge.get("evidence_type")
        if evidence_type not in ALLOWED_EVIDENCE_TYPES:
            report.error(f"{path}.evidence_type must be one of {sorted(ALLOWED_EVIDENCE_TYPES)}")
        if not isinstance(edge.get("evidence_refs"), list):
            report.error(f"{path}.evidence_refs must be an array")
        if edge.get("status") not in ALLOWED_EDGE_STATUSES:
            report.error(f"{path}.status must be one of {sorted(ALLOWED_EDGE_STATUSES)}")
        if not isinstance(edge.get("critical"), bool):
            report.error(f"{path}.critical must be a boolean")
        if not isinstance(edge.get("alternatives"), list):
            report.error(f"{path}.alternatives must be an array")
        validate_review_object(edge, "reverse_causality", path, report)
        validate_review_object(edge, "common_cause_check", path, report, require_candidates=True)

        sign = edge.get("sign")
        if sign not in {None, "positive", "negative", "unknown"}:
            report.error(f"{path}.sign must be null, positive, negative, or unknown")
        if sign in {"positive", "negative"} and not is_nonempty(edge.get("sign_rationale")):
            report.error(f"{path}.sign_rationale is required when sign is assigned")
        if edge.get("delay") not in {None, ""} and not is_nonempty(edge.get("delay_rationale")):
            report.error(f"{path}.delay_rationale is required when delay is assigned")

        if status == "complete" and edge.get("critical") is True:
            if edge.get("reverse_causality", {}).get("considered") is not True:
                report.error(f"{path}: complete critical edge requires reverse causality review")
            if edge.get("common_cause_check", {}).get("considered") is not True:
                report.error(f"{path}: complete critical edge requires common cause review")
            if not edge.get("alternatives"):
                report.error(f"{path}: complete critical edge requires at least one alternative")
            if not edge.get("evidence_refs") and evidence_type != "assumption":
                report.error(f"{path}: complete critical edge requires evidence refs or assumption status")
        edges.append(edge)
    return edges


def path_exists(start: str, goal: str, adjacency: dict[str, list[str]]) -> bool:
    stack = [start]
    visited: set[str] = set()
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        if node in visited:
            continue
        visited.add(node)
        stack.extend(adjacency.get(node, []))
    return False


def validate_cycles(model: dict[str, Any], edges: list[dict[str, Any]], report: Report) -> None:
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        source, target = edge.get("source_node_id"), edge.get("target_node_id")
        if is_nonempty(source) and is_nonempty(target):
            adjacency.setdefault(source, []).append(target)
    cyclic_edges: list[dict[str, Any]] = []
    for edge in edges:
        source, target = edge.get("source_node_id"), edge.get("target_node_id")
        reduced = {key: list(values) for key, values in adjacency.items()}
        if source in reduced and target in reduced[source]:
            reduced[source].remove(target)
        if is_nonempty(source) and is_nonempty(target) and path_exists(target, source, reduced):
            cyclic_edges.append(edge)
    if model.get("mode") == "dag" and cyclic_edges:
        report.error("$.model.mode is dag but directed cycles exist")
    if model.get("mode") != "dag":
        for edge in cyclic_edges:
            if not is_nonempty(edge.get("feedback_time_logic")):
                report.error(f"cycle edge {edge.get('id', '<unknown>')} requires feedback_time_logic")


def validate_structural_checks(data: dict[str, Any], status: str, report: Report) -> None:
    checks = require_mapping(data, "structural_checks", "$", report)
    for key in REQUIRED_STRUCTURAL_CHECKS:
        value = checks.get(key)
        if value not in ALLOWED_CHECK_RESULTS:
            report.error(f"$.structural_checks.{key} must be one of {sorted(ALLOWED_CHECK_RESULTS)}")
        if status == "complete" and value not in {"passed", "not_applicable"}:
            report.error(f"complete package requires passed or not_applicable structural check: {key}")


def validate(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$ must be a JSON object")
        return report
    if data.get("atom_id") != "034":
        report.error("$.atom_id must equal '034'")
    for key in ("analysis_id", "causal_question", "decision_use", "owner"):
        require_text(data, key, "$", report)
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = ""
    validate_checkpoints(data, status, report)
    for key in ("observations", "associations", "assumptions"):
        if not isinstance(data.get(key), list):
            report.error(f"$.{key} must be an array")

    model = require_mapping(data, "model", "$", report)
    for key in ("id", "version", "purpose", "context", "boundary", "time_scale", "unit_of_analysis"):
        require_text(model, key, "$.model", report)
    mode = model.get("mode")
    if mode not in ALLOWED_MODES:
        report.error(f"$.model.mode must be one of {sorted(ALLOWED_MODES)}")
    elif mode in DEPRECATED_MODES:
        report.warn(
            f"$.model.mode '{mode}' is deprecated; migrate to '{DEPRECATED_MODES[mode]}'"
        )
    node_ids = validate_nodes(model, report)
    edges = validate_edges(model, node_ids, status, report)
    validate_cycles(model, edges, report)
    for key in ("hidden_factors", "conflicts", "derived_views"):
        if not isinstance(model.get(key), list):
            report.error(f"$.model.{key} must be an array")

    validate_structural_checks(data, status, report)
    list_fields = (
        "critical_mechanisms", "candidate_root_causes", "competing_structures", "expert_review",
        "falsification_plan", "limitations", "forbidden_claims", "routing", "sources",
    )
    for key in list_fields:
        if not isinstance(data.get(key), list):
            report.error(f"$.{key} must be an array")
    if status == "complete":
        if not data.get("competing_structures"):
            report.error("complete package requires at least one competing structure")
        if not data.get("falsification_plan"):
            report.error("complete package requires a falsification plan")
        if not data.get("routing"):
            report.error("complete package requires an explicit next route or stop decision")
        if not data.get("forbidden_claims"):
            report.error("complete package requires explicit forbidden causal overclaims")

    rendered = json.dumps(data, ensure_ascii=False).lower()
    if any(term in rendered for term in ("причинность доказана", "граф доказывает", "causality is proven")):
        report.warn("package may overstate a causal hypothesis as proven causality")
    if any(term in rendered for term in (
        "единственная истинная корневая причина",
        "единственная доказанная корневая причина",
        "ровно пять почему обязательны",
        "пятая итерация доказывает",
    )):
        report.warn(
            "package may misuse 5 Whys or overstate a candidate as a unique proven root cause"
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Path to the ATOM-034 JSON package")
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
