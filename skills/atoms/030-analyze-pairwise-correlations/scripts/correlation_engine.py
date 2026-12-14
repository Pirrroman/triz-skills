#!/usr/bin/env python3
"""Deterministic computation helper for ATOM-030.

The engine deliberately separates profiling from final coefficient calculation.
It does not choose a coefficient from whichever result looks most attractive.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import itertools
import json
import math
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd
import scipy
from scipy import stats


ALLOWED_MODES = {"specified_pairs", "exploratory_map"}
ALLOWED_GOALS = {"descriptive", "inferential"}
ALLOWED_SCALES = {"quantitative", "ordinal", "binary", "nominal"}
ALLOWED_METHODS = {"pearson", "spearman", "kendall_tau_b", "not_applicable"}
ALLOWED_P_METHODS = {"library", "permutation"}
ALLOWED_CORRECTIONS = {"none", "bonferroni", "holm", "fdr_bh"}
ALLOWED_APPROVALS = {"approved", "pending", "rejected", "not_applicable"}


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
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpecError(f"{path} must be a finite number")
    number = float(value)
    if not math.isfinite(number):
        raise SpecError(f"{path} must be a finite number")
    return number


def positive_int(value: Any, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise SpecError(f"{path} must be a positive integer")
    return value


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecError(f"cannot read JSON specification: {exc}") from exc
    if not isinstance(data, dict):
        raise SpecError("$ must be an object")
    return data


def write_json(data: dict[str, Any], path: Path | None) -> None:
    rendered = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    if path is None:
        print(rendered)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_data_path(spec_path: Path, raw_path: str) -> Path:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = (spec_path.parent / path).resolve()
    if not path.is_file():
        raise SpecError(f"data.path does not exist: {path}")
    return path


def load_frame(path: Path, data_spec: dict[str, Any]) -> pd.DataFrame:
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            return pd.read_csv(path, delimiter=data_spec.get("delimiter", ","))
        if suffix in {".tsv", ".tab"}:
            return pd.read_csv(path, delimiter=data_spec.get("delimiter", "\t"))
        if suffix in {".xlsx", ".xls"}:
            return pd.read_excel(path, sheet_name=data_spec.get("sheet_name", 0))
        if suffix in {".parquet", ".pq"}:
            return pd.read_parquet(path)
        if suffix in {".json", ".jsonl"}:
            return pd.read_json(path, lines=suffix == ".jsonl")
    except Exception as exc:  # pandas exposes format-specific error classes
        raise SpecError(f"cannot read data file {path}: {exc}") from exc
    raise SpecError(f"unsupported data format: {suffix}")


def validate_common(spec: dict[str, Any], spec_path: Path) -> tuple[dict[str, Any], Path]:
    require_text(spec, "analysis_id", "$")
    mode = require_text(spec, "mode", "$")
    if mode not in ALLOWED_MODES:
        raise SpecError(f"$.mode must be one of {sorted(ALLOWED_MODES)}")
    goal = require_text(spec, "goal", "$")
    if goal not in ALLOWED_GOALS:
        raise SpecError(f"$.goal must be one of {sorted(ALLOWED_GOALS)}")
    require_text(spec, "decision", "$")
    require_text(spec, "user_of_result", "$")

    task = require_mapping(spec, "research_task", "$")
    if task.get("artifact_id") != "АРТ-001":
        raise SpecError("$.research_task.artifact_id must be АРТ-001")
    for key in ("version", "question", "unit_of_observation"):
        require_text(task, key, "$.research_task")

    data = require_mapping(spec, "data", "$")
    if data.get("artifact_id") != "АРТ-018":
        raise SpecError("$.data.artifact_id must be АРТ-018")
    for key in ("version", "path", "unit_of_observation", "dictionary_ref"):
        require_text(data, key, "$.data")
    independence = require_text(data, "independence_status", "$.data")
    if independence not in {"independent", "dependent", "unknown"}:
        raise SpecError("$.data.independence_status must be independent, dependent, or unknown")
    variables = require_mapping(data, "variables", "$.data")
    if len(variables) < 2:
        raise SpecError("$.data.variables must contain at least two variables")
    for name, metadata in variables.items():
        if not isinstance(name, str) or not name:
            raise SpecError("$.data.variables keys must be non-empty strings")
        if not isinstance(metadata, dict):
            raise SpecError(f"$.data.variables.{name} must be an object")
        scale = metadata.get("scale")
        if scale not in ALLOWED_SCALES:
            raise SpecError(f"$.data.variables.{name}.scale must be one of {sorted(ALLOWED_SCALES)}")
        if scale == "ordinal" and "order" in metadata:
            order = metadata["order"]
            if not isinstance(order, list) or len(order) < 2:
                raise SpecError(f"$.data.variables.{name}.order must contain at least two values")
        missing_codes = metadata.get("missing_codes", [])
        if not isinstance(missing_codes, list):
            raise SpecError(f"$.data.variables.{name}.missing_codes must be an array")

    plan = require_mapping(spec, "analysis_plan", "$")
    if plan.get("missing_policy") != "pairwise_complete":
        raise SpecError("$.analysis_plan.missing_policy must be pairwise_complete")
    level = finite_number(plan.get("confidence_level"), "$.analysis_plan.confidence_level")
    if not 0 < level < 1:
        raise SpecError("$.analysis_plan.confidence_level must be between 0 and 1")
    positive_int(plan.get("bootstrap_iterations"), "$.analysis_plan.bootstrap_iterations")
    positive_int(plan.get("permutation_iterations"), "$.analysis_plan.permutation_iterations")
    if isinstance(plan.get("seed"), bool) or not isinstance(plan.get("seed"), int):
        raise SpecError("$.analysis_plan.seed must be an integer")
    multiple = require_mapping(plan, "multiple_testing", "$.analysis_plan")
    require_text(multiple, "family_id", "$.analysis_plan.multiple_testing")
    correction = require_text(multiple, "method", "$.analysis_plan.multiple_testing")
    if correction not in ALLOWED_CORRECTIONS:
        raise SpecError(
            f"$.analysis_plan.multiple_testing.method must be one of {sorted(ALLOWED_CORRECTIONS)}"
        )
    require_text(multiple, "rationale", "$.analysis_plan.multiple_testing")

    checkpoints = require_mapping(spec, "human_checkpoints", "$")
    for key in (
        "research_question",
        "transformations_and_exclusions",
        "method_and_inference_plan",
        "interpretation_and_use",
    ):
        status = checkpoints.get(key)
        if status not in ALLOWED_APPROVALS:
            raise SpecError(f"$.human_checkpoints.{key} must be one of {sorted(ALLOWED_APPROVALS)}")

    path = resolve_data_path(spec_path, data["path"])
    return data, path


def expand_pairs(spec: dict[str, Any], require_locked: bool) -> list[dict[str, Any]]:
    variables = spec["data"]["variables"]
    raw_pairs = spec.get("pairs")
    if raw_pairs is None:
        if require_locked:
            raise SpecError("$.pairs is required for analyze so every method is explicitly locked")
        variable_set = require_list(spec, "variable_set", "$")
        if len(variable_set) < 2 or any(not isinstance(item, str) for item in variable_set):
            raise SpecError("$.variable_set must contain at least two variable names")
        if len(set(variable_set)) != len(variable_set):
            raise SpecError("$.variable_set contains duplicates")
        unknown = [name for name in variable_set if name not in variables]
        if unknown:
            raise SpecError(f"$.variable_set contains unknown variables: {unknown}")
        raw_pairs = [
            {"id": f"PAIR-{index:04d}", "x": x, "y": y}
            for index, (x, y) in enumerate(itertools.combinations(variable_set, 2), start=1)
        ]
    if not isinstance(raw_pairs, list) or not raw_pairs:
        raise SpecError("$.pairs must be a non-empty array")

    pairs: list[dict[str, Any]] = []
    ids: set[str] = set()
    seen_pairs: set[tuple[str, str]] = set()
    for index, pair in enumerate(raw_pairs):
        path = f"$.pairs[{index}]"
        if not isinstance(pair, dict):
            raise SpecError(f"{path} must be an object")
        pair_id = require_text(pair, "id", path)
        x = require_text(pair, "x", path)
        y = require_text(pair, "y", path)
        if pair_id in ids:
            raise SpecError(f"duplicate pair id: {pair_id}")
        ids.add(pair_id)
        if x == y:
            raise SpecError(f"{path} must contain two different variables")
        if x not in variables or y not in variables:
            raise SpecError(f"{path} refers to unknown variables")
        key = tuple(sorted((x, y)))
        if key in seen_pairs:
            raise SpecError(f"duplicate variable pair: {x}, {y}")
        seen_pairs.add(key)
        if require_locked:
            method = require_text(pair, "method", path)
            if method not in ALLOWED_METHODS:
                raise SpecError(f"{path}.method must be one of {sorted(ALLOWED_METHODS)}")
            require_text(pair, "method_rationale", path)
            require_text(pair, "shape_assessment", path)
            if pair.get("method_selected_before_coefficient") is not True:
                raise SpecError(f"{path}.method_selected_before_coefficient must be true")
            require_text(pair, "method_locked_at", path)
            if method != "not_applicable":
                p_method = pair.get("p_value_method", "library")
                if p_method not in ALLOWED_P_METHODS:
                    raise SpecError(f"{path}.p_value_method must be one of {sorted(ALLOWED_P_METHODS)}")
        pairs.append(dict(pair))
    return pairs


def encoded_series(frame: pd.DataFrame, name: str, metadata: dict[str, Any]) -> pd.Series:
    if name not in frame.columns:
        raise SpecError(f"data column is missing: {name}")
    series = frame[name].copy()
    for code in metadata.get("missing_codes", []):
        series = series.mask(series == code)
    order = metadata.get("order")
    if order is not None:
        mapping = {value: float(index + 1) for index, value in enumerate(order)}
        mapped = series.map(mapping)
        invalid = series.notna() & mapped.isna()
        if invalid.any():
            examples = series[invalid].astype(str).drop_duplicates().head(5).tolist()
            raise SpecError(f"{name} contains values absent from declared order: {examples}")
        return mapped.astype(float)
    numeric = pd.to_numeric(series, errors="coerce")
    invalid = series.notna() & numeric.isna()
    if invalid.any():
        examples = series[invalid].astype(str).drop_duplicates().head(5).tolist()
        raise SpecError(f"{name} contains non-numeric values without an ordinal order: {examples}")
    return numeric.astype(float)


def robust_outlier_count(values: np.ndarray) -> int:
    if values.size < 3:
        return 0
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    if mad > 0:
        score = np.abs(values - median) / (1.4826 * mad)
        return int(np.sum(score > 3.5))
    q1, q3 = np.quantile(values, [0.25, 0.75])
    iqr = float(q3 - q1)
    if iqr <= 0:
        return 0
    return int(np.sum((values < q1 - 1.5 * iqr) | (values > q3 + 1.5 * iqr)))


def safe_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def diagnostics_for_pair(
    frame: pd.DataFrame,
    pair: dict[str, Any],
    variables: dict[str, dict[str, Any]],
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    x_name, y_name = pair["x"], pair["y"]
    x_series = encoded_series(frame, x_name, variables[x_name])
    y_series = encoded_series(frame, y_name, variables[y_name])
    complete = x_series.notna() & y_series.notna()
    x = x_series[complete].to_numpy(dtype=float)
    y = y_series[complete].to_numpy(dtype=float)
    n = int(complete.sum())
    unique_x = int(pd.Series(x).nunique(dropna=True)) if n else 0
    unique_y = int(pd.Series(y).nunique(dropna=True)) if n else 0
    diagnostics = {
        "row_count": int(len(frame)),
        "effective_n": n,
        "missing_x": int(x_series.isna().sum()),
        "missing_y": int(y_series.isna().sum()),
        "missing_either": int((~complete).sum()),
        "unique_x": unique_x,
        "unique_y": unique_y,
        "tie_fraction_x": None if n == 0 else float(1 - unique_x / n),
        "tie_fraction_y": None if n == 0 else float(1 - unique_y / n),
        "min_x": None if n == 0 else safe_float(np.min(x)),
        "max_x": None if n == 0 else safe_float(np.max(x)),
        "min_y": None if n == 0 else safe_float(np.min(y)),
        "max_y": None if n == 0 else safe_float(np.max(y)),
        "robust_outliers_x": robust_outlier_count(x),
        "robust_outliers_y": robust_outlier_count(y),
        "constant_x": unique_x < 2,
        "constant_y": unique_y < 2,
        "low_unique_x": unique_x <= 5,
        "low_unique_y": unique_y <= 5,
    }
    return x, y, diagnostics


def svg_scatter(path: Path, x: np.ndarray, y: np.ndarray, x_label: str, y_label: str) -> None:
    width, height, margin = 760, 520, 64
    path.parent.mkdir(parents=True, exist_ok=True)
    if x.size == 0:
        body = '<text x="380" y="260" text-anchor="middle">No complete pairs</text>'
    else:
        if x.size > 3000:
            indexes = np.linspace(0, x.size - 1, 3000, dtype=int)
            px, py = x[indexes], y[indexes]
        else:
            px, py = x, y
        xmin, xmax = float(np.min(px)), float(np.max(px))
        ymin, ymax = float(np.min(py)), float(np.max(py))
        if xmin == xmax:
            xmin, xmax = xmin - 0.5, xmax + 0.5
        if ymin == ymax:
            ymin, ymax = ymin - 0.5, ymax + 0.5

        def sx(value: float) -> float:
            return margin + (value - xmin) / (xmax - xmin) * (width - 2 * margin)

        def sy(value: float) -> float:
            return height - margin - (value - ymin) / (ymax - ymin) * (height - 2 * margin)

        circles = "\n".join(
            f'<circle cx="{sx(float(a)):.3f}" cy="{sy(float(b)):.3f}" r="2.8" fill="#2563eb" fill-opacity="0.48" />'
            for a, b in zip(px, py)
        )
        body = (
            f'<line x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}" stroke="#111827" />\n'
            f'<line x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}" stroke="#111827" />\n'
            f'{circles}\n'
            f'<text x="{width/2}" y="{height-16}" text-anchor="middle">{html.escape(x_label)}</text>\n'
            f'<text x="18" y="{height/2}" text-anchor="middle" transform="rotate(-90 18 {height/2})">{html.escape(y_label)}</text>\n'
            f'<text x="{margin}" y="{margin-16}" text-anchor="start" font-size="12">n={x.size}</text>'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
        '<rect width="100%" height="100%" fill="white" />\n'
        '<g font-family="Arial, sans-serif" font-size="14" fill="#111827">\n'
        f'{body}\n</g>\n</svg>\n'
    )
    path.write_text(svg, encoding="utf-8")


def environment_info() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def data_artifact_output(data: dict[str, Any], path: Path) -> dict[str, Any]:
    return {
        "artifact_id": "АРТ-018",
        "version": data["version"],
        "path": str(path),
        "sha256": sha256_file(path),
        "unit_of_observation": data["unit_of_observation"],
        "independence_status": data["independence_status"],
        "dictionary_ref": data["dictionary_ref"],
    }


def profile(spec: dict[str, Any], spec_path: Path, plots_dir: Path | None) -> dict[str, Any]:
    data, path = validate_common(spec, spec_path)
    frame = load_frame(path, data)
    pairs = expand_pairs(spec, require_locked=False)
    variables = data["variables"]
    pair_profiles: list[dict[str, Any]] = []
    for pair in pairs:
        x, y, diagnostics = diagnostics_for_pair(frame, pair, variables)
        plot_ref: str | None = None
        if plots_dir is not None:
            plot_path = plots_dir / f"{pair['id']}.svg"
            svg_scatter(plot_path, x, y, pair["x"], pair["y"])
            plot_ref = str(plot_path)
        if diagnostics["effective_n"] == 0:
            status = "insufficient_data"
        elif diagnostics["constant_x"] or diagnostics["constant_y"]:
            status = "not_applicable"
        else:
            status = "ready_for_visual_review"
        pair_profiles.append(
            {
                "pair_id": pair["id"],
                "x": pair["x"],
                "y": pair["y"],
                "x_scale": variables[pair["x"]]["scale"],
                "y_scale": variables[pair["y"]]["scale"],
                "diagnostics": diagnostics,
                "plot_ref": plot_ref,
                "status": status,
            }
        )
    return {
        "atom_id": "030",
        "analysis_id": spec["analysis_id"],
        "status": "draft_pending_method_lock",
        "mode": spec["mode"],
        "goal": spec["goal"],
        "research_task": spec["research_task"],
        "data_artifact": data_artifact_output(data, path),
        "pair_profiles": pair_profiles,
        "computation": {"phase": "profile", "environment": environment_info()},
        "limitations": [
            "Профиль не содержит итоговых коэффициентов и p-значений.",
            "Флаги выбросов не разрешают автоматическое исключение строк.",
            "Форму связи необходимо оценить по графику до фиксации метода.",
        ],
    }


def coefficient_function(method: str) -> Callable[[np.ndarray, np.ndarray], float]:
    if method == "pearson":
        return lambda x, y: float(stats.pearsonr(x, y).statistic)
    if method == "spearman":
        return lambda x, y: float(stats.spearmanr(x, y).statistic)
    if method == "kendall_tau_b":
        return lambda x, y: float(stats.kendalltau(x, y, variant="b").statistic)
    raise SpecError(f"unsupported method: {method}")


def library_p_value(method: str, x: np.ndarray, y: np.ndarray) -> float:
    if method == "pearson":
        return float(stats.pearsonr(x, y).pvalue)
    if method == "spearman":
        return float(stats.spearmanr(x, y).pvalue)
    if method == "kendall_tau_b":
        return float(stats.kendalltau(x, y, variant="b", method="auto").pvalue)
    raise SpecError(f"unsupported method: {method}")


def permutation_p_value(
    method: str,
    x: np.ndarray,
    y: np.ndarray,
    iterations: int,
    rng: np.random.Generator,
) -> float:
    fn = coefficient_function(method)
    observed = abs(fn(x, y))
    exceed = 0
    for _ in range(iterations):
        permuted = rng.permutation(y)
        value = abs(fn(x, permuted))
        if math.isfinite(value) and value >= observed - 1e-15:
            exceed += 1
    return float((exceed + 1) / (iterations + 1))


def bootstrap_interval(
    method: str,
    x: np.ndarray,
    y: np.ndarray,
    level: float,
    iterations: int,
    rng: np.random.Generator,
) -> dict[str, Any] | None:
    fn = coefficient_function(method)
    n = x.size
    values: list[float] = []
    for _ in range(iterations):
        indexes = rng.integers(0, n, size=n)
        sample_x, sample_y = x[indexes], y[indexes]
        if np.unique(sample_x).size < 2 or np.unique(sample_y).size < 2:
            continue
        value = fn(sample_x, sample_y)
        if math.isfinite(value):
            values.append(value)
    minimum_usable = max(100, int(iterations * 0.5))
    if len(values) < minimum_usable:
        return None
    alpha = (1 - level) / 2
    low, high = np.quantile(np.asarray(values), [alpha, 1 - alpha])
    return {
        "level": level,
        "low": float(low),
        "high": float(high),
        "method": "bootstrap_percentile",
        "iterations_requested": iterations,
        "iterations_usable": len(values),
    }


def pearson_fisher_interval(x: np.ndarray, y: np.ndarray, level: float) -> dict[str, Any] | None:
    result = stats.pearsonr(x, y)
    try:
        interval = result.confidence_interval(confidence_level=level)
    except Exception:
        return None
    low, high = safe_float(interval.low), safe_float(interval.high)
    if low is None or high is None:
        return None
    return {"level": level, "low": low, "high": high, "method": "fisher_z"}


def leave_one_out(
    method: str,
    x: np.ndarray,
    y: np.ndarray,
    baseline: float,
    cap: int,
) -> dict[str, Any]:
    fn = coefficient_function(method)
    n = x.size
    if n <= 3:
        return {"status": "not_computed", "reason": "effective_n <= 3"}
    if n <= cap:
        indexes = np.arange(n)
    else:
        indexes = np.unique(np.linspace(0, n - 1, cap, dtype=int))
    values: list[float] = []
    for index in indexes:
        sample_x = np.delete(x, index)
        sample_y = np.delete(y, index)
        if np.unique(sample_x).size < 2 or np.unique(sample_y).size < 2:
            continue
        value = fn(sample_x, sample_y)
        if math.isfinite(value):
            values.append(value)
    if not values:
        return {"status": "not_computed", "reason": "all leave-one-out samples invalid"}
    array = np.asarray(values)
    return {
        "status": "computed",
        "deletions_evaluated": len(values),
        "coefficient_min": float(array.min()),
        "coefficient_max": float(array.max()),
        "max_abs_change": float(np.max(np.abs(array - baseline))),
    }


def alternative_coefficients(primary: str, x: np.ndarray, y: np.ndarray) -> dict[str, float | None]:
    values: dict[str, float | None] = {}
    for method in ("pearson", "spearman", "kendall_tau_b"):
        if method == primary:
            continue
        try:
            value = coefficient_function(method)(x, y)
        except Exception:
            value = math.nan
        values[method] = safe_float(value)
    return values


def adjust_p_values(values: list[float], method: str) -> list[float]:
    m = len(values)
    if m == 0:
        return []
    p = np.asarray(values, dtype=float)
    if method == "none":
        return [float(item) for item in p]
    if method == "bonferroni":
        return [float(item) for item in np.minimum(p * m, 1.0)]
    order = np.argsort(p)
    sorted_p = p[order]
    if method == "holm":
        adjusted_sorted = np.maximum.accumulate((m - np.arange(m)) * sorted_p)
        adjusted_sorted = np.minimum(adjusted_sorted, 1.0)
    elif method == "fdr_bh":
        ranks = np.arange(1, m + 1)
        raw = sorted_p * m / ranks
        adjusted_sorted = np.minimum.accumulate(raw[::-1])[::-1]
        adjusted_sorted = np.minimum(adjusted_sorted, 1.0)
    else:
        raise SpecError(f"unsupported correction method: {method}")
    adjusted = np.empty(m, dtype=float)
    adjusted[order] = adjusted_sorted
    return [float(item) for item in adjusted]


def scales_allow(method: str, x_scale: str, y_scale: str) -> bool:
    if "nominal" in {x_scale, y_scale}:
        return False
    if method == "pearson":
        return x_scale in {"quantitative", "binary"} and y_scale in {"quantitative", "binary"}
    if method in {"spearman", "kendall_tau_b"}:
        return x_scale in {"quantitative", "ordinal", "binary"} and y_scale in {
            "quantitative",
            "ordinal",
            "binary",
        }
    return method == "not_applicable"


def analyze_pair(
    frame: pd.DataFrame,
    pair: dict[str, Any],
    variables: dict[str, dict[str, Any]],
    goal: str,
    independence: str,
    plan: dict[str, Any],
    rng: np.random.Generator,
) -> dict[str, Any]:
    x, y, diagnostics = diagnostics_for_pair(frame, pair, variables)
    method = pair["method"]
    base = {
        "estimate_id": pair["id"],
        "x": pair["x"],
        "y": pair["y"],
        "x_scale": variables[pair["x"]]["scale"],
        "y_scale": variables[pair["y"]]["scale"],
        "method": method,
        "method_rationale": pair["method_rationale"],
        "shape_assessment": pair["shape_assessment"],
        "method_selected_before_coefficient": True,
        "method_locked_at": pair["method_locked_at"],
        "effective_n": diagnostics["effective_n"],
        "missing_policy": "pairwise_complete",
        "diagnostics": diagnostics,
        "inference_applicable": goal == "inferential" and independence == "independent",
        "limitations": [],
    }
    if method == "not_applicable":
        base.update(
            {
                "status": "not_applicable",
                "coefficient": None,
                "direction": None,
                "confidence_interval": None,
                "p_value": None,
                "adjusted_p_value": None,
                "sensitivity": {},
            }
        )
        return base
    if not scales_allow(method, base["x_scale"], base["y_scale"]):
        raise SpecError(
            f"pair {pair['id']}: method {method} is incompatible with scales "
            f"{base['x_scale']}/{base['y_scale']}"
        )
    if diagnostics["constant_x"] or diagnostics["constant_y"]:
        base["limitations"].append("At least one variable is constant in complete pairs.")
        base.update(
            {
                "status": "not_applicable",
                "coefficient": None,
                "direction": None,
                "confidence_interval": None,
                "p_value": None,
                "adjusted_p_value": None,
                "sensitivity": {},
            }
        )
        return base
    if x.size < 3:
        base["limitations"].append("Fewer than three complete pairs; coefficient not computed.")
        base.update(
            {
                "status": "insufficient_data",
                "coefficient": None,
                "direction": None,
                "confidence_interval": None,
                "p_value": None,
                "adjusted_p_value": None,
                "sensitivity": {},
            }
        )
        return base

    fn = coefficient_function(method)
    coefficient = fn(x, y)
    if not math.isfinite(coefficient):
        base["limitations"].append("The selected coefficient is undefined for this pair.")
        base.update(
            {
                "status": "not_applicable",
                "coefficient": None,
                "direction": None,
                "confidence_interval": None,
                "p_value": None,
                "adjusted_p_value": None,
                "sensitivity": {},
            }
        )
        return base

    if coefficient > 0:
        direction = "positive"
    elif coefficient < 0:
        direction = "negative"
    else:
        direction = "zero"

    level = float(plan["confidence_level"])
    interval: dict[str, Any] | None = None
    interval_reason: str | None = None
    if independence != "independent":
        interval_reason = "Row independence is not established."
        base["limitations"].append(interval_reason)
    elif method == "pearson" and goal == "inferential":
        interval = pearson_fisher_interval(x, y, level)
        if interval is None:
            interval_reason = "Fisher interval is unavailable for this sample."
    else:
        interval = bootstrap_interval(
            method,
            x,
            y,
            level,
            int(plan["bootstrap_iterations"]),
            rng,
        )
        if interval is None:
            interval_reason = "Insufficient valid bootstrap resamples."

    p_value: float | None = None
    if goal == "inferential":
        if independence != "independent":
            base["inference_applicable"] = False
        else:
            p_method = pair.get("p_value_method", "library")
            if p_method == "library":
                p_value = library_p_value(method, x, y)
            else:
                p_value = permutation_p_value(
                    method,
                    x,
                    y,
                    int(plan["permutation_iterations"]),
                    rng,
                )
            base["p_value_method"] = p_method

    sensitivity_spec = plan.get("sensitivity", {})
    if not isinstance(sensitivity_spec, dict):
        raise SpecError("$.analysis_plan.sensitivity must be an object when present")
    sensitivity: dict[str, Any] = {}
    if sensitivity_spec.get("leave_one_out", True):
        cap = sensitivity_spec.get("leave_one_out_max_n", 2000)
        if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
            raise SpecError("$.analysis_plan.sensitivity.leave_one_out_max_n must be positive")
        sensitivity["leave_one_out"] = leave_one_out(method, x, y, coefficient, cap)
    if sensitivity_spec.get("alternative_methods", True):
        sensitivity["alternative_coefficients"] = alternative_coefficients(method, x, y)

    base.update(
        {
            "status": "estimated" if base["inference_applicable"] or goal == "descriptive" else "conditional",
            "coefficient": float(coefficient),
            "direction": direction,
            "confidence_interval": interval,
            "confidence_interval_reason": interval_reason,
            "p_value": p_value,
            "adjusted_p_value": None,
            "sensitivity": sensitivity,
        }
    )
    return base


def analyze(spec: dict[str, Any], spec_path: Path) -> dict[str, Any]:
    data, path = validate_common(spec, spec_path)
    pairs = expand_pairs(spec, require_locked=True)
    if spec["goal"] == "inferential" and data["independence_status"] != "independent":
        raise SpecError(
            "inferential analysis requires data.independence_status=independent; "
            "use descriptive output or route to a dependency-aware model"
        )
    plan = spec["analysis_plan"]
    correction = plan["multiple_testing"]["method"]
    active_pairs = [pair for pair in pairs if pair["method"] != "not_applicable"]
    if spec["goal"] == "inferential" and len(active_pairs) > 1 and correction == "none":
        raise SpecError("multiple inferential pairs require fdr_bh, holm, or bonferroni")
    frame = load_frame(path, data)
    rng = np.random.default_rng(int(plan["seed"]))
    estimates = [
        analyze_pair(
            frame,
            pair,
            data["variables"],
            spec["goal"],
            data["independence_status"],
            plan,
            rng,
        )
        for pair in pairs
    ]

    p_indexes: list[int] = []
    p_values: list[float] = []
    for index, estimate in enumerate(estimates):
        value = estimate.get("p_value")
        if value is not None:
            p_indexes.append(index)
            p_values.append(float(value))
    adjusted = adjust_p_values(p_values, correction)
    for index, value in zip(p_indexes, adjusted):
        estimates[index]["adjusted_p_value"] = value

    data_output = data_artifact_output(data, path)
    run_id = plan.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        run_id = f"{spec['analysis_id']}-{data_output['sha256'][:12]}"
    limitations = list(spec.get("limitations", []))
    if any(estimate["status"] in {"not_applicable", "insufficient_data", "conditional"} for estimate in estimates):
        limitations.append("At least one declared pair is not fully estimable under the selected plan.")
    if any(
        estimate["diagnostics"].get("robust_outliers_x", 0) > 0
        or estimate["diagnostics"].get("robust_outliers_y", 0) > 0
        for estimate in estimates
    ):
        limitations.append("Robust outlier flags are present; exclusions require an explicit decision.")

    return {
        "atom_id": "030",
        "analysis_id": spec["analysis_id"],
        "status": "draft_pending_human_validation",
        "mode": spec["mode"],
        "goal": spec["goal"],
        "decision": spec["decision"],
        "user_of_result": spec["user_of_result"],
        "research_task": spec["research_task"],
        "data_artifact": data_output,
        "analysis_plan": {
            **plan,
            "method_locked_before_result": True,
        },
        "human_checkpoints": spec["human_checkpoints"],
        "estimates": estimates,
        "computation": {
            "engine": "python/scipy",
            "environment": environment_info(),
            "run_id": run_id,
            "seed": int(plan["seed"]),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "findings": list(spec.get("findings", [])),
        "limitations": limitations,
        "routing": list(spec.get("routing", [])),
        "sources": list(spec.get("sources", [])),
        "plots_ref": spec.get("plots_ref"),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ATOM-030 deterministic correlation engine")
    subparsers = parser.add_subparsers(dest="command", required=True)
    profile_parser = subparsers.add_parser("profile", help="profile pairs without coefficients")
    profile_parser.add_argument("spec", type=Path)
    profile_parser.add_argument("--output", type=Path)
    profile_parser.add_argument("--plots-dir", type=Path)
    analyze_parser = subparsers.add_parser("analyze", help="calculate locked pairwise estimates")
    analyze_parser.add_argument("spec", type=Path)
    analyze_parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        spec_path = args.spec.resolve()
        spec = load_json(spec_path)
        if args.command == "profile":
            plots_dir = args.plots_dir.resolve() if args.plots_dir else None
            result = profile(spec, spec_path, plots_dir)
        else:
            result = analyze(spec, spec_path)
        write_json(result, args.output)
        return 0
    except SpecError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"ERROR: unexpected computation failure: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
