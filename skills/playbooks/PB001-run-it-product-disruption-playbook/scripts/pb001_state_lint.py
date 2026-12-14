#!/usr/bin/env python3
"""Read-only PB-001 catalogue checks and non-executable planning seeds.

The historical filename is retained for compatibility. This is not a runtime
state validator. All run state belongs to orchestrate-innovation-requests.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_csv(name: str) -> list[dict[str, str]]:
    with (ROOT / "references" / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def catalog_check() -> dict:
    issues = []
    nodes_list = read_csv("nodes.csv")
    nodes = {row["node_id"]: row for row in nodes_list}
    transitions = read_csv("transitions.csv")
    profiles = read_csv("profiles.csv")
    sources = read_csv("sources.csv")
    manifest = json.loads((ROOT / "references/source-manifest.json").read_text())

    def issue(code: str, detail: str) -> None:
        issues.append({"code": code, "detail": detail})

    if manifest.get("methodology_version") != "1.15":
        issue("VERSION", "The catalogue must identify methodology 1.15")
    for name, rows, key in [("nodes.csv", nodes_list, "node_id"),
                            ("transitions.csv", transitions, "edge_id"),
                            ("profiles.csv", profiles, "profile_id"),
                            ("sources.csv", sources, "source_id")]:
        if len({row[key] for row in rows}) != len(rows):
            issue("DUPLICATE_ID", name)
        if len(rows) != manifest["counts"][name]:
            issue("COUNT", name)
    for name, expected in manifest["files"].items():
        path = ROOT / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            issue("SNAPSHOT_HASH", name)
    edges = {(row["from_node"], row["to_node"]) for row in transitions}
    for row in transitions:
        if row["from_node"] not in nodes or row["to_node"] not in nodes:
            issue("EDGE_ENDPOINT", row["edge_id"])
    mandatory = {key for key, row in nodes.items() if row["requirement"] == "MANDATORY"}
    covered = set()
    for profile in profiles:
        sequence = [part.strip() for part in profile["node_sequence"].split("→")]
        atoms = [part.strip() for part in profile["atom_sequence"].split("→")]
        if len(sequence) != len(set(sequence)):
            issue("PROFILE_DUPLICATE", profile["profile_id"])
        if any(node not in nodes for node in sequence):
            issue("PROFILE_UNKNOWN_NODE", profile["profile_id"])
            continue
        covered.update(sequence)
        if mandatory - set(sequence):
            issue("PROFILE_MANDATORY", profile["profile_id"])
        if sequence[0] != "PB1-N001" or sequence[-1] != "PB1-N062":
            issue("PROFILE_ENDPOINT", profile["profile_id"])
        if [nodes[node]["atom_id"] for node in sequence] != atoms:
            issue("PROFILE_ATOM_SEQUENCE", profile["profile_id"])
        # Profile sequences serialize parallel branches; adjacent rows are not
        # necessarily graph neighbours. Check the induced graph, not an invented
        # edge between independent research branches.
        positions = {node: i for i, node in enumerate(sequence)}
        active_edges = {(a, b) for a, b in edges if a in positions and b in positions}
        for previous, current in active_edges:
            if positions[previous] >= positions[current]:
                issue("PROFILE_DEPENDENCY_ORDER", f"{profile['profile_id']}: {previous} -> {current}")
        reachable = {"PB1-N001"}
        can_reach_sink = {"PB1-N062"}
        for _ in sequence:
            reachable |= {b for a, b in active_edges if a in reachable}
            can_reach_sink |= {a for a, b in active_edges if b in can_reach_sink}
        disconnected = set(sequence) - (reachable & can_reach_sink)
        if disconnected:
            issue("PROFILE_DISCONNECTED", f"{profile['profile_id']}: {sorted(disconnected)}")
    if covered != set(nodes):
        issue("UNCOVERED_NODE", ", ".join(sorted(set(nodes) - covered)))
    return {
        "status": "FAIL" if issues else "PASS",
        "scope": "static_catalogue_only",
        "methodology_version": "1.15",
        "counts": manifest["counts"],
        "issues": issues,
        "not_verified": ["runtime readiness", "required artifact contracts",
                         "human decisions", "real experiments", "business effect"],
        "state_authority": "orchestrate-innovation-requests",
    }


def planning_seed(profile_id: str) -> dict:
    profiles = {row["profile_id"]: row for row in read_csv("profiles.csv")}
    if profile_id not in profiles:
        raise ValueError(f"Unknown profile: {profile_id}")
    profile = profiles[profile_id]
    return {
        "kind": "planning_seed_not_runtime_state",
        "playbook_id": "PB-001",
        "playbook_version": "1.0",
        "methodology_version": "1.15",
        "profile_id": profile_id,
        "candidate_node_sequence": [part.strip() for part in profile["node_sequence"].split("→")],
        "conditions_to_verify": profile["conditions"],
        "external_condition": profile["external_condition"],
        "historical_profile_lint": profile["expected_status"],
        "next_action": "Submit as a planning hypothesis to atom 016 in the central controller",
        "state_authority": "orchestrate-innovation-requests",
        "executable": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", nargs="?", help="Retired: runtime state is owned by the central controller")
    parser.add_argument("--catalog-check", action="store_true")
    parser.add_argument("--emit-template", metavar="PROFILE_ID", help="Emit a non-executable planning seed")
    args = parser.parse_args()
    if args.state:
        result = {"status": "FAIL", "code": "INDEPENDENT_STATE_RETIRED",
                  "detail": "Use the matching central orchestrator status/audit operation. This tool cannot validate or change run state."}
    elif args.emit_template:
        try:
            result = planning_seed(args.emit_template)
        except ValueError as exc:
            result = {"status": "FAIL", "code": "UNKNOWN_PROFILE", "detail": str(exc)}
    else:
        result = catalog_check()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
