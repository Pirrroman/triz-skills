#!/usr/bin/env python3
"""Deterministic computation helper for ATOM-031.

The engine consumes an already approved declarative model. It does not select
model structure, probability distributions, dependencies, or evidence.
"""

from __future__ import annotations

import argparse
import ast
import itertools
import json
import math
import platform
import re
import sys
from functools import reduce
from pathlib import Path
from typing import Any, Callable

import numpy as np
import scipy
from scipy import stats


class SpecError(ValueError):
    pass


def require_mapping(parent: dict[str, Any], key: str, path: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise SpecError(f"{path}.{key} must be an object")
    return value


def require_list(parent: dict[str, Any], key: str, path: str) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        raise SpecError(f"{path}.{key} must be an array")
    return value


def require_text(parent: dict[str, Any], key: str, path: str) -> str:
    value = parent.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SpecError(f"{path}.{key} must be a non-empty string")
    return value.strip()


def finite_number(value: Any, path: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise SpecError(f"{path} must be a finite number")
    return float(value)


def positive_number(value: Any, path: str) -> float:
    number = finite_number(value, path)
    if number <= 0:
        raise SpecError(f"{path} must be positive")
    return number


def probability(value: Any, path: str) -> float:
    number = finite_number(value, path)
    if not 0 <= number <= 1:
        raise SpecError(f"{path} must be between 0 and 1")
    return number


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecError(f"cannot read JSON specification: {exc}") from exc
    if not isinstance(value, dict):
        raise SpecError("$ must be a JSON object")
    return value


def write_result(result: dict[str, Any], output: Path | None) -> None:
    rendered = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
    if output is None:
        print(rendered)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered + "\n", encoding="utf-8")


def min_arrays(*values: Any) -> Any:
    return reduce(np.minimum, values)


def max_arrays(*values: Any) -> Any:
    return reduce(np.maximum, values)


FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": np.abs,
    "min": min_arrays,
    "max": max_arrays,
    "sqrt": np.sqrt,
    "log": np.log,
    "exp": np.exp,
    "where": np.where,
    "clip": np.clip,
}


BIN_OPS: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a**b,
    ast.Mod: lambda a, b: a % b,
}


COMPARE_OPS: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Lt: np.less,
    ast.LtE: np.less_equal,
    ast.Gt: np.greater,
    ast.GtE: np.greater_equal,
    ast.Eq: np.equal,
    ast.NotEq: np.not_equal,
}


