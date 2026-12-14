#!/usr/bin/env python3
"""Compute prespecified descriptive, agreement, and stability metrics for a Delphi round."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ENGINE_VERSION = "1.0.0"
ITEM_TYPES = {"ordinal", "continuous", "categorical", "ranking"}
RESPONSE_STATUSES = {"valid", "missing", "technical_invalid", "withdrawn"}
CONSENSUS_METHODS = {
    "none",
    "iqr_max",
    "share_in_range_min",
    "category_share_min",
    "kendall_w_min",
}
STABILITY_METHODS = {
    "none",
    "median_abs_change_max",
    "share_within_delta_min",
    "group_median_change_max",
    "share_unchanged_min",
}


class InputError(ValueError):
    pass


def is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def require_mapping(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"{path}: ожидался объект")
    return value


def require_list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        raise InputError(f"{path}: ожидался массив")
    return value


def require_text(obj: dict[str, Any], key: str, path: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{path}.{key}: ожидалась непустая строка")
    return value.strip()


def require_number(obj: dict[str, Any], key: str, path: str) -> float:
    value = obj.get(key)
    if not is_number(value):
        raise InputError(f"{path}.{key}: ожидалось конечное число")
    return float(value)


def quantile(values: list[float], probability: float) -> float:
    if not values:
        raise InputError("невозможно вычислить квантиль пустого массива")
    if not 0 <= probability <= 1:
        raise InputError("вероятность квантиля должна быть от 0 до 1")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def normalize_number(value: float) -> int | float:
    if math.isclose(value, round(value), rel_tol=0.0, abs_tol=1e-12):
        return int(round(value))
    return value


def numeric_summary(values: list[float]) -> dict[str, Any]:
    q1 = quantile(values, 0.25)
    median = quantile(values, 0.5)
    q3 = quantile(values, 0.75)
    counts = Counter(str(normalize_number(value)) for value in values)
    return {
        "n": len(values),
        "mean": statistics.fmean(values),
        "median": median,
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "minimum": min(values),
        "maximum": max(values),
        "distribution": dict(sorted(counts.items())),
    }


def categorical_summary(values: list[str]) -> dict[str, Any]:
    counts = Counter(values)
    distribution = {
        category: {"count": count, "share": count / len(values)}
        for category, count in sorted(counts.items())
    }
    mode_count = max(counts.values())
    modes = sorted(category for category, count in counts.items() if count == mode_count)
    return {
        "n": len(values),
        "distribution": distribution,
        "modes": modes,
        "mode_share": mode_count / len(values),
    }


def validate_ranking(value: Any, expected: set[str] | None, path: str) -> tuple[list[str], set[str]]:
    if not isinstance(value, list) or len(value) < 2:
        raise InputError(f"{path}: ранжирование должно быть массивом минимум из двух вариантов")
    ranking = [str(item) for item in value]
    if any(not item.strip() for item in ranking):
        raise InputError(f"{path}: пустой вариант в ранжировании")
    if len(set(ranking)) != len(ranking):
        raise InputError(f"{path}: варианты в ранжировании должны быть уникальны")
    candidate_set = set(ranking)
    if expected is not None and candidate_set != expected:
        raise InputError(f"{path}: все полные ранжирования должны содержать одинаковый набор вариантов")
    return ranking, candidate_set


def ranking_summary(values: list[list[str]]) -> dict[str, Any]:
    candidates = values[0]
    n_raters = len(values)
    n_candidates = len(candidates)
    rank_sums = {candidate: 0.0 for candidate in candidates}
    for ranking in values:
        for rank, candidate in enumerate(ranking, start=1):
            rank_sums[candidate] += rank
    mean_rank = {candidate: rank_sums[candidate] / n_raters for candidate in candidates}
    mean_sum = n_raters * (n_candidates + 1) / 2
    squared = sum((total - mean_sum) ** 2 for total in rank_sums.values())
    denominator = n_raters**2 * (n_candidates**3 - n_candidates)
    kendall_w = 12 * squared / denominator if denominator else 0.0
    ordered = sorted(mean_rank.items(), key=lambda pair: (pair[1], pair[0]))
    return {
        "n": n_raters,
        "candidate_count": n_candidates,
        "mean_ranks": dict(ordered),
        "kendall_w": kendall_w,
    }


def validate_threshold(value: Any, path: str) -> float:
    if not is_number(value):
        raise InputError(f"{path}: порог должен быть конечным числом")
    return float(value)


def classify_consensus(
    rule: dict[str, Any], item_type: str, values: list[Any], summary: dict[str, Any], minimum: int
) -> dict[str, Any]:
    method = rule.get("method", "none")
    if method not in CONSENSUS_METHODS:
        raise InputError(f"consensus_rule.method: недопустимый метод {method!r}")
    result: dict[str, Any] = {"method": method, "status": "not_assessed", "metric": None}
    if method == "none":
        return result
    if len(values) < minimum:
        result["status"] = "insufficient_responses"
        return result

    if method == "iqr_max":
        if item_type not in {"ordinal", "continuous"}:
            raise InputError("iqr_max применим только к ordinal/continuous")
        threshold = validate_threshold(rule.get("threshold"), "consensus_rule.threshold")
        metric = float(summary["iqr"])
        met = metric <= threshold
    elif method == "share_in_range_min":
        if item_type not in {"ordinal", "continuous"}:
            raise InputError("share_in_range_min применим только к ordinal/continuous")
        lower = validate_threshold(rule.get("lower"), "consensus_rule.lower")
        upper = validate_threshold(rule.get("upper"), "consensus_rule.upper")
        threshold = validate_threshold(rule.get("threshold"), "consensus_rule.threshold")
        if lower > upper:
            raise InputError("consensus_rule: lower не может превышать upper")
        metric = sum(lower <= float(value) <= upper for value in values) / len(values)
        met = metric >= threshold
        result["range"] = [lower, upper]
    elif method == "category_share_min":
        if item_type != "categorical":
            raise InputError("category_share_min применим только к categorical")
        categories = rule.get("categories")
        if not isinstance(categories, list) or not categories:
            raise InputError("consensus_rule.categories должен быть непустым массивом")
        category_set = {str(value) for value in categories}
        threshold = validate_threshold(rule.get("threshold"), "consensus_rule.threshold")
        metric = sum(str(value) in category_set for value in values) / len(values)
        met = metric >= threshold
        result["categories"] = sorted(category_set)
    else:
        if item_type != "ranking":
            raise InputError("kendall_w_min применим только к ranking")
        threshold = validate_threshold(rule.get("threshold"), "consensus_rule.threshold")
        metric = float(summary["kendall_w"])
        met = metric >= threshold

    result.update({"status": "met" if met else "not_met", "metric": metric, "threshold": threshold})
    return result


def stability_metrics(
    item_type: str,
    current: dict[str, Any],
    previous: dict[str, Any],
) -> dict[str, Any]:
    matched = sorted(set(current) & set(previous))
    if not matched:
        return {"matched_experts": 0}
    unchanged = sum(current[expert] == previous[expert] for expert in matched) / len(matched)
    result: dict[str, Any] = {"matched_experts": len(matched), "share_unchanged": unchanged}
    if item_type in {"ordinal", "continuous"}:
        changes = [abs(float(current[expert]) - float(previous[expert])) for expert in matched]
        result.update(
            {
                "median_abs_change": quantile(changes, 0.5),
                "group_median_change": abs(
                    quantile([float(current[expert]) for expert in matched], 0.5)
                    - quantile([float(previous[expert]) for expert in matched], 0.5)
                ),
            }
        )
    return result


def classify_stability(
    rule: dict[str, Any], item_type: str, metrics: dict[str, Any], minimum: int
) -> dict[str, Any]:
    method = rule.get("method", "none")
    if method not in STABILITY_METHODS:
        raise InputError(f"stability_rule.method: недопустимый метод {method!r}")
    result: dict[str, Any] = {"method": method, "status": "not_assessed", "metric": None}
    if method == "none":
        return result
    matched = int(metrics.get("matched_experts", 0))
    if matched < minimum:
        result["status"] = "insufficient_responses"
        return result

    threshold = validate_threshold(rule.get("threshold"), "stability_rule.threshold")
    if method == "median_abs_change_max":
        if item_type not in {"ordinal", "continuous"}:
            raise InputError("median_abs_change_max применим только к ordinal/continuous")
        metric = float(metrics["median_abs_change"])
        met = metric <= threshold
    elif method == "share_within_delta_min":
        if item_type not in {"ordinal", "continuous"}:
            raise InputError("share_within_delta_min применим только к ordinal/continuous")
        delta = validate_threshold(rule.get("delta"), "stability_rule.delta")
        changes = metrics.get("absolute_changes")
        if not isinstance(changes, list):
            raise InputError("внутренняя ошибка: отсутствуют absolute_changes")
        metric = sum(float(change) <= delta for change in changes) / len(changes)
        met = metric >= threshold
        result["delta"] = delta
    elif method == "group_median_change_max":
        if item_type not in {"ordinal", "continuous"}:
            raise InputError("group_median_change_max применим только к ordinal/continuous")
        metric = float(metrics["group_median_change"])
        met = metric <= threshold
    else:
        metric = float(metrics["share_unchanged"])
        met = metric >= threshold

    result.update({"status": "met" if met else "not_met", "metric": metric, "threshold": threshold})
    return result


def parse_responses(items: dict[str, dict[str, Any]], raw: Any, path: str) -> dict[str, dict[str, Any]]:
    rows = require_list(raw, path)
    by_item: dict[str, dict[str, Any]] = defaultdict(dict)
    seen: set[tuple[str, str]] = set()
    ranking_sets: dict[str, set[str]] = {}
    for index, row_value in enumerate(rows):
        row_path = f"{path}[{index}]"
        row = require_mapping(row_value, row_path)
        expert_id = require_text(row, "expert_id", row_path)
        item_id = require_text(row, "item_id", row_path)
        if item_id not in items:
            raise InputError(f"{row_path}.item_id: неизвестный элемент {item_id!r}")
        key = (expert_id, item_id)
        if key in seen:
            raise InputError(f"{row_path}: дублирующийся ответ эксперта на элемент")
        seen.add(key)
        status = row.get("status", "valid")
        if status not in RESPONSE_STATUSES:
            raise InputError(f"{row_path}.status: недопустимый статус {status!r}")
        if status != "valid":
            by_item[item_id][expert_id] = {"status": status, "value": None}
            continue
        value = row.get("value")
        item_type = items[item_id]["type"]
        if item_type in {"ordinal", "continuous"}:
            if not is_number(value):
                raise InputError(f"{row_path}.value: ожидалось конечное число")
            normalized: Any = float(value)
        elif item_type == "categorical":
            if not isinstance(value, str) or not value.strip():
                raise InputError(f"{row_path}.value: ожидалась непустая категория")
            normalized = value.strip()
        else:
            normalized, candidate_set = validate_ranking(
                value, ranking_sets.get(item_id), f"{row_path}.value"
            )
            ranking_sets[item_id] = candidate_set
        by_item[item_id][expert_id] = {"status": status, "value": normalized}
    return by_item


def analyze(data: dict[str, Any]) -> dict[str, Any]:
    spec_id = require_text(data, "spec_id", "$")
    spec_version = require_text(data, "spec_version", "$")
    round_obj = require_mapping(data.get("round"), "$.round")
    round_number = round_obj.get("number")
    if not isinstance(round_number, int) or isinstance(round_number, bool) or round_number < 1:
        raise InputError("$.round.number: ожидалось целое число не меньше 1")
    instrument_id = require_text(round_obj, "instrument_id", "$.round")
    instrument_version = require_text(round_obj, "instrument_version", "$.round")

    item_rows = require_list(data.get("items"), "$.items")
    if not item_rows:
        raise InputError("$.items: нужен хотя бы один элемент")
    items: dict[str, dict[str, Any]] = {}
    for index, item_value in enumerate(item_rows):
        path = f"$.items[{index}]"
        item = require_mapping(item_value, path)
        item_id = require_text(item, "id", path)
        if item_id in items:
            raise InputError(f"{path}.id: дублирующийся ИД")
        item_type = item.get("type")
        if item_type not in ITEM_TYPES:
            raise InputError(f"{path}.type: ожидался один из {sorted(ITEM_TYPES)}")
        minimum = item.get("minimum_responses", 2)
        if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 1:
            raise InputError(f"{path}.minimum_responses: ожидалось положительное целое")
        consensus_rule = require_mapping(item.get("consensus_rule", {"method": "none"}), f"{path}.consensus_rule")
        stability_rule = require_mapping(item.get("stability_rule", {"method": "none"}), f"{path}.stability_rule")
        items[item_id] = {
            "id": item_id,
            "version": str(item.get("version", "")),
            "type": item_type,
            "minimum_responses": minimum,
            "consensus_rule": consensus_rule,
            "stability_rule": stability_rule,
        }

    current = parse_responses(items, data.get("responses"), "$.responses")
    previous = parse_responses(items, data.get("previous_responses", []), "$.previous_responses")
    current_experts = {expert for item in current.values() for expert in item}
    previous_experts = {expert for item in previous.values() for expert in item}

    output_items: list[dict[str, Any]] = []
    for item_id, item in items.items():
        current_rows = current.get(item_id, {})
        previous_rows = previous.get(item_id, {})
        current_valid = {
            expert: row["value"] for expert, row in current_rows.items() if row["status"] == "valid"
        }
        previous_valid = {
            expert: row["value"] for expert, row in previous_rows.items() if row["status"] == "valid"
        }
        values = list(current_valid.values())
        missing_by_status = Counter(row["status"] for row in current_rows.values() if row["status"] != "valid")
        result: dict[str, Any] = {
            "item_id": item_id,
            "item_version": item["version"],
            "type": item["type"],
            "received_records": len(current_rows),
            "valid_responses": len(values),
            "nonvalid_by_status": dict(sorted(missing_by_status.items())),
        }
        if not values:
            result.update(
                {
                    "descriptive": None,
                    "consensus": {
                        "method": item["consensus_rule"].get("method", "none"),
                        "status": "insufficient_responses",
                        "metric": None,
                    },
                    "stability_metrics": {"matched_experts": 0},
                    "stability": {
                        "method": item["stability_rule"].get("method", "none"),
                        "status": "insufficient_responses",
                        "metric": None,
                    },
                }
            )
            output_items.append(result)
            continue

        if item["type"] in {"ordinal", "continuous"}:
            descriptive = numeric_summary([float(value) for value in values])
        elif item["type"] == "categorical":
            descriptive = categorical_summary([str(value) for value in values])
        else:
            descriptive = ranking_summary(values)

        metrics = stability_metrics(item["type"], current_valid, previous_valid)
        if item["type"] in {"ordinal", "continuous"} and metrics.get("matched_experts"):
            matched = sorted(set(current_valid) & set(previous_valid))
            metrics["absolute_changes"] = [
                abs(float(current_valid[expert]) - float(previous_valid[expert])) for expert in matched
            ]
        consensus = classify_consensus(
            item["consensus_rule"], item["type"], values, descriptive, item["minimum_responses"]
        )
        stability = classify_stability(
            item["stability_rule"], item["type"], metrics, item["minimum_responses"]
        )
        metrics.pop("absolute_changes", None)
        result.update(
            {
                "descriptive": descriptive,
                "consensus": consensus,
                "stability_metrics": metrics,
                "stability": stability,
            }
        )
        output_items.append(result)

    attrition: dict[str, Any] = {
        "current_observed_experts": len(current_experts),
        "previous_observed_experts": len(previous_experts),
        "matched_experts": len(current_experts & previous_experts),
        "lost_expert_ids": sorted(previous_experts - current_experts),
        "new_expert_ids": sorted(current_experts - previous_experts),
    }
    if previous_experts:
        attrition["observed_attrition_share"] = len(previous_experts - current_experts) / len(previous_experts)
    else:
        attrition["observed_attrition_share"] = None

    return {
        "engine": "delphi_engine",
        "engine_version": ENGINE_VERSION,
        "spec_id": spec_id,
        "spec_version": spec_version,
        "round": {
            "number": round_number,
            "instrument_id": instrument_id,
            "instrument_version": instrument_version,
        },
        "attrition": attrition,
        "items": output_items,
        "interpretation_boundary": (
            "Показатели описывают ответы переданной панели при заданных правилах; "
            "они не доказывают истину, репрезентативность, причинность или рекомендацию."
        ),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON с элементами и фактическими ответами тура")
    parser.add_argument("--output", type=Path, help="Путь для JSON результата; иначе stdout")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise InputError("$: корень JSON должен быть объектом")
        result = analyze(data)
    except (OSError, json.JSONDecodeError, InputError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
