#!/usr/bin/env python3
"""Validate a machine-readable ATOM-038 package (ART-045/046/047)."""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


VERSION = "0.2.0"
STATUSES = {
    "qualifying",
    "modeling",
    "computing",
    "draft_pending_human_validation",
    "complete",
    "complete_no_stable_findings",
    "blocked",
}
FULL_PACKAGE_STATUSES = {
    "draft_pending_human_validation",
    "complete",
    "complete_no_stable_findings",
}
MODES = {"structural_relational", "observed_flow", "mixed_explicit_layers"}
SEMANTIC_KINDS = {"relation", "observed_flow", "event"}
CLAIM_CLASSES = {"observed_structure", "structural_interpretation", "hypothesis"}
STABILITY = {
    "not_tested",
    "stable_within_tested_variants",
    "partially_stable",
    "unstable",
    "not_applicable",
}
OBJECT_TYPES = {"node", "edge", "network", "component", "community", "layer"}
HUMAN_STATUSES = {"not_requested", "pending", "partially_validated", "validated", "needs_revision"}
PATH_ROLES = {"distance", "explicit_path_cost", "not_a_distance", "not_for_paths"}
ROUTE_ATOM = re.compile(r"^(?:\d{3}|external:[a-z0-9-]+)$")
CAUSAL_OR_VALUE_LANGUAGE = re.compile(
    r"(?:доказыва(?:ет|ют)|вызыва(?:ет|ют)|причин|сам(?:ый|ая|ое)\s+влиятель|"
    r"фактическ(?:ий|ая|ое)\s+контрол|истинн(?:ое|ая|ый)\s+сообществ|"
    r"best\s+intervention|proves?\s+(?:influence|caus)|causes?|true\s+communit)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Issue:
    severity: str
    path: str
    message: str


class Validator:
    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def error(self, path: str, message: str) -> None:
        self.issues.append(Issue("ERROR", path, message))

    def warn(self, path: str, message: str) -> None:
        self.issues.append(Issue("WARNING", path, message))

    def obj(self, parent: dict[str, Any], key: str, path: str, required: bool = True) -> dict[str, Any]:
        value = parent.get(key)
        if value is None and not required:
            return {}
        if not isinstance(value, dict):
            self.error(path, "must be an object")
            return {}
        return value

    def array(self, parent: dict[str, Any], key: str, path: str, required: bool = True) -> list[Any]:
        value = parent.get(key)
        if value is None and not required:
            return []
        if not isinstance(value, list):
            self.error(path, "must be an array")
            return []
        return value

    def text(self, parent: dict[str, Any], key: str, path: str, required: bool = True) -> str:
        value = parent.get(key)
        if value is None and not required:
            return ""
        if not isinstance(value, str) or not value.strip():
            self.error(path, "must be a non-empty string")
            return ""
        return value.strip()

    def boolean(self, parent: dict[str, Any], key: str, path: str, required: bool = True) -> bool | None:
        value = parent.get(key)
        if value is None and not required:
            return None
        if not isinstance(value, bool):
            self.error(path, "must be boolean")
            return None
        return value

    def unique_objects(self, rows: list[Any], path: str) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for index, value in enumerate(rows):
            item_path = f"{path}[{index}]"
            if not isinstance(value, dict):
                self.error(item_path, "must be an object")
                continue
            item_id = value.get("id")
            if not isinstance(item_id, str) or not item_id.strip():
                self.error(f"{item_path}.id", "must be a non-empty string")
                continue
            if item_id in result:
                self.error(f"{item_path}.id", f"duplicate id: {item_id}")
            result[item_id] = value
        return result


def validate(package: Any) -> list[Issue]:
    v = Validator()
    if not isinstance(package, dict):
        return [Issue("ERROR", "$", "root JSON value must be an object")]

    if package.get("atom") != "038":
        v.error("$.atom", 'must equal "038"')
    v.text(package, "schema_version", "$.schema_version")
    v.text(package, "analysis_id", "$.analysis_id")
    status = v.text(package, "status", "$.status")
    if status and status not in STATUSES:
        v.error("$.status", f"unsupported status: {status}")
    mode = v.text(package, "mode", "$.mode", required=status != "blocked")
    if mode and mode not in MODES:
        v.error("$.mode", f"unsupported mode: {mode}")

    question = v.obj(package, "question", "$.question")
    for key in ["research_question", "supported_decision", "intended_user", "unit_of_analysis"]:
        v.text(question, key, f"$.question.{key}")
    forbidden = v.array(question, "forbidden_interpretations", "$.question.forbidden_interpretations")
    if not forbidden:
        v.error("$.question.forbidden_interpretations", "must name at least one forbidden interpretation")

    data_contract = v.obj(package, "data_contract", "$.data_contract")
    source_refs = v.array(data_contract, "source_refs", "$.data_contract.source_refs")
    if status != "blocked" and not source_refs:
        v.error("$.data_contract.source_refs", "must contain at least one traceable source")
    authorization = v.text(data_contract, "authorization_status", "$.data_contract.authorization_status")
    if authorization not in {"confirmed", "limited", "pending", "denied", "unknown"}:
        v.error("$.data_contract.authorization_status", "must be confirmed, limited, pending, denied, or unknown")
    if authorization in {"pending", "denied", "unknown"} and status not in {"qualifying", "blocked"}:
        v.error("$.data_contract.authorization_status", "unconfirmed rights require qualifying or blocked status")
    v.text(data_contract, "coverage", "$.data_contract.coverage")
    v.array(data_contract, "missingness", "$.data_contract.missingness")
    v.text(data_contract, "sensitive_data_handling", "$.data_contract.sensitive_data_handling")

    limitations = v.array(package, "limitations", "$.limitations")
    if not limitations:
        v.error("$.limitations", "must contain explicit interpretation limits")
    routes = validate_routes(v, package.get("routes"), "$.routes", required=False)

    human = v.obj(package, "human_validation", "$.human_validation")
    human_status = v.text(human, "status", "$.human_validation.status")
    if human_status and human_status not in HUMAN_STATUSES:
        v.error("$.human_validation.status", f"unsupported human validation status: {human_status}")
    human_flags: dict[str, bool | None] = {}
    for key in [
        "boundary_confirmed",
        "semantics_confirmed",
        "aggregation_confirmed",
        "rights_confirmed",
        "critical_interpretations_reviewed",
    ]:
        human_flags[key] = v.boolean(human, key, f"$.human_validation.{key}")
    v.text(human, "reviewer", "$.human_validation.reviewer", required=False)
    v.array(human, "decisions", "$.human_validation.decisions")

    if status == "blocked":
        blockers = v.array(package, "blockers", "$.blockers")
        if not blockers:
            v.error("$.blockers", "blocked package must name blockers")
        if not routes:
            v.warn("$.routes", "blocked package should state a recovery route")
        return sorted(v.issues, key=lambda issue: (issue.severity != "ERROR", issue.path, issue.message))

    full = status in FULL_PACKAGE_STATUSES
    model = v.obj(package, "art_045", "$.art_045", required=full or "art_045" in package)
    model_info = validate_model(v, model, mode) if model else ({}, {}, {}, "")
    node_index, edge_index, edge_type_index, model_version = model_info

    registry = v.obj(package, "art_046", "$.art_046", required=full or "art_046" in package)
    metric_ids = validate_metrics(
        v, registry, node_index, edge_index, edge_type_index, model_version
    ) if registry else set()

    findings = validate_findings(v, package.get("findings"), metric_ids)
    sensitivity_ids, sensitivity_finding_refs = validate_sensitivity(
        v, package.get("sensitivity_tests"), {item.get("finding_id") for item in findings}
    )
    _ = sensitivity_ids

    for index, finding in enumerate(findings):
        finding_id = finding.get("finding_id")
        criticality = finding.get("criticality")
        stability = finding.get("stability_status")
        if criticality == "high" and finding_id not in sensitivity_finding_refs:
            v.error(
                f"$.findings[{index}]",
                "high-criticality finding must be covered by a sensitivity test",
            )
        elif stability in {"stable_within_tested_variants", "partially_stable", "unstable"} and finding_id not in sensitivity_finding_refs:
            v.error(
                f"$.findings[{index}].stability_status",
                "tested stability status requires a sensitivity test reference",
            )
        elif stability == "not_tested" and criticality in {"high", "medium"}:
            v.warn(
                f"$.findings[{index}].stability_status",
                "material finding has not been tested for sensitivity",
            )

    handoff = v.obj(package, "art_047", "$.art_047", required=full or "art_047" in package)
    if handoff:
        if v.text(handoff, "artifact_id", "$.art_047.artifact_id") != "ART-047":
            v.error("$.art_047.artifact_id", 'must equal "ART-047"')
        v.text(handoff, "package_version", "$.art_047.package_version")
        v.array(handoff, "generated_views", "$.art_047.generated_views")
        v.text(handoff, "summary", "$.art_047.summary")

    if full and not model:
        v.error("$.art_045", "full package status requires ART-045")
    if full and not registry:
        v.error("$.art_046", "full package status requires ART-046")
    if full and not handoff:
        v.error("$.art_047", "full package status requires ART-047")
    if full and not metric_ids:
        v.error("$.art_046.metrics", "full package must contain reproducible metrics")

    if status in {"complete", "complete_no_stable_findings"}:
        if human_status != "validated" or not all(flag is True for flag in human_flags.values()):
            v.error("$.human_validation", "complete status requires validated human checkpoint and all confirmation flags true")
        if any(item.get("interpretation_status") == "pending_human_validation" for item in findings):
            v.error("$.findings", "complete status cannot contain pending human interpretations")
    if status == "complete_no_stable_findings" and any(
        item.get("stability_status") == "stable_within_tested_variants" for item in findings
    ):
        v.error("$.status", "complete_no_stable_findings conflicts with a stable finding")
    if status == "draft_pending_human_validation" and human_status == "validated":
        v.warn("$.status", "human validation is complete; review whether status should advance")

    if mode == "observed_flow" and model and not any(
        item.get("semantic_kind") == "observed_flow" for item in edge_type_index.values()
    ):
        v.error("$.mode", "observed_flow mode requires at least one observed_flow edge type")
    if mode == "structural_relational" and model and not any(
        item.get("semantic_kind") == "relation" for item in edge_type_index.values()
    ):
        v.error("$.mode", "structural_relational mode requires at least one relation edge type")
    if mode == "mixed_explicit_layers" and model:
        kinds = {item.get("semantic_kind") for item in edge_type_index.values()}
        if not {"relation", "observed_flow"}.issubset(kinds):
            v.error("$.mode", "mixed_explicit_layers requires separate relation and observed_flow edge types")

    return sorted(v.issues, key=lambda issue: (issue.severity != "ERROR", issue.path, issue.message))


def validate_routes(v: Validator, raw: Any, path: str, required: bool) -> list[dict[str, Any]]:
    if raw is None and not required:
        return []
    if not isinstance(raw, list):
        v.error(path, "must be an array")
        return []
    result: list[dict[str, Any]] = []
    for index, value in enumerate(raw):
        item_path = f"{path}[{index}]"
        if not isinstance(value, dict):
            v.error(item_path, "route must be an object")
            continue
        atom = v.text(value, "atom", f"{item_path}.atom")
        if atom and not ROUTE_ATOM.fullmatch(atom):
            v.error(f"{item_path}.atom", "must be a three-digit atom or external:<name>")
        v.text(value, "reason", f"{item_path}.reason")
        if "inputs" in value:
            v.array(value, "inputs", f"{item_path}.inputs")
        if "expected_output" in value:
            v.text(value, "expected_output", f"{item_path}.expected_output")
        result.append(value)
    return result


def validate_model(
    v: Validator, model: dict[str, Any], mode: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]], str]:
    if v.text(model, "artifact_id", "$.art_045.artifact_id") != "ART-045":
        v.error("$.art_045.artifact_id", 'must equal "ART-045"')
    v.text(model, "model_id", "$.art_045.model_id")
    version = v.text(model, "version", "$.art_045.version")
    boundary = v.obj(model, "boundary", "$.art_045.boundary")
    for key in ["inclusion_rule", "time_window", "context"]:
        v.text(boundary, key, f"$.art_045.boundary.{key}")
    v.array(boundary, "exclusion_rules", "$.art_045.boundary.exclusion_rules")
    alternatives = v.array(boundary, "alternative_boundaries", "$.art_045.boundary.alternative_boundaries")
    if not alternatives:
        v.warn("$.art_045.boundary.alternative_boundaries", "no alternative boundary is documented")
    v.text(model, "unit_of_analysis", "$.art_045.unit_of_analysis")

    node_types = v.unique_objects(v.array(model, "node_types", "$.art_045.node_types"), "$.art_045.node_types")
    nodes = v.unique_objects(v.array(model, "nodes", "$.art_045.nodes"), "$.art_045.nodes")
    edge_types = v.unique_objects(v.array(model, "edge_types", "$.art_045.edge_types"), "$.art_045.edge_types")
    edges = v.unique_objects(v.array(model, "edges", "$.art_045.edges"), "$.art_045.edges")
    if not node_types or not nodes or not edge_types:
        v.error("$.art_045", "node types, nodes, and edge types must not be empty")

    for node_id, node in nodes.items():
        node_type = v.text(node, "type", f"$.art_045.nodes[{node_id}].type")
        if node_type and node_type not in node_types:
            v.error(f"$.art_045.nodes[{node_id}].type", f"unknown node type: {node_type}")
        refs = v.array(node, "source_refs", f"$.art_045.nodes[{node_id}].source_refs")
        if not refs:
            v.error(f"$.art_045.nodes[{node_id}].source_refs", "node must have provenance")

    for edge_type_id, spec in edge_types.items():
        semantic_kind = v.text(spec, "semantic_kind", f"$.art_045.edge_types[{edge_type_id}].semantic_kind")
        if semantic_kind and semantic_kind not in SEMANTIC_KINDS:
            v.error(f"$.art_045.edge_types[{edge_type_id}].semantic_kind", f"unsupported semantic kind: {semantic_kind}")
        v.text(spec, "name", f"$.art_045.edge_types[{edge_type_id}].name")
        v.boolean(spec, "directed", f"$.art_045.edge_types[{edge_type_id}].directed")
        v.boolean(spec, "allow_self_loops", f"$.art_045.edge_types[{edge_type_id}].allow_self_loops")
        v.boolean(spec, "allow_multiedges", f"$.art_045.edge_types[{edge_type_id}].allow_multiedges")
        v.text(spec, "layer", f"$.art_045.edge_types[{edge_type_id}].layer")
        source_node_types = v.array(
            spec, "source_node_types",
            f"$.art_045.edge_types[{edge_type_id}].source_node_types", required=False,
        )
        target_node_types = v.array(
            spec, "target_node_types",
            f"$.art_045.edge_types[{edge_type_id}].target_node_types", required=False,
        )
        if bool(source_node_types) != bool(target_node_types):
            v.error(
                f"$.art_045.edge_types[{edge_type_id}]",
                "source_node_types and target_node_types must be declared together",
            )
        for side, values in (("source_node_types", source_node_types), ("target_node_types", target_node_types)):
            for index, node_type_id in enumerate(values):
                if not isinstance(node_type_id, str) or not node_type_id.strip():
                    v.error(
                        f"$.art_045.edge_types[{edge_type_id}].{side}[{index}]",
                        "must be a non-empty node type id",
                    )
                elif node_type_id not in node_types:
                    v.error(
                        f"$.art_045.edge_types[{edge_type_id}].{side}[{index}]",
                        f"unknown node type: {node_type_id}",
                    )
        if len(node_types) > 1 and not source_node_types and not target_node_types:
            v.warn(
                f"$.art_045.edge_types[{edge_type_id}]",
                "multi-type model should declare source_node_types and target_node_types to prevent false density and isolate calculations",
            )
        weight = v.obj(spec, "weight", f"$.art_045.edge_types[{edge_type_id}].weight")
        present = v.boolean(weight, "present", f"$.art_045.edge_types[{edge_type_id}].weight.present")
        if present:
            v.text(weight, "meaning", f"$.art_045.edge_types[{edge_type_id}].weight.meaning")
            v.text(weight, "unit", f"$.art_045.edge_types[{edge_type_id}].weight.unit")
        path_role = v.text(weight, "path_role", f"$.art_045.edge_types[{edge_type_id}].weight.path_role")
        if path_role and path_role not in PATH_ROLES:
            v.error(f"$.art_045.edge_types[{edge_type_id}].weight.path_role", f"unsupported path role: {path_role}")

    duplicate_keys: dict[tuple[Any, ...], str] = {}
    for edge_id, edge in edges.items():
        source = v.text(edge, "source", f"$.art_045.edges[{edge_id}].source")
        target = v.text(edge, "target", f"$.art_045.edges[{edge_id}].target")
        edge_type_id = v.text(edge, "type", f"$.art_045.edges[{edge_id}].type")
        if source and source not in nodes:
            v.error(f"$.art_045.edges[{edge_id}].source", f"unknown node: {source}")
        if target and target not in nodes:
            v.error(f"$.art_045.edges[{edge_id}].target", f"unknown node: {target}")
        spec = edge_types.get(edge_type_id, {})
        if edge_type_id and not spec:
            v.error(f"$.art_045.edges[{edge_id}].type", f"unknown edge type: {edge_type_id}")
            continue
        source_node_types = spec.get("source_node_types")
        target_node_types = spec.get("target_node_types")
        if isinstance(source_node_types, list) and source in nodes:
            if nodes[source].get("type") not in source_node_types:
                v.error(
                    f"$.art_045.edges[{edge_id}].source",
                    "source node type is not allowed by the edge type",
                )
        if isinstance(target_node_types, list) and target in nodes:
            if nodes[target].get("type") not in target_node_types:
                v.error(
                    f"$.art_045.edges[{edge_id}].target",
                    "target node type is not allowed by the edge type",
                )
        layer = v.text(edge, "layer", f"$.art_045.edges[{edge_id}].layer")
        refs = v.array(edge, "source_refs", f"$.art_045.edges[{edge_id}].source_refs")
        if not refs:
            v.error(f"$.art_045.edges[{edge_id}].source_refs", "edge must have provenance")
        if source == target and spec.get("allow_self_loops") is False:
            v.error(f"$.art_045.edges[{edge_id}]", "self-loop is forbidden by edge type")
        weight_spec = spec.get("weight", {}) if isinstance(spec.get("weight"), dict) else {}
        raw_weight = edge.get("weight")
        if weight_spec.get("present") is True:
            if isinstance(raw_weight, bool) or not isinstance(raw_weight, (int, float)) or not math.isfinite(float(raw_weight)):
                v.error(f"$.art_045.edges[{edge_id}].weight", "weighted edge must have a finite numeric weight")
        elif raw_weight is not None:
            v.warn(f"$.art_045.edges[{edge_id}].weight", "edge has a weight although edge type declares no weight")
        if spec.get("semantic_kind") == "observed_flow" and not (edge.get("window") or edge.get("observed_at")):
            v.error(f"$.art_045.edges[{edge_id}]", "observed flow requires window or observed_at")
        directed = spec.get("directed") is True
        pair = (source, target) if directed else tuple(sorted((source, target)))
        duplicate_key = (edge_type_id, layer, edge.get("window"), pair)
        if duplicate_key in duplicate_keys and spec.get("allow_multiedges") is False:
            v.error(f"$.art_045.edges[{edge_id}]", f"parallel edge conflicts with {duplicate_keys[duplicate_key]}")
        duplicate_keys[duplicate_key] = edge_id

    for key in ["aggregation_rules", "identity_resolution", "transformations"]:
        values = v.array(model, key, f"$.art_045.{key}")
        if not values:
            v.error(f"$.art_045.{key}", "must document at least one rule or explicit no-op")
    coverage = v.obj(model, "coverage", "$.art_045.coverage")
    v.array(coverage, "known_gaps", "$.art_045.coverage.known_gaps")
    v.text(coverage, "completeness_note", "$.art_045.coverage.completeness_note")
    checks = v.obj(model, "structural_checks", "$.art_045.structural_checks")
    v.boolean(checks, "source_rows_reconciled", "$.art_045.structural_checks.source_rows_reconciled")
    v.boolean(checks, "weights_reconciled", "$.art_045.structural_checks.weights_reconciled")
    v.text(model, "code_environment", "$.art_045.code_environment")
    _ = mode
    return nodes, edges, edge_types, version