def evaluate_expression(expression: str, environment: dict[str, np.ndarray], sample_size: int) -> np.ndarray:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise SpecError(f"invalid output expression {expression!r}: {exc}") from exc

    def visit(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float, bool)):
                return node.value
            raise SpecError("expressions may contain only numeric or boolean constants")
        if isinstance(node, ast.Name):
            if node.id not in environment:
                raise SpecError(f"expression references unknown input/output: {node.id}")
            return environment[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in BIN_OPS:
            return BIN_OPS[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.UnaryOp):
            operand = visit(node.operand)
            if isinstance(node.op, ast.USub):
                return -operand
            if isinstance(node.op, ast.UAdd):
                return +operand
            if isinstance(node.op, ast.Not):
                return np.logical_not(operand)
        if isinstance(node, ast.BoolOp):
            values = [visit(item) for item in node.values]
            operator = np.logical_and if isinstance(node.op, ast.And) else np.logical_or
            return reduce(operator, values)
        if isinstance(node, ast.Compare):
            left = visit(node.left)
            checks = []
            for operator_node, comparator_node in zip(node.ops, node.comparators):
                operator = COMPARE_OPS.get(type(operator_node))
                if operator is None:
                    raise SpecError("unsupported comparison operator")
                right = visit(comparator_node)
                checks.append(operator(left, right))
                left = right
            return reduce(np.logical_and, checks)
        if isinstance(node, ast.IfExp):
            return np.where(visit(node.test), visit(node.body), visit(node.orelse))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            function = FUNCTIONS.get(node.func.id)
            if function is None:
                raise SpecError(f"unsupported function: {node.func.id}")
            if node.keywords:
                raise SpecError("keyword arguments are not supported in expressions")
            return function(*(visit(arg) for arg in node.args))
        raise SpecError(f"unsupported expression element: {type(node).__name__}")

    value = np.asarray(visit(tree))
    if value.ndim == 0:
        value = np.full(sample_size, value.item())
    if value.shape != (sample_size,):
        raise SpecError(f"expression must return one value per sample; got shape {value.shape}")
    if not np.all(np.isfinite(value)):
        count = int(np.size(value) - np.count_nonzero(np.isfinite(value)))
        raise SpecError(f"expression produced {count} non-finite values")
    return value


def distribution_family(spec: dict[str, Any], path: str) -> str:
    family = require_text(spec, "family", path).lower()
    supported = {
        "constant",
        "uniform",
        "triangular",
        "normal",
        "truncated_normal",
        "lognormal",
        "beta",
        "gamma",
        "discrete",
    }
    if family not in supported:
        raise SpecError(f"{path}.family must be one of {sorted(supported)}")
    return family


def ppf_distribution(spec: dict[str, Any], uniforms: np.ndarray, path: str) -> np.ndarray:
    family = distribution_family(spec, path)
    u = np.clip(uniforms, np.finfo(float).eps, 1 - np.finfo(float).eps)
    if family == "constant":
        return np.full_like(u, finite_number(spec.get("value"), f"{path}.value"), dtype=float)
    if family == "uniform":
        low = finite_number(spec.get("low"), f"{path}.low")
        high = finite_number(spec.get("high"), f"{path}.high")
        if not low < high:
            raise SpecError(f"{path} requires low < high")
        return stats.uniform(loc=low, scale=high - low).ppf(u)
    if family == "triangular":
        low = finite_number(spec.get("low"), f"{path}.low")
        mode = finite_number(spec.get("mode"), f"{path}.mode")
        high = finite_number(spec.get("high"), f"{path}.high")
        if not low <= mode <= high or low == high:
            raise SpecError(f"{path} requires low <= mode <= high and low < high")
        return stats.triang(c=(mode - low) / (high - low), loc=low, scale=high - low).ppf(u)
    if family == "normal":
        mean = finite_number(spec.get("mean"), f"{path}.mean")
        sd = positive_number(spec.get("sd"), f"{path}.sd")
        return stats.norm(loc=mean, scale=sd).ppf(u)
    if family == "truncated_normal":
        mean = finite_number(spec.get("mean"), f"{path}.mean")
        sd = positive_number(spec.get("sd"), f"{path}.sd")
        low = finite_number(spec.get("low"), f"{path}.low")
        high = finite_number(spec.get("high"), f"{path}.high")
        if not low < high:
            raise SpecError(f"{path} requires low < high")
        return stats.truncnorm((low - mean) / sd, (high - mean) / sd, loc=mean, scale=sd).ppf(u)
    if family == "lognormal":
        meanlog = finite_number(spec.get("meanlog"), f"{path}.meanlog")
        sdlog = positive_number(spec.get("sdlog"), f"{path}.sdlog")
        return stats.lognorm(s=sdlog, scale=math.exp(meanlog)).ppf(u)
    if family == "beta":
        alpha = positive_number(spec.get("alpha"), f"{path}.alpha")
        beta_value = positive_number(spec.get("beta"), f"{path}.beta")
        low = finite_number(spec.get("low", 0.0), f"{path}.low")
        high = finite_number(spec.get("high", 1.0), f"{path}.high")
        if not low < high:
            raise SpecError(f"{path} requires low < high")
        return low + (high - low) * stats.beta(alpha, beta_value).ppf(u)
    if family == "gamma":
        shape = positive_number(spec.get("shape"), f"{path}.shape")
        scale = positive_number(spec.get("scale"), f"{path}.scale")
        loc = finite_number(spec.get("loc", 0.0), f"{path}.loc")
        return stats.gamma(a=shape, loc=loc, scale=scale).ppf(u)
    raise SpecError(f"{path}: discrete distributions are not supported in a copula block")


def sample_independent(spec: dict[str, Any], size: int, rng: np.random.Generator, path: str) -> np.ndarray:
    family = distribution_family(spec, path)
    if family != "discrete":
        return ppf_distribution(spec, rng.random(size), path)
    values = require_list(spec, "values", path)
    raw_probabilities = require_list(spec, "probabilities", path)
    if not values or len(values) != len(raw_probabilities):
        raise SpecError(f"{path}.values and probabilities must have the same non-zero length")
    numeric_values = np.asarray([finite_number(value, f"{path}.values") for value in values])
    probabilities = np.asarray(
        [probability(value, f"{path}.probabilities") for value in raw_probabilities],
        dtype=float,
    )
    if not math.isclose(float(probabilities.sum()), 1.0, rel_tol=1e-9, abs_tol=1e-9):
        raise SpecError(f"{path}.probabilities must sum to 1")
    return rng.choice(numeric_values, size=size, p=probabilities)


def validate_identifier(value: str, path: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise SpecError(f"{path} must be a valid ASCII identifier")
    if value in FUNCTIONS:
        raise SpecError(f"{path} collides with a supported function name")
    return value


def sample_inputs(spec: dict[str, Any], size: int, rng: np.random.Generator) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    inputs = require_list(spec, "inputs", "$")
    if not inputs:
        raise SpecError("$.inputs must contain at least one input")
    definitions: dict[str, dict[str, Any]] = {}
    samples: dict[str, np.ndarray] = {}
    for index, item in enumerate(inputs):
        path = f"$.inputs[{index}]"
        if not isinstance(item, dict):
            raise SpecError(f"{path} must be an object")
        identifier = validate_identifier(require_text(item, "id", path), f"{path}.id")
        if identifier in definitions:
            raise SpecError(f"duplicate input id: {identifier}")
        distribution = require_mapping(item, "distribution", path)
        definitions[identifier] = distribution
        samples[identifier] = sample_independent(distribution, size, rng, f"{path}.distribution")

    dependence = spec.get("dependence")
    diagnostics: dict[str, Any] = {"method": "independent"}
    if dependence is None:
        return samples, diagnostics
    if not isinstance(dependence, dict):
        raise SpecError("$.dependence must be an object")
    method = require_text(dependence, "method", "$.dependence").lower()
    if method != "gaussian_copula":
        raise SpecError("$.dependence.method currently supports only gaussian_copula")
    require_text(dependence, "rationale", "$.dependence")
    variables = require_list(dependence, "variables", "$.dependence")
    if len(variables) < 2 or len(set(variables)) != len(variables):
        raise SpecError("$.dependence.variables must contain at least two unique input ids")
    unknown = [value for value in variables if value not in definitions]
    if unknown:
        raise SpecError(f"$.dependence.variables contains unknown inputs: {unknown}")
    for variable in variables:
        family = distribution_family(definitions[variable], f"distribution[{variable}]")
        if family in {"constant", "discrete"}:
            raise SpecError("gaussian_copula variables must have non-constant continuous distributions")

    matrix = np.asarray(dependence.get("correlation"), dtype=float)
    expected = (len(variables), len(variables))
    if matrix.shape != expected or not np.all(np.isfinite(matrix)):
        raise SpecError(f"$.dependence.correlation must be a finite {expected} matrix")
    if not np.allclose(matrix, matrix.T, atol=1e-10):
        raise SpecError("$.dependence.correlation must be symmetric")
    if not np.allclose(np.diag(matrix), 1.0, atol=1e-10):
        raise SpecError("$.dependence.correlation must have a unit diagonal")
    if np.min(np.linalg.eigvalsh(matrix)) < -1e-10:
        raise SpecError("$.dependence.correlation must be positive semidefinite")

    normals = rng.multivariate_normal(np.zeros(len(variables)), matrix, size=size)
    uniforms = stats.norm.cdf(normals)
    for column, variable in enumerate(variables):
        samples[variable] = ppf_distribution(
            definitions[variable], uniforms[:, column], f"distribution[{variable}]"
        )
    realized = np.corrcoef(np.column_stack([samples[value] for value in variables]), rowvar=False)
    diagnostics = {
        "method": "gaussian_copula",
        "variables": variables,
        "specified_latent_correlation": matrix.tolist(),
        "realized_pearson_correlation": realized.tolist(),
    }
    return samples, diagnostics


def threshold_mask(values: np.ndarray, operator: str, threshold: float) -> np.ndarray:
    operations: dict[str, Callable[[Any, Any], Any]] = {
        ">": np.greater,
        ">=": np.greater_equal,
        "<": np.less,
        "<=": np.less_equal,
        "==": np.equal,
        "!=": np.not_equal,
    }
    function = operations.get(operator)
    if function is None:
        raise SpecError(f"unsupported threshold operator: {operator}")
    return function(values, threshold)


def summarize_inputs(samples: dict[str, np.ndarray]) -> dict[str, Any]:
    return {
        key: {
            "mean": float(np.mean(values)),
            "std": float(np.std(values, ddof=1)) if values.size > 1 else 0.0,
            "min": float(np.min(values)),
            "median": float(np.median(values)),
            "max": float(np.max(values)),
        }
        for key, values in samples.items()
    }


def batch_quantile_diagnostics(values: np.ndarray, quantiles: list[float], batch_count: int) -> dict[str, Any]:
    if batch_count < 2 or batch_count > values.size:
        raise SpecError("$.sampling.batch_count must be between 2 and sample_size")
    batches = np.array_split(values, batch_count)
    result: dict[str, Any] = {}
    for quantile in quantiles:
        estimates = np.asarray([np.quantile(batch, quantile) for batch in batches])
        result[str(quantile)] = {
            "batch_estimate_mean": float(np.mean(estimates)),
            "batch_estimate_sd": float(np.std(estimates, ddof=1)),
            "batch_min": float(np.min(estimates)),
            "batch_max": float(np.max(estimates)),
        }
    return result


def propagate(spec: dict[str, Any]) -> dict[str, Any]:
    if spec.get("mode") != "uncertainty_propagation":
        raise SpecError("$.mode must be uncertainty_propagation for propagate")
    analysis_id = require_text(spec, "analysis_id", "$")
    model = require_mapping(spec, "model", "$")
    model_id = require_text(model, "id", "$.model")
    model_version = require_text(model, "version", "$.model")
    if model.get("approval_status") != "approved":
        raise SpecError("$.model.approval_status must be approved before computation")
    outputs_spec = require_list(model, "outputs", "$.model")
    if not outputs_spec:
        raise SpecError("$.model.outputs must contain at least one output")

    sampling = require_mapping(spec, "sampling", "$")
    sample_size = sampling.get("sample_size")
    if not isinstance(sample_size, int) or isinstance(sample_size, bool) or sample_size < 100:
        raise SpecError("$.sampling.sample_size must be an integer of at least 100")
    seed = sampling.get("seed")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise SpecError("$.sampling.seed must be a non-negative integer")
    batch_count = sampling.get("batch_count", 20)
    if not isinstance(batch_count, int) or isinstance(batch_count, bool):
        raise SpecError("$.sampling.batch_count must be an integer")

    rng = np.random.default_rng(seed)
    environment, dependence_diagnostics = sample_inputs(spec, sample_size, rng)
    outputs: dict[str, np.ndarray] = {}
    for index, output in enumerate(outputs_spec):
        path = f"$.model.outputs[{index}]"
        if not isinstance(output, dict):
            raise SpecError(f"{path} must be an object")
        output_id = validate_identifier(require_text(output, "id", path), f"{path}.id")
        if output_id in environment:
            raise SpecError(f"output id collides with an input: {output_id}")
        expression = require_text(output, "expression", path)
        values = evaluate_expression(expression, {**environment, **outputs}, sample_size)
        outputs[output_id] = values.astype(float)

    constraints_result = []
    overall_status = "adequate"
    for index, constraint in enumerate(model.get("constraints", [])):
        path = f"$.model.constraints[{index}]"
        if isinstance(constraint, str):
            name, expression = f"constraint_{index + 1}", constraint
        elif isinstance(constraint, dict):
            name = require_text(constraint, "name", path)
            expression = require_text(constraint, "expression", path)
        else:
            raise SpecError(f"{path} must be a string or object")
        mask = evaluate_expression(expression, {**environment, **outputs}, sample_size).astype(bool)
        violations = int(np.count_nonzero(~mask))
        constraints_result.append(
            {"name": name, "expression": expression, "violations": violations, "rate": violations / sample_size}
        )
        if violations:
            overall_status = "constraint_violations"

    targets = require_list(spec, "targets", "$")
    if not targets:
        raise SpecError("$.targets must contain at least one target output")
    estimates = []
    seen_targets: set[str] = set()
    for index, target in enumerate(targets):
        path = f"$.targets[{index}]"
        if not isinstance(target, dict):
            raise SpecError(f"{path} must be an object")
        output_id = require_text(target, "output_id", path)
        if output_id not in outputs:
            raise SpecError(f"{path}.output_id references unknown output: {output_id}")
        if output_id in seen_targets:
            raise SpecError(f"duplicate target for output: {output_id}")
        seen_targets.add(output_id)
        raw_quantiles = target.get("quantiles", [0.05, 0.5, 0.95])
        if not isinstance(raw_quantiles, list) or not raw_quantiles:
            raise SpecError(f"{path}.quantiles must be a non-empty array")
        quantiles = sorted({probability(value, f"{path}.quantiles") for value in raw_quantiles})
        values = outputs[output_id]
        thresholds = []
        for threshold_index, threshold_spec in enumerate(target.get("thresholds", [])):
            threshold_path = f"{path}.thresholds[{threshold_index}]"
            if not isinstance(threshold_spec, dict):
                raise SpecError(f"{threshold_path} must be an object")
            operator = require_text(threshold_spec, "operator", threshold_path)
            threshold = finite_number(threshold_spec.get("value"), f"{threshold_path}.value")
            mask = threshold_mask(values, operator, threshold)
            estimate = float(np.mean(mask))
            mcse = math.sqrt(estimate * (1 - estimate) / sample_size)
            thresholds.append(
                {
                    "operator": operator,
                    "threshold": threshold,
                    "probability": estimate,
                    "mcse": mcse,
                }
            )
        estimates.append(
            {
                "output_id": output_id,
                "mean": float(np.mean(values)),
                "median": float(np.median(values)),
                "std": float(np.std(values, ddof=1)),
                "min": float(np.min(values)),
                "max": float(np.max(values)),
                "quantiles": {str(q): float(np.quantile(values, q)) for q in quantiles},
                "threshold_probabilities": thresholds,
                "batch_quantile_diagnostics": batch_quantile_diagnostics(values, quantiles, batch_count),
                "diagnostic_status": overall_status,
            }
        )

    missing_targets = sorted(set(outputs) - seen_targets)
    return {
        "atom_id": "031",
        "analysis_id": analysis_id,
        "mode": "uncertainty_propagation",
        "model": {"id": model_id, "version": model_version, "approval_status": "approved"},
        "computation": {
            "method": "monte_carlo",
            "sample_size": sample_size,
            "seed": seed,
            "batch_count": batch_count,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
        },
        "input_diagnostics": summarize_inputs(environment),
        "dependence_diagnostics": dependence_diagnostics,
        "constraint_diagnostics": constraints_result,
        "estimates": estimates,
        "diagnostics": {
            "overall_status": overall_status,
            "ready_for_interpretation": overall_status == "adequate",
            "outputs_without_targets": missing_targets,
        },
    }


def topological_nodes(nodes: list[dict[str, Any]]) -> tuple[list[str], dict[str, dict[str, Any]]]:
    by_id: dict[str, dict[str, Any]] = {}
    for index, node in enumerate(nodes):
        path = f"$.model.nodes[{index}]"
        if not isinstance(node, dict):
            raise SpecError(f"{path} must be an object")
        node_id = require_text(node, "id", path)
        if node_id in by_id:
            raise SpecError(f"duplicate Bayesian node id: {node_id}")
        states = require_list(node, "states", path)
        if len(states) < 2 or any(not isinstance(value, str) or not value for value in states):
            raise SpecError(f"{path}.states must contain at least two non-empty strings")
        if len(set(states)) != len(states):
            raise SpecError(f"{path}.states must be unique")
        parents = require_list(node, "parents", path)
        if any(not isinstance(value, str) or not value for value in parents):
            raise SpecError(f"{path}.parents must contain node ids")
        if len(set(parents)) != len(parents):
            raise SpecError(f"{path}.parents must be unique")
        require_mapping(node, "cpt", path)
        by_id[node_id] = node

    for node_id, node in by_id.items():
        unknown = [parent for parent in node["parents"] if parent not in by_id]
        if unknown:
            raise SpecError(f"node {node_id} has unknown parents: {unknown}")
        if node_id in node["parents"]:
            raise SpecError(f"node {node_id} cannot be its own parent")

    remaining = set(by_id)
    ordered: list[str] = []
    while remaining:
        ready = sorted(node_id for node_id in remaining if set(by_id[node_id]["parents"]).issubset(ordered))
        if not ready:
            raise SpecError("Bayesian network contains a cycle")
        ordered.extend(ready)
        remaining.difference_update(ready)
    return ordered, by_id


def cpt_key(node: dict[str, Any], assignment: dict[str, str]) -> str:
    return ",".join(f"{parent}={assignment[parent]}" for parent in node["parents"])


def validate_cpts(ordered: list[str], nodes: dict[str, dict[str, Any]]) -> None:
    for node_id in ordered:
        node = nodes[node_id]
        parents = node["parents"]
        parent_states = [nodes[parent]["states"] for parent in parents]
        combinations = itertools.product(*parent_states) if parents else [()]
        cpt = node["cpt"]
        expected_keys = set()
        for combination in combinations:
            assignment = dict(zip(parents, combination))
            key = cpt_key(node, assignment)
            expected_keys.add(key)
            row = cpt.get(key)
            if not isinstance(row, list) or len(row) != len(node["states"]):
                raise SpecError(f"node {node_id} CPT row {key!r} must match its states")
            values = [probability(value, f"CPT[{node_id}][{key}]") for value in row]
            if not math.isclose(sum(values), 1.0, rel_tol=1e-9, abs_tol=1e-9):
                raise SpecError(f"node {node_id} CPT row {key!r} must sum to 1")
        extra = set(cpt) - expected_keys
        if extra:
            raise SpecError(f"node {node_id} CPT has unexpected rows: {sorted(extra)}")


def joint_probability(
    assignment: dict[str, str], ordered: list[str], nodes: dict[str, dict[str, Any]]
) -> float:
    result = 1.0
    for node_id in ordered:
        node = nodes[node_id]
        key = cpt_key(node, assignment)
        state_index = node["states"].index(assignment[node_id])
        result *= float(node["cpt"][key][state_index])
    return result


def query_marginal(
    query: str,
    evidence: dict[str, str],
    assignments: list[dict[str, str]],
    probabilities: np.ndarray,
    nodes: dict[str, dict[str, Any]],
) -> tuple[dict[str, float], float]:
    evidence_mask = np.asarray(
        [all(assignment[key] == value for key, value in evidence.items()) for assignment in assignments]
    )
    evidence_probability = float(probabilities[evidence_mask].sum())
    if evidence_probability <= 0:
        raise SpecError("evidence has zero probability under the model")
    result = {}
    for state in nodes[query]["states"]:
        mask = np.asarray(
            [
                assignment[query] == state
                and all(assignment[key] == value for key, value in evidence.items())
                for assignment in assignments
            ]
        )
        result[state] = float(probabilities[mask].sum() / evidence_probability)
    return result, evidence_probability


def bayes(spec: dict[str, Any]) -> dict[str, Any]:
    if spec.get("mode") != "conditional_inference":
        raise SpecError("$.mode must be conditional_inference for bayes")
    analysis_id = require_text(spec, "analysis_id", "$")
    model = require_mapping(spec, "model", "$")
    model_id = require_text(model, "id", "$.model")
    model_version = require_text(model, "version", "$.model")
    if model.get("approval_status") != "approved":
        raise SpecError("$.model.approval_status must be approved before inference")
    ordered, nodes = topological_nodes(require_list(model, "nodes", "$.model"))
    validate_cpts(ordered, nodes)

    evidence = require_mapping(spec, "evidence", "$")
    for node_id, state in evidence.items():
        if node_id not in nodes:
            raise SpecError(f"evidence references unknown node: {node_id}")
        if state not in nodes[node_id]["states"]:
            raise SpecError(f"evidence state {state!r} is invalid for node {node_id}")
    queries = require_list(spec, "queries", "$")
    if not queries or any(not isinstance(value, str) for value in queries):
        raise SpecError("$.queries must contain at least one node id")
    if len(set(queries)) != len(queries):
        raise SpecError("$.queries must be unique")
    unknown_queries = [value for value in queries if value not in nodes]
    if unknown_queries:
        raise SpecError(f"queries reference unknown nodes: {unknown_queries}")

    assignment_count = math.prod(len(nodes[node_id]["states"]) for node_id in ordered)
    max_assignments = spec.get("max_assignments", 1_000_000)
    if not isinstance(max_assignments, int) or isinstance(max_assignments, bool) or max_assignments <= 0:
        raise SpecError("$.max_assignments must be a positive integer")
    if assignment_count > max_assignments:
        raise SpecError(
            f"exact enumeration requires {assignment_count} assignments, above max_assignments={max_assignments}"
        )

    assignments = [
        dict(zip(ordered, values))
        for values in itertools.product(*(nodes[node_id]["states"] for node_id in ordered))
    ]
    probabilities = np.asarray(
        [joint_probability(assignment, ordered, nodes) for assignment in assignments],
        dtype=float,
    )
    if not math.isclose(float(probabilities.sum()), 1.0, rel_tol=1e-9, abs_tol=1e-9):
        raise SpecError("joint probability does not sum to 1")

    estimates = []
    evidence_probability = 1.0
    for query in queries:
        prior, _ = query_marginal(query, {}, assignments, probabilities, nodes)
        posterior, evidence_probability = query_marginal(
            query, evidence, assignments, probabilities, nodes
        )
        estimates.append({"query": query, "prior": prior, "posterior": posterior})

    return {
        "atom_id": "031",
        "analysis_id": analysis_id,
        "mode": "conditional_inference",
        "model": {"id": model_id, "version": model_version, "approval_status": "approved"},
        "evidence": evidence,
        "evidence_probability": evidence_probability,
        "estimates": estimates,
        "computation": {
            "method": "exact_enumeration",
            "node_count": len(nodes),
            "assignment_count": assignment_count,
            "python": platform.python_version(),
        },
        "diagnostics": {
            "overall_status": "adequate",
            "cpt_validation": "passed",
            "acyclicity": "passed",
            "ready_for_interpretation": True,
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("propagate", "bayes"):
        child = subparsers.add_parser(command)
        child.add_argument("spec", type=Path)
        child.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        specification = load_json(args.spec)
        result = propagate(specification) if args.command == "propagate" else bayes(specification)
        write_result(result, args.output)
        return 0
    except SpecError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
