#!/usr/bin/env python3
"""Compute conservative baseline metrics for an ART-045 network model.

The script uses only the Python standard library. It never merges edge types or
layers: every semantic edge type × layer is computed as a separate scope.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


VERSION = "0.2.0"
IMPLEMENTATION = f"compute_network_baseline.py {VERSION} (python-stdlib)"


class ModelError(ValueError):
    pass


def require_dict(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ModelError(f"{label} must be an object")
    return value


def require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise ModelError(f"{label} must be an array")
    return value


def nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ModelError(f"{label} must be a non-empty string")
    return value.strip()


def unique_index(rows: list[Any], label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for pos, raw in enumerate(rows):
        row = require_dict(raw, f"{label}[{pos}]")
        row_id = nonempty_string(row.get("id"), f"{label}[{pos}].id")
        if row_id in result:
            raise ModelError(f"duplicate {label} id: {row_id}")
        result[row_id] = row
    return result


def numeric_weight(edge: dict[str, Any], spec: dict[str, Any], edge_id: str) -> float:
    weight_spec = spec.get("weight", {})
    if not isinstance(weight_spec, dict):
        raise ModelError(f"edge type {spec.get('id')} weight must be an object")
    weighted = bool(weight_spec.get("present", False))
    raw = edge.get("weight")
    if raw is None:
        if weighted:
            raise ModelError(f"edge {edge_id} has no weight but its edge type is weighted")
        return 1.0
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(float(raw)):
        raise ModelError(f"edge {edge_id} weight must be a finite number")
    return float(raw)


def weak_components(nodes: list[str], weak_adj: dict[str, set[str]]) -> list[list[str]]:
    seen: set[str] = set()
    result: list[list[str]] = []
    for start in nodes:
        if start in seen:
            continue
        queue = [start]
        seen.add(start)
        component: list[str] = []
        while queue:
            node = queue.pop()
            component.append(node)
            for other in weak_adj[node]:
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        result.append(sorted(component))
    return sorted(result, key=lambda x: (-len(x), x))


def unweighted_path_metrics(
    nodes: list[str], adjacency: dict[str, set[str]], directed: bool
) -> tuple[dict[str, float], dict[str, float]]:
    """Return normalized harmonic closeness and exact betweenness."""
    n = len(nodes)
    harmonic: dict[str, float] = {}
    betweenness = {node: 0.0 for node in nodes}

    for source in nodes:
        stack: list[str] = []
        predecessors = {node: [] for node in nodes}
        sigma = {node: 0.0 for node in nodes}
        distance = {node: -1 for node in nodes}
        sigma[source] = 1.0
        distance[source] = 0
        queue: deque[str] = deque([source])

        while queue:
            current = queue.popleft()
            stack.append(current)
            for target in sorted(adjacency[current]):
                if distance[target] < 0:
                    distance[target] = distance[current] + 1
                    queue.append(target)
                if distance[target] == distance[current] + 1:
                    sigma[target] += sigma[current]
                    predecessors[target].append(current)

        reachable_score = sum(
            1.0 / dist for node, dist in distance.items() if node != source and dist > 0
        )
        harmonic[source] = reachable_score / (n - 1) if n > 1 else 0.0

        dependency = {node: 0.0 for node in nodes}
        while stack:
            target = stack.pop()
            if sigma[target] > 0:
                coefficient = (1.0 + dependency[target]) / sigma[target]
                for current in predecessors[target]:
                    dependency[current] += sigma[current] * coefficient
            if target != source:
                betweenness[target] += dependency[target]

    if not directed:
        betweenness = {node: value / 2.0 for node, value in betweenness.items()}
    if n > 2:
        scale = 1.0 / ((n - 1) * (n - 2)) if directed else 2.0 / ((n - 1) * (n - 2))
        betweenness = {node: value * scale for node, value in betweenness.items()}
    else:
        betweenness = {node: 0.0 for node in nodes}
    return harmonic, betweenness


def compute(package: dict[str, Any], include_path_metrics: bool, max_path_nodes: int) -> dict[str, Any]:
    model = require_dict(package.get("art_045", package), "art_045")
    model_id = nonempty_string(model.get("model_id"), "art_045.model_id")
    model_version = nonempty_string(model.get("version"), "art_045.version")
    boundary = require_dict(model.get("boundary"), "art_045.boundary")
    time_window = nonempty_string(boundary.get("time_window"), "art_045.boundary.time_window")

    node_index = unique_index(require_list(model.get("nodes"), "art_045.nodes"), "node")
    edge_type_index = unique_index(
        require_list(model.get("edge_types"), "art_045.edge_types"), "edge_type"
    )
    edges = require_list(model.get("edges"), "art_045.edges")
    if not node_index:
        raise ModelError("art_045.nodes must not be empty")
    if not edge_type_index:
        raise ModelError("art_045.edge_types must not be empty")

    node_type_index = unique_index(
        require_list(model.get("node_types"), "art_045.node_types"), "node_type"
    )
    if not node_type_index:
        raise ModelError("art_045.node_types must not be empty")
    node_types_by_id: dict[str, str] = {}
    for node_id, node in node_index.items():
        node_type = nonempty_string(node.get("type"), f"node {node_id}.type")
        if node_type not in node_type_index:
            raise ModelError(f"node {node_id} references unknown node type {node_type}")
        node_types_by_id[node_id] = node_type

    for edge_type_id, spec in edge_type_index.items():
        source_node_types = spec.get("source_node_types")
        target_node_types = spec.get("target_node_types")
        if bool(source_node_types) != bool(target_node_types):
            raise ModelError(
                f"edge type {edge_type_id} must declare source_node_types and target_node_types together"
            )
        for side, values in (("source", source_node_types), ("target", target_node_types)):
            if values is not None and (
                not isinstance(values, list)
                or not values
                or not all(isinstance(item, str) and item in node_type_index for item in values)
            ):
                raise ModelError(
                    f"edge type {edge_type_id}.{side}_node_types must contain known node type ids"
                )

    scopes: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    seen_edge_ids: set[str] = set()
    for pos, raw in enumerate(edges):
        edge = require_dict(raw, f"art_045.edges[{pos}]")
        edge_id = nonempty_string(edge.get("id"), f"art_045.edges[{pos}].id")
        if edge_id in seen_edge_ids:
            raise ModelError(f"duplicate edge id: {edge_id}")
        seen_edge_ids.add(edge_id)
        source = nonempty_string(edge.get("source"), f"edge {edge_id}.source")
        target = nonempty_string(edge.get("target"), f"edge {edge_id}.target")
        edge_type = nonempty_string(edge.get("type"), f"edge {edge_id}.type")
        if source not in node_index or target not in node_index:
            raise ModelError(f"edge {edge_id} references an unknown endpoint")
        if edge_type not in edge_type_index:
            raise ModelError(f"edge {edge_id} references unknown edge type {edge_type}")
        spec = edge_type_index[edge_type]
        source_node_types = spec.get("source_node_types")
        target_node_types = spec.get("target_node_types")
        if source_node_types and node_types_by_id[source] not in source_node_types:
            raise ModelError(f"edge {edge_id} source type is not allowed by edge type {edge_type}")
        if target_node_types and node_types_by_id[target] not in target_node_types:
            raise ModelError(f"edge {edge_id} target type is not allowed by edge type {edge_type}")
        layer = str(edge.get("layer") or spec.get("layer") or "default")
        item = dict(edge)
        item["_numeric_weight"] = numeric_weight(edge, spec, edge_id)
        scopes[(edge_type, layer)].append(item)

    for edge_type_id, spec in edge_type_index.items():
        default_layer = str(spec.get("layer") or "default")
        scopes.setdefault((edge_type_id, default_layer), [])

    all_node_ids = sorted(node_index)
    metrics: list[dict[str, Any]] = []
    scope_summaries: list[dict[str, Any]] = []
    warnings: list[str] = []
    sequence = 1

    def add_metric(
        scope_id: str,
        object_type: str,
        object_id: str,
        name: str,
        definition: str,
        value: int | float,
        unit: str,
        parameters: dict[str, Any],
        limits: list[str],
        layer: str,
    ) -> None:
        nonlocal sequence
        metrics.append(
            {
                "metric_id": f"BASE-{sequence:06d}",
                "model_version": model_version,
                "scope_id": scope_id,
                "object_type": object_type,
                "object_id": object_id,
                "layer": layer,
                "time_window": time_window,
                "name": name,
                "definition": definition,
                "value": value,
                "unit": unit,
                "implementation": IMPLEMENTATION,
                "parameters": parameters,
                "interpretation_limits": limits,
            }
        )
        sequence += 1

    for (edge_type_id, layer), scope_edges in sorted(scopes.items()):
        spec = edge_type_index[edge_type_id]
        directed = spec.get("directed")
        if not isinstance(directed, bool):
            raise ModelError(f"edge type {edge_type_id}.directed must be boolean")
        weight_spec = spec.get("weight", {}) if isinstance(spec.get("weight", {}), dict) else {}
        weight_unit = str(weight_spec.get("unit") or "edge")
        scope_id = f"edge_type={edge_type_id}|layer={layer}"

        source_type_ids = set(spec.get("source_node_types") or [])
        target_type_ids = set(spec.get("target_node_types") or [])
        if source_type_ids and target_type_ids:
            source_nodes = {
                node for node in all_node_ids if node_types_by_id[node] in source_type_ids
            }
            target_nodes = {
                node for node in all_node_ids if node_types_by_id[node] in target_type_ids
            }
            node_ids = sorted(source_nodes | target_nodes)
        else:
            source_nodes = set(all_node_ids)
            target_nodes = set(all_node_ids)
            node_ids = all_node_ids
            if len(set(node_types_by_id.values())) > 1:
                warnings.append(
                    f"{scope_id}: multi-type model has no endpoint type constraints; density and isolates use all declared nodes"
                )

        out_adj = {node: set() for node in node_ids}
        in_adj = {node: set() for node in node_ids}
        weak_adj = {node: set() for node in node_ids}
        incident_count = {node: 0 for node in node_ids}
        in_count = {node: 0 for node in node_ids}
        out_count = {node: 0 for node in node_ids}
        strength = {node: 0.0 for node in node_ids}
        in_strength = {node: 0.0 for node in node_ids}
        out_strength = {node: 0.0 for node in node_ids}
        simple_edges: set[tuple[str, str]] = set()
        self_loops = 0

        for edge in scope_edges:
            source = edge["source"]
            target = edge["target"]
            weight = edge["_numeric_weight"]
            if source == target:
                self_loops += 1
            out_adj[source].add(target)
            in_adj[target].add(source)
            weak_adj[source].add(target)
            weak_adj[target].add(source)
            if directed:
                out_count[source] += 1
                in_count[target] += 1
                out_strength[source] += weight
                in_strength[target] += weight
                simple_edges.add((source, target))
            else:
                if source == target:
                    incident_count[source] += 2
                    strength[source] += 2 * weight
                else:
                    incident_count[source] += 1
                    incident_count[target] += 1
                    strength[source] += weight
                    strength[target] += weight
                    out_adj[target].add(source)
                    in_adj[source].add(target)
                simple_edges.add(tuple(sorted((source, target))))

        components = weak_components(node_ids, weak_adj)
        isolate_count = sum(1 for node in node_ids if not weak_adj[node])
        non_loop_simple = sum(1 for source, target in simple_edges if source != target)
        n = len(node_ids)
        overlap = len(source_nodes & target_nodes)
        if directed:
            denominator = len(source_nodes) * len(target_nodes) - overlap
        else:
            denominator = (
                len(source_nodes) * len(target_nodes)
                - overlap
                - overlap * (overlap - 1) / 2
            )
        density = non_loop_simple / denominator if denominator else 0.0

        common_parameters = {
            "directed": directed,
            "edge_type": edge_type_id,
            "layer": layer,
            "source_node_types": sorted(source_type_ids),
            "target_node_types": sorted(target_type_ids),
        }
        network_limits = [
            "computed only within the declared boundary and time window",
            "edge types and layers are not merged",
        ]
        for name, definition, value, unit in [
            ("node_count", "number of declared nodes in scope boundary", n, "node"),
            ("edge_count", "number of edge records in scope", len(scope_edges), "edge"),
            ("unique_edge_count", "number of unique endpoint pairs/arcs excluding multiplicity", len(simple_edges), "edge"),
            ("self_loop_count", "number of self-loop edge records", self_loops, "edge"),
            ("weak_component_count", "number of weakly connected components including isolates", len(components), "component"),
            ("isolate_count", "number of nodes with no incident edge in scope", isolate_count, "node"),
            ("density", "unique non-loop edges divided by type-eligible possible non-loop edges", density, "ratio"),
        ]:
            add_metric(
                scope_id,
                "network",
                model_id,
                name,
                definition,
                value,
                unit,
                common_parameters,
                network_limits,
                layer,
            )

        for node in node_ids:
            if directed:
                node_rows = [
                    ("in_edge_count", "number of incoming edge records", in_count[node], "edge"),
                    ("out_edge_count", "number of outgoing edge records", out_count[node], "edge"),
                    ("in_unique_neighbor_count", "number of unique incoming neighbors", len(in_adj[node]), "node"),
                    ("out_unique_neighbor_count", "number of unique outgoing neighbors", len(out_adj[node]), "node"),
                    ("in_strength", "sum of incoming edge weights", in_strength[node], weight_unit),
                    ("out_strength", "sum of outgoing edge weights", out_strength[node], weight_unit),
                ]
            else:
                node_rows = [
                    ("incident_edge_count", "number of incident edge records; self-loop counts twice", incident_count[node], "edge"),
                    ("unique_neighbor_count", "number of unique adjacent nodes", len(weak_adj[node] - {node}), "node"),
                    ("strength", "sum of incident edge weights; self-loop counts twice", strength[node], weight_unit),
                ]
            for name, definition, value, unit in node_rows:
                add_metric(
                    scope_id,
                    "node",
                    node,
                    name,
                    definition,
                    value,
                    unit,
                    common_parameters,
                    ["structural measure, not influence, value, leadership, or causality"],
                    layer,
                )

        path_metrics_computed = False
        if include_path_metrics:
            if n > max_path_nodes:
                raise ModelError(
                    f"scope {scope_id} has {n} nodes; exact path metrics exceed --max-path-nodes={max_path_nodes}"
                )
            harmonic, betweenness = unweighted_path_metrics(node_ids, out_adj, directed)
            closeness_name = "out_harmonic_closeness" if directed else "harmonic_closeness"
            for node in node_ids:
                add_metric(
                    scope_id,
                    "node",
                    node,
                    closeness_name,
                    "normalized sum of reciprocal unweighted shortest-path distances",
                    harmonic[node],
                    "ratio",
                    {**common_parameters, "path_mode": "unweighted", "unreachable_contribution": 0},
                    ["requires paths to represent the substantive accessibility mechanism"],
                    layer,
                )
                add_metric(
                    scope_id,
                    "node",
                    node,
                    "betweenness_centrality",
                    "normalized share of unweighted shortest paths passing through the node",
                    betweenness[node],
                    "ratio",
                    {**common_parameters, "path_mode": "unweighted", "normalized": True},
                    [
                        "potential shortest-path brokerage, not observed flow control",
                        "requires shortest paths to represent the substantive mechanism",
                    ],
                    layer,
                )
            path_metrics_computed = True

        if weight_spec.get("present") and weight_spec.get("path_role") == "not_a_distance":
            warnings.append(
                f"{scope_id}: weights were used for strength only; path metrics, if requested, are explicitly unweighted"
            )
        scope_summaries.append(
            {
                "scope_id": scope_id,
                "edge_type": edge_type_id,
                "semantic_kind": spec.get("semantic_kind"),
                "layer": layer,
                "directed": directed,
                "node_count": n,
                "edge_count": len(scope_edges),
                "weak_components": components,
                "path_metrics_computed": path_metrics_computed,
            }
        )

    return {
        "schema_version": "0.1",
        "atom": "038",
        "model_id": model_id,
        "model_version": model_version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "engine": IMPLEMENTATION,
        "scopes": scope_summaries,
        "metrics": metrics,
        "warnings": sorted(set(warnings)),
    }


def self_test() -> None:
    package = {
        "art_045": {
            "model_id": "test",
            "version": "v1",
            "boundary": {"time_window": "2026"},
            "node_types": [{"id": "org"}],
            "nodes": [{"id": node, "type": "org"} for node in ["a", "b", "c"]],
            "edge_types": [
                {
                    "id": "flow",
                    "semantic_kind": "observed_flow",
                    "source_node_types": ["org"],
                    "target_node_types": ["org"],
                    "directed": True,
                    "weight": {"present": True, "unit": "item", "path_role": "not_a_distance"},
                    "layer": "items",
                }
            ],
            "edges": [
                {"id": "e1", "source": "a", "target": "b", "type": "flow", "weight": 2},
                {"id": "e2", "source": "b", "target": "c", "type": "flow", "weight": 3},
                {"id": "e3", "source": "a", "target": "c", "type": "flow", "weight": 1},
            ],
        }
    }
    result = compute(package, include_path_metrics=True, max_path_nodes=10)
    by_key = {
        (row["object_id"], row["name"]): row["value"] for row in result["metrics"]
    }
    assert by_key[("test", "edge_count")] == 3
    assert by_key[("a", "out_strength")] == 3
    assert by_key[("c", "in_strength")] == 4
    assert abs(by_key[("b", "betweenness_centrality")]) < 1e-12
    assert len(result["scopes"]) == 1

    bipartite = {
        "art_045": {
            "model_id": "two-mode",
            "version": "v1",
            "boundary": {"time_window": "2026"},
            "node_types": [{"id": "person"}, {"id": "project"}],
            "nodes": [
                {"id": "p1", "type": "person"},
                {"id": "p2", "type": "person"},
                {"id": "j1", "type": "project"},
                {"id": "j2", "type": "project"},
            ],
            "edge_types": [{
                "id": "participates",
                "semantic_kind": "relation",
                "source_node_types": ["person"],
                "target_node_types": ["project"],
                "directed": False,
                "weight": {"present": False, "path_role": "not_for_paths"},
                "layer": "membership",
            }],
            "edges": [{
                "id": "x1", "source": "p1", "target": "j1", "type": "participates"
            }],
        }
    }
    two_mode_result = compute(bipartite, include_path_metrics=False, max_path_nodes=10)
    two_mode_metrics = {
        (row["object_id"], row["name"]): row["value"]
        for row in two_mode_result["metrics"]
    }
    assert abs(two_mode_metrics[("two-mode", "density")] - 0.25) < 1e-12
    print("SELF-TEST OK")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON package containing art_045 or an ART-045 object")
    parser.add_argument("--output", help="write JSON result to this path; stdout if omitted")
    parser.add_argument("--include-path-metrics", action="store_true", help="compute exact unweighted harmonic closeness and betweenness")
    parser.add_argument("--max-path-nodes", type=int, default=2000, help="safety limit for exact path metrics")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if not args.input:
        parser.error("input is required unless --self-test is used")
    if args.max_path_nodes < 1:
        parser.error("--max-path-nodes must be positive")

    try:
        package = json.loads(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(package, dict):
            raise ModelError("root JSON value must be an object")
        result = compute(package, args.include_path_metrics, args.max_path_nodes)
    except (OSError, json.JSONDecodeError, ModelError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