def validate_metrics(
    v: Validator,
    registry: dict[str, Any],
    nodes: dict[str, dict[str, Any]],
    edges: dict[str, dict[str, Any]],
    edge_types: dict[str, dict[str, Any]],
    model_version: str,
) -> set[str]:
    if v.text(registry, "artifact_id", "$.art_046.artifact_id") != "ART-046":
        v.error("$.art_046.artifact_id", 'must equal "ART-046"')
    v.text(registry, "registry_version", "$.art_046.registry_version")
    metrics = v.array(registry, "metrics", "$.art_046.metrics")
    result: set[str] = set()
    path_metric = re.compile(r"(?:closeness|betweenness|shortest|distance|reachability)", re.I)
    community_metric = re.compile(r"(?:community|modularity|cluster)", re.I)
    for index, value in enumerate(metrics):
        path = f"$.art_046.metrics[{index}]"
        if not isinstance(value, dict):
            v.error(path, "metric must be an object")
            continue
        metric_id = v.text(value, "metric_id", f"{path}.metric_id")
        if metric_id in result:
            v.error(f"{path}.metric_id", f"duplicate metric id: {metric_id}")
        result.add(metric_id)
        version = v.text(value, "model_version", f"{path}.model_version")
        if model_version and version and version != model_version:
            v.error(f"{path}.model_version", "must match ART-045 version")
        object_type = v.text(value, "object_type", f"{path}.object_type")
        if object_type and object_type not in OBJECT_TYPES:
            v.error(f"{path}.object_type", f"unsupported object type: {object_type}")
        object_id = v.text(value, "object_id", f"{path}.object_id")
        if object_type == "node" and object_id not in nodes:
            v.error(f"{path}.object_id", f"unknown node: {object_id}")
        if object_type == "edge" and object_id not in edges:
            v.error(f"{path}.object_id", f"unknown edge: {object_id}")
        v.text(value, "layer", f"{path}.layer")
        v.text(value, "time_window", f"{path}.time_window")
        name = v.text(value, "name", f"{path}.name")
        v.text(value, "definition", f"{path}.definition")
        metric_value = value.get("value")
        if metric_value is None or isinstance(metric_value, (dict, list)):
            v.error(f"{path}.value", "must be a scalar value")
        if isinstance(metric_value, float) and not math.isfinite(metric_value):
            v.error(f"{path}.value", "must be finite")
        v.text(value, "unit", f"{path}.unit")
        v.text(value, "implementation", f"{path}.implementation")
        parameters = v.obj(value, "parameters", f"{path}.parameters")
        limits = v.array(value, "interpretation_limits", f"{path}.interpretation_limits")
        if not limits:
            v.error(f"{path}.interpretation_limits", "must state interpretation limits")
        if path_metric.search(name):
            path_mode = parameters.get("path_mode")
            if path_mode not in {"unweighted", "weighted_explicit_cost", "temporal"}:
                v.error(f"{path}.parameters.path_mode", "path metric must declare unweighted, weighted_explicit_cost, or temporal")
            if path_mode == "weighted_explicit_cost" and not any(
                isinstance(spec.get("weight"), dict)
                and spec["weight"].get("path_role") in {"distance", "explicit_path_cost"}
                for spec in edge_types.values()
            ):
                v.error(f"{path}.parameters.path_mode", "weighted path metric has no edge type with explicit path cost")
        if community_metric.search(name):
            if not parameters.get("algorithm"):
                v.error(f"{path}.parameters.algorithm", "community result must name algorithm")
            if not ("resolution" in parameters or "quality_function" in parameters):
                v.warn(path, "community result should preserve resolution or quality function")
    return result


