#!/usr/bin/env python3
"""Deterministically enumerate and filter an ATOM-052 solution morphology model."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


MODE = "solution_space"
ALLOWED_KINDS = {"forbid", "conditional", "require_all"}


def selector(dimension_id: str, value_id: str) -> str:
    return f"{dimension_id}:{value_id}"


def _nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_model(model: dict[str, Any], strict_artifact: bool = False) -> list[str]:
    errors: list[str] = []
    if model.get("mode") != MODE:
        errors.append(f"model.mode must be {MODE!r}")
    for field in ("model_id", "version", "purpose"):
        if not _nonempty_string(model.get(field)):
            errors.append(f"model.{field} must be a non-empty string")

    boundary = model.get("boundary")
    if not isinstance(boundary, dict):
        errors.append("model.boundary must be an object")
    else:
        for field in ("unit", "target_result", "architecture_level"):
            if not _nonempty_string(boundary.get(field)):
                errors.append(f"model.boundary.{field} must be a non-empty string")
        if strict_artifact:
            for field in ("inclusions", "exclusions"):
                if not isinstance(boundary.get(field), list):
                    errors.append(f"model.boundary.{field} must be a list")

    dimensions = model.get("dimensions")
    if not isinstance(dimensions, list) or not dimensions:
        errors.append("model.dimensions must be a non-empty list")
        return errors

    dimension_ids: set[str] = set()
    valid_selectors: set[str] = set()
    selector_to_dimension: dict[str, str] = {}

    for index, dimension in enumerate(dimensions):
        prefix = f"model.dimensions[{index}]"
        if not isinstance(dimension, dict):
            errors.append(f"{prefix} must be an object")
            continue
        dimension_id = dimension.get("id")
        if not _nonempty_string(dimension_id):
            errors.append(f"{prefix}.id must be a non-empty string")
            continue
        if dimension_id in dimension_ids:
            errors.append(f"duplicate dimension id: {dimension_id}")
        dimension_ids.add(dimension_id)
        for field in ("name", "definition", "function_or_aspect", "level"):
            if not _nonempty_string(dimension.get(field)):
                errors.append(f"{prefix}.{field} must be a non-empty string")

        values = dimension.get("values")
        if not isinstance(values, list) or not values:
            errors.append(f"{prefix}.values must be a non-empty list")
            continue
        value_ids: set[str] = set()
        for value_index, value in enumerate(values):
            value_prefix = f"{prefix}.values[{value_index}]"
            if not isinstance(value, dict):
                errors.append(f"{value_prefix} must be an object")
                continue
            value_id = value.get("id")
            if not _nonempty_string(value_id):
                errors.append(f"{value_prefix}.id must be a non-empty string")
                continue
            if value_id in value_ids:
                errors.append(f"duplicate value id in {dimension_id}: {value_id}")
            value_ids.add(value_id)
            full_selector = selector(dimension_id, value_id)
            valid_selectors.add(full_selector)
            selector_to_dimension[full_selector] = dimension_id
            for field in ("label", "definition"):
                if not _nonempty_string(value.get(field)):
                    errors.append(f"{value_prefix}.{field} must be a non-empty string")
            if not isinstance(value.get("origin"), dict) or not value["origin"]:
                errors.append(f"{value_prefix}.origin must be a non-empty object")
            if not _nonempty_string(value.get("evidence_status")):
                errors.append(f"{value_prefix}.evidence_status must be a non-empty string")

        cardinality = dimension.get("cardinality", {"min": 1, "max": 1})
        if not isinstance(cardinality, dict):
            errors.append(f"{prefix}.cardinality must be an object")
        else:
            minimum = cardinality.get("min", 1)
            maximum = cardinality.get("max", 1)
            if (
                not isinstance(minimum, int)
                or isinstance(minimum, bool)
                or not isinstance(maximum, int)
                or isinstance(maximum, bool)
            ):
                errors.append(f"{prefix}.cardinality min/max must be integers")
            elif minimum < 0 or maximum < minimum or maximum > len(values):
                errors.append(f"{prefix}.cardinality must satisfy 0 <= min <= max <= value count")

    constraints = model.get("constraints", [])
    if not isinstance(constraints, list):
        errors.append("model.constraints must be a list")
        constraints = []
    constraint_ids: set[str] = set()
    for index, constraint in enumerate(constraints):
        prefix = f"model.constraints[{index}]"
        if not isinstance(constraint, dict):
            errors.append(f"{prefix} must be an object")
            continue
        constraint_id = constraint.get("id")
        if not _nonempty_string(constraint_id):
            errors.append(f"{prefix}.id must be a non-empty string")
        elif constraint_id in constraint_ids:
            errors.append(f"duplicate constraint id: {constraint_id}")
        else:
            constraint_ids.add(constraint_id)
        kind = constraint.get("kind")
        if kind not in ALLOWED_KINDS:
            errors.append(f"{prefix}.kind must be one of {sorted(ALLOWED_KINDS)}")
        if_all = constraint.get("if_all")
        if not isinstance(if_all, list) or not if_all:
            errors.append(f"{prefix}.if_all must be a non-empty list")
            if_all = []
        referenced = list(if_all)
        if kind == "require_all":
            then_all = constraint.get("then_all")
            if not isinstance(then_all, list) or not then_all:
                errors.append(f"{prefix}.then_all must be a non-empty list for require_all")
            else:
                referenced.extend(then_all)
        if kind == "conditional" and not _nonempty_string(constraint.get("condition")):
            errors.append(f"{prefix}.condition must be a non-empty string for conditional")
        for item in referenced:
            if item not in valid_selectors:
                errors.append(f"{prefix} references unknown selector: {item!r}")
        if not _nonempty_string(constraint.get("basis")):
            errors.append(f"{prefix}.basis must be a non-empty string")
        if strict_artifact:
            if not _nonempty_string(constraint.get("basis_type")):
                errors.append(f"{prefix}.basis_type must be a non-empty string")
            if not isinstance(constraint.get("origin"), dict) or not constraint["origin"]:
                errors.append(f"{prefix}.origin must be a non-empty object")
            if not _nonempty_string(constraint.get("status")):
                errors.append(f"{prefix}.status must be a non-empty string")

    pairs = model.get("unassessed_pairs", [])
    if not isinstance(pairs, list):
        errors.append("model.unassessed_pairs must be a list")
    else:
        pair_ids: set[str] = set()
        for index, pair_record in enumerate(pairs):
            prefix = f"model.unassessed_pairs[{index}]"
            if not isinstance(pair_record, dict):
                errors.append(f"{prefix} must be an object")
                continue
            pair_id = pair_record.get("id")
            if not _nonempty_string(pair_id):
                errors.append(f"{prefix}.id must be a non-empty string")
            elif pair_id in pair_ids:
                errors.append(f"duplicate unassessed pair id: {pair_id}")
            else:
                pair_ids.add(pair_id)
            pair = pair_record.get("selectors")
            if not isinstance(pair, list) or len(pair) != 2:
                errors.append(f"{prefix}.selectors must contain exactly two selectors")
                continue
            for item in pair:
                if item not in valid_selectors:
                    errors.append(f"{prefix} references unknown selector: {item!r}")
            if len(pair) == 2 and all(item in selector_to_dimension for item in pair):
                if selector_to_dimension[pair[0]] == selector_to_dimension[pair[1]]:
                    errors.append(f"{prefix} must reference different dimensions")
            if not _nonempty_string(pair_record.get("basis")):
                errors.append(f"{prefix}.basis must be a non-empty string")
            if strict_artifact and not _nonempty_string(pair_record.get("owner")):
                errors.append(f"{prefix}.owner must be a non-empty string")

    if strict_artifact:
        for field in ("uncovered_functions", "disputed_constraints"):
            if not isinstance(model.get(field), list):
                errors.append(f"model.{field} must be a list")
        computation = model.get("computation")
        if not isinstance(computation, dict):
            errors.append("model.computation must be an object")
        else:
            for field in ("solver_name", "solver_version", "environment", "generation_rule"):
                if not _nonempty_string(computation.get(field)):
                    errors.append(f"model.computation.{field} must be a non-empty string")
        expected = expected_nominal_size(dimensions)
        nominal = model.get("nominal_size")
        if not isinstance(nominal, int) or isinstance(nominal, bool) or nominal < 0:
            errors.append("model.nominal_size must be a non-negative integer")
        elif expected is not None and nominal != expected:
            errors.append(f"model.nominal_size must equal {expected}, got {nominal}")
    return errors


def expected_nominal_size(dimensions: list[Any]) -> int | None:
    total = 1
    for dimension in dimensions:
        if not isinstance(dimension, dict) or not isinstance(dimension.get("values"), list):
            return None
        card = dimension.get("cardinality", {"min": 1, "max": 1})
        if not isinstance(card, dict):
            return None
        minimum, maximum = card.get("min", 1), card.get("max", 1)
        if (
            not isinstance(minimum, int)
            or isinstance(minimum, bool)
            or not isinstance(maximum, int)
            or isinstance(maximum, bool)
            or minimum < 0
            or maximum < minimum
            or maximum > len(dimension["values"])
        ):
            return None
        total *= sum(math.comb(len(dimension["values"]), n) for n in range(minimum, maximum + 1))
    return total


def dimension_options(dimension: dict[str, Any]) -> list[tuple[str, ...]]:
    value_ids = [value["id"] for value in dimension["values"]]
    card = dimension.get("cardinality", {"min": 1, "max": 1})
    options: list[tuple[str, ...]] = []
    for size in range(card.get("min", 1), card.get("max", 1) + 1):
        options.extend(itertools.combinations(value_ids, size))
    return options


def stable_configuration_id(model_id: str, selected: Iterable[str]) -> str:
    payload = model_id + "|" + "|".join(sorted(selected))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    return f"CFG-{digest}"


def solve(model: dict[str, Any], max_evaluated: int, max_output: int) -> dict[str, Any]:
    errors = validate_model(model)
    if errors:
        raise ValueError("\n".join(errors))

    dimensions = model["dimensions"]
    option_sets = [dimension_options(dimension) for dimension in dimensions]
    option_counts = [len(options) for options in option_sets]
    nominal_size = math.prod(option_counts)
    constraints = model.get("constraints", [])
    unassessed_pairs = [
        (pair["id"], frozenset(pair["selectors"])) for pair in model.get("unassessed_pairs", [])
    ]
    selector_dimension = {
        selector(dimension["id"], value["id"]): dimension["id"]
        for dimension in dimensions
        for value in dimension["values"]
    }

    counts: Counter[str] = Counter()
    exclusions: Counter[str] = Counter()
    used_selectors: set[str] = set()
    materialized: list[dict[str, Any]] = []
    pruned = 0
    evaluated = 0
    complete_evaluation = True
    stopped = False

    def subtree_count(next_index: int) -> int:
        return math.prod(option_counts[next_index:])

    def early_invalid(selected: set[str], assigned_dimensions: set[str]) -> str | None:
        for constraint in constraints:
            antecedent = set(constraint.get("if_all", []))
            if not antecedent.issubset(selected):
                continue
            if constraint["kind"] == "forbid":
                return constraint["id"]
            if constraint["kind"] == "require_all":
                for required in constraint.get("then_all", []):
                    required_dimension = selector_dimension[required]
                    if required_dimension in assigned_dimensions and required not in selected:
                        return constraint["id"]
        return None

    def classify(selected: set[str]) -> tuple[str, list[str], list[dict[str, Any]]]:
        conditional_ids = [
            constraint["id"]
            for constraint in constraints
            if constraint["kind"] == "conditional"
            and set(constraint.get("if_all", [])).issubset(selected)
        ]
        unknown = [
            {"id": pair_id, "selectors": sorted(pair)}
            for pair_id, pair in unassessed_pairs
            if pair.issubset(selected)
        ]
        if unknown:
            return "unassessed", conditional_ids, unknown
        if conditional_ids:
            return "conditional", conditional_ids, []
        return "admissible", [], []

    def visit(index: int, selected: set[str], selections: dict[str, list[str]]) -> None:
        nonlocal pruned, evaluated, complete_evaluation, stopped
        if stopped:
            return
        if index == len(dimensions):
            if evaluated >= max_evaluated:
                complete_evaluation = False
                stopped = True
                return
            evaluated += 1
            status, conditional_ids, unknown = classify(selected)
            counts[status] += 1
            used_selectors.update(selected)
            if len(materialized) < max_output:
                materialized.append(
                    {
                        "configuration_id": stable_configuration_id(model["model_id"], selected),
                        "model_ref": {
                            "model_id": model["model_id"],
                            "version": model["version"],
                            "mode": model["mode"],
                        },
                        "selections": {key: value[:] for key, value in selections.items()},
                        "status": status,
                        "conditional_constraint_ids": conditional_ids,
                        "unassessed_pairs": unknown,
                        "generation_method": "deterministic_depth_first_lexicographic",
                        "manual_adjustments": [],
                        "expert_status": "pending_review",
                        "integration_status": "raw_tuple",
                        "synthesis_branch_ref": None,
                        "target_next_atom": None,
                    }
                )
            return

        dimension = dimensions[index]
        dimension_id = dimension["id"]
        for option in option_sets[index]:
            if stopped:
                return
            selected_now = selected | {selector(dimension_id, value_id) for value_id in option}
            assigned_now = set(selections) | {dimension_id}
            trigger = early_invalid(selected_now, assigned_now)
            if trigger is not None:
                branch_size = subtree_count(index + 1)
                pruned += branch_size
                exclusions[trigger] += branch_size
                continue
            selections[dimension_id] = list(option)
            visit(index + 1, selected_now, selections)
            del selections[dimension_id]

    visit(0, set(), {})
    accounted = pruned + evaluated
    if complete_evaluation and accounted != nominal_size:
        raise RuntimeError(f"accounting error: nominal={nominal_size}, accounted={accounted}")

    viable = counts["admissible"] + counts["conditional"] + counts["unassessed"]
    complete_enumeration = complete_evaluation and len(materialized) == viable
    return {
        "solver": {
            "name": "enumerate_solution_space.py",
            "version": "0.1",
            "ordering": "dimension_and_value_order_from_input",
        },
        "model_ref": {
            "model_id": model["model_id"],
            "version": model["version"],
            "mode": model["mode"],
        },
        "summary": {
            "nominal_size": nominal_size,
            "complete_evaluation": complete_evaluation,
            "evaluated_leaf_count": evaluated,
            "pruned_configuration_count": pruned,
            "accounted_configuration_count": accounted,
            "counts_are_exact": complete_evaluation,
            "admissible_count": counts["admissible"],
            "conditional_count": counts["conditional"],
            "unassessed_count": counts["unassessed"],
            "incompatible_count": pruned,
        },
        "registry": {
            "complete_enumeration": complete_enumeration,
            "complete_evaluation": complete_evaluation,
            "materialization_rule": (
                "all_viable_configurations"
                if complete_enumeration
                else "deterministic_lexicographic_prefix"
            ),
            "materialized_count": len(materialized),
            "configurations": materialized,
        },
        "diagnostics": {
            "orphan_values": (
                sorted(set(selector_dimension) - used_selectors) if complete_evaluation else []
            ),
            "not_seen_in_evaluated_prefix": (
                [] if complete_evaluation else sorted(set(selector_dimension) - used_selectors)
            ),
            "excluded_by_first_trigger": dict(sorted(exclusions.items())),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON model or package containing model")
    parser.add_argument("--output", type=Path, required=True, help="Output JSON path")
    parser.add_argument("--max-evaluated", type=int, default=1_000_000)
    parser.add_argument("--max-output", type=int, default=500)
    args = parser.parse_args()
    if args.max_evaluated < 1 or args.max_output < 0:
        parser.error("--max-evaluated must be >= 1 and --max-output must be >= 0")

    try:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
        model = raw.get("model", raw) if isinstance(raw, dict) else raw
        if not isinstance(model, dict):
            raise ValueError("input must be an object or contain object field 'model'")
        result = solve(model, args.max_evaluated, args.max_output)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