def validate_findings(v: Validator, raw: Any, metric_ids: set[str]) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        v.error("$.findings", "must be an array")
        return []
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, value in enumerate(raw):
        path = f"$.findings[{index}]"
        if not isinstance(value, dict):
            v.error(path, "finding must be an object")
            continue
        finding_id = v.text(value, "finding_id", f"{path}.finding_id")
        if finding_id in seen:
            v.error(f"{path}.finding_id", f"duplicate finding id: {finding_id}")
        seen.add(finding_id)
        claim_class = v.text(value, "claim_class", f"{path}.claim_class")
        if claim_class and claim_class not in CLAIM_CLASSES:
            v.error(f"{path}.claim_class", f"unsupported claim class: {claim_class}")
        statement = v.text(value, "statement", f"{path}.statement")
        refs = v.array(value, "metric_refs", f"{path}.metric_refs")
        if not refs:
            v.error(f"{path}.metric_refs", "finding must reference metrics")
        for ref in refs:
            if ref not in metric_ids:
                v.error(f"{path}.metric_refs", f"unknown metric reference: {ref}")
        criticality = v.text(value, "criticality", f"{path}.criticality")
        if criticality not in {"low", "medium", "high"}:
            v.error(f"{path}.criticality", "must be low, medium, or high")
        stability = v.text(value, "stability_status", f"{path}.stability_status")
        if stability and stability not in STABILITY:
            v.error(f"{path}.stability_status", f"unsupported stability status: {stability}")
        v.text(value, "interpretation_status", f"{path}.interpretation_status")
        limits = v.array(value, "limitations", f"{path}.limitations")
        if not limits:
            v.error(f"{path}.limitations", "finding must state limitations")
        validate_routes(v, value.get("routes"), f"{path}.routes", required=False)
        if statement and CAUSAL_OR_VALUE_LANGUAGE.search(statement):
            has_034 = any(
                isinstance(route, dict) and route.get("atom") == "034"
                for route in value.get("routes", []) if isinstance(value.get("routes"), list)
            )
            if claim_class != "hypothesis" or not has_034:
                v.error(f"{path}.statement", "causal/value language requires claim_class=hypothesis and route to 034")
        result.append(value)
    return result


def validate_sensitivity(
    v: Validator, raw: Any, finding_ids: set[Any]
) -> tuple[set[str], set[str]]:
    if not isinstance(raw, list):
        v.error("$.sensitivity_tests", "must be an array")
        return set(), set()
    test_ids: set[str] = set()
    finding_refs: set[str] = set()
    for index, value in enumerate(raw):
        path = f"$.sensitivity_tests[{index}]"
        if not isinstance(value, dict):
            v.error(path, "sensitivity test must be an object")
            continue
        test_id = v.text(value, "test_id", f"{path}.test_id")
        if test_id in test_ids:
            v.error(f"{path}.test_id", f"duplicate test id: {test_id}")
        test_ids.add(test_id)
        v.text(value, "dimension", f"{path}.dimension")
        v.text(value, "baseline", f"{path}.baseline")
        v.text(value, "alternative", f"{path}.alternative")
        refs = v.array(value, "finding_refs", f"{path}.finding_refs")
        for ref in refs:
            if ref not in finding_ids:
                v.error(f"{path}.finding_refs", f"unknown finding reference: {ref}")
            elif isinstance(ref, str):
                finding_refs.add(ref)
        v.text(value, "outcome", f"{path}.outcome")
    return test_ids, finding_refs


def valid_fixture() -> dict[str, Any]:
    return {
        "schema_version": "0.1",
        "atom": "038",
        "analysis_id": "test",
        "status": "draft_pending_human_validation",
        "mode": "observed_flow",
        "question": {
            "research_question": "Where is flow concentrated?",
            "supported_decision": "Select a follow-up diagnostic",
            "intended_user": "owner",
            "unit_of_analysis": "organization",
            "forbidden_interpretations": ["centrality is not influence"],
        },
        "data_contract": {
            "source_refs": ["source-v1"],
            "authorization_status": "confirmed",
            "coverage": "declared population",
            "missingness": ["offline channels"],
            "sensitive_data_handling": "pseudonymized",
        },
        "art_045": {
            "artifact_id": "ART-045",
            "model_id": "m1",
            "version": "v1",
            "boundary": {
                "inclusion_rule": "observed in period",
                "exclusion_rules": [],
                "time_window": "2026",
                "context": "test",
                "alternative_boundaries": ["include affiliates"],
            },
            "unit_of_analysis": "organization",
            "node_types": [{"id": "org", "name": "Organization", "inclusion_rule": "observed"}],
            "nodes": [
                {"id": "a", "type": "org", "source_refs": ["registry"]},
                {"id": "b", "type": "org", "source_refs": ["registry"]},
            ],
            "edge_types": [{
                "id": "flow",
                "name": "Observed flow",
                "semantic_kind": "observed_flow",
                "source_node_types": ["org"],
                "target_node_types": ["org"],
                "directed": True,
                "weight": {"present": True, "meaning": "count", "unit": "item", "path_role": "not_a_distance"},
                "allow_self_loops": False,
                "allow_multiedges": False,
                "layer": "items",
            }],
            "edges": [{
                "id": "e1", "source": "a", "target": "b", "type": "flow", "weight": 2,
                "window": "2026", "layer": "items", "source_refs": ["events"],
            }],
            "aggregation_rules": ["sum by pair"],
            "identity_resolution": ["source id"],
            "transformations": ["query-v1"],
            "coverage": {"known_gaps": ["offline"], "completeness_note": "online only"},
            "structural_checks": {"source_rows_reconciled": True, "weights_reconciled": True},
            "code_environment": "test-v1",
        },
        "art_046": {
            "artifact_id": "ART-046",
            "registry_version": "v1",
            "metrics": [{
                "metric_id": "M1", "model_version": "v1", "object_type": "node", "object_id": "a",
                "layer": "items", "time_window": "2026", "name": "out_strength",
                "definition": "sum outgoing weights", "value": 2, "unit": "item",
                "implementation": "test", "parameters": {},
                "interpretation_limits": ["not influence"],
            }],
        },
        "findings": [{
            "finding_id": "F1", "claim_class": "observed_structure", "statement": "a has the highest observed out-strength",
            "metric_refs": ["M1"], "criticality": "low", "stability_status": "not_tested",
            "interpretation_status": "pending_human_validation", "limitations": ["declared boundary"], "routes": [],
        }],
        "sensitivity_tests": [],
        "human_validation": {
            "status": "pending", "boundary_confirmed": True, "semantics_confirmed": True,
            "aggregation_confirmed": True, "rights_confirmed": True,
            "critical_interpretations_reviewed": False, "reviewer": "owner", "decisions": [],
        },
        "limitations": ["not causal"],
        "routes": [{"atom": "040", "reason": "integrate network layer", "inputs": ["ART-047"], "expected_output": "ART-050/051"}],
        "art_047": {"artifact_id": "ART-047", "package_version": "v1", "generated_views": [], "summary": "draft"},
    }


def self_test() -> None:
    valid = valid_fixture()
    issues = validate(valid)
    errors = [issue for issue in issues if issue.severity == "ERROR"]
    assert not errors, errors

    invalid = copy.deepcopy(valid)
    invalid["art_045"]["edges"][0]["target"] = "missing"
    invalid["findings"][0]["statement"] = "a proves influence"
    bad = validate(invalid)
    messages = "\n".join(f"{issue.path}: {issue.message}" for issue in bad)
    assert "unknown node" in messages
    assert "claim_class=hypothesis" in messages
    print("SELF-TEST OK")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="network package JSON")
    parser.add_argument("--json", action="store_true", help="emit validation result as JSON")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if not args.input:
        parser.error("input is required unless --self-test is used")
    try:
        package = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    issues = validate(package)
    error_count = sum(issue.severity == "ERROR" for issue in issues)
    warning_count = sum(issue.severity == "WARNING" for issue in issues)
    if args.json:
        print(json.dumps({
            "validator_version": VERSION,
            "valid": error_count == 0,
            "errors": error_count,
            "warnings": warning_count,
            "issues": [issue.__dict__ for issue in issues],
        }, ensure_ascii=False, indent=2))
    else:
        for issue in issues:
            print(f"{issue.severity} {issue.path}: {issue.message}")
        print(f"SUMMARY errors={error_count} warnings={warning_count}")
    return 1 if error_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
