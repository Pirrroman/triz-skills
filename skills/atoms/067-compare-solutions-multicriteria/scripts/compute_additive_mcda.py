#!/usr/bin/env python3
"""Выполнить базовый аддитивный расчёт и локальную чувствительность АТОМ-067.

Поддерживаются точечные численные значения, линейные функции ценности,
жёсткие численные ворота и однофакторное варьирование весов. Скрипт не
подтверждает глобальную устойчивость и не принимает человеческое решение.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from pathlib import Path
from typing import Any


EPS = 1e-12


class ComputationError(ValueError):
    pass


def finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def gate_passes(value: float, operator: str, threshold: Any) -> bool:
    if not finite_number(threshold):
        raise ComputationError(f"порог жёсткого условия должен быть числом, получено {threshold!r}")
    target = float(threshold)
    if operator == ">=":
        return value >= target
    if operator == ">":
        return value > target
    if operator == "<=":
        return value <= target
    if operator == "<":
        return value < target
    if operator == "==":
        return math.isclose(value, target, rel_tol=1e-12, abs_tol=1e-12)
    raise ComputationError(f"неподдерживаемый оператор жёсткого условия {operator!r}")


def linear_value(raw: float, direction: str, function: dict[str, Any]) -> float:
    lower = function.get("lower")
    upper = function.get("upper")
    if not finite_number(lower) or not finite_number(upper):
        raise ComputationError("линейная функция требует численные lower и upper")
    lower_f = float(lower)
    upper_f = float(upper)
    if math.isclose(lower_f, upper_f, abs_tol=EPS):
        raise ComputationError("опорные уровни linear не могут совпадать")
    if direction == "benefit":
        result = (raw - lower_f) / (upper_f - lower_f)
    elif direction == "cost":
        result = (upper_f - raw) / (upper_f - lower_f)
    else:
        raise ComputationError(f"базовый скрипт не поддерживает direction={direction!r}; нужна отдельная функция ценности")
    if function.get("clamp") is True:
        result = min(1.0, max(0.0, result))
    return result


def pareto_status(
    alternatives: list[str],
    criteria: dict[str, dict[str, Any]],
    values: dict[tuple[str, str], float],
) -> list[dict[str, Any]]:
    usable_criteria = [
        criterion_id
        for criterion_id, criterion in criteria.items()
        if criterion.get("compensatory") is True and criterion.get("direction") in {"benefit", "cost"}
    ]
    dominated_by: dict[str, list[str]] = {alt_id: [] for alt_id in alternatives}
    for candidate in alternatives:
        for challenger in alternatives:
            if candidate == challenger:
                continue
            no_worse = True
            strictly_better = False
            for criterion_id in usable_criteria:
                direction = criteria[criterion_id]["direction"]
                candidate_value = values[(candidate, criterion_id)]
                challenger_value = values[(challenger, criterion_id)]
                if direction == "benefit":
                    if challenger_value < candidate_value - EPS:
                        no_worse = False
                        break
                    if challenger_value > candidate_value + EPS:
                        strictly_better = True
                else:
                    if challenger_value > candidate_value + EPS:
                        no_worse = False
                        break
                    if challenger_value < candidate_value - EPS:
                        strictly_better = True
            if no_worse and strictly_better:
                dominated_by[candidate].append(challenger)
    return [
        {
            "alternative_id": alt_id,
            "status": "dominated" if dominated_by[alt_id] else "non_dominated",
            "dominated_by": sorted(dominated_by[alt_id]),
        }
        for alt_id in alternatives
    ]


def calculate_scores(
    alternatives: list[str],
    criteria: dict[str, dict[str, Any]],
    preferences: dict[str, dict[str, Any]],
    raw_values: dict[tuple[str, str], float],
    weights: dict[str, float],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, float]]]:
    contributions: dict[str, dict[str, float]] = {}
    scores: list[dict[str, Any]] = []
    for alt_id in alternatives:
        alt_contrib: dict[str, float] = {}
        total = 0.0
        for criterion_id, weight in weights.items():
            criterion = criteria[criterion_id]
            pref = preferences[criterion_id]
            function = pref.get("value_function", {})
            if function.get("type") != "linear":
                raise ComputationError(
                    f"критерий {criterion_id}: базовый скрипт поддерживает только value_function.type='linear'"
                )
            value = linear_value(raw_values[(alt_id, criterion_id)], str(criterion["direction"]), function)
            contribution = weight * value
            alt_contrib[criterion_id] = contribution
            total += contribution
        contributions[alt_id] = alt_contrib
        scores.append({"alternative_id": alt_id, "score": total})
    scores.sort(key=lambda item: (-float(item["score"]), str(item["alternative_id"])))
    for rank, item in enumerate(scores, 1):
        item["rank"] = rank
    return scores, contributions


def varied_weights(base: dict[str, float], selected: str, new_weight: float) -> dict[str, float]:
    if len(base) == 1:
        if not math.isclose(new_weight, 1.0, abs_tol=1e-9):
            raise ComputationError("для единственного критерия вес должен оставаться 1")
        return {selected: 1.0}
    current = base[selected]
    rest_sum = 1.0 - current
    if rest_sum <= EPS:
        raise ComputationError(
            f"невозможно перенормировать остальные веса при базовом весе {selected}=1; нужен человечески утверждённый сценарий"
        )
    scale = (1.0 - new_weight) / rest_sum
    result = {criterion_id: (new_weight if criterion_id == selected else weight * scale) for criterion_id, weight in base.items()}
    return result


def compute(package: dict[str, Any], steps: int) -> dict[str, Any]:
    if package.get("atom_id") != "067":
        raise ComputationError("atom_id должен быть '067'")
    art_215 = package.get("art_215")
    art_216 = package.get("art_216")
    art_217 = package.get("art_217")
    if not all(isinstance(x, dict) for x in [art_215, art_216, art_217]):
        raise ComputationError("нужны объекты art_215, art_216 и art_217")
    if art_215.get("method") != "weighted_additive_value":
        raise ComputationError("скрипт поддерживает только method='weighted_additive_value'")
    if not art_217.get("approved_by") or not art_217.get("approved_at"):
        raise ComputationError("АРТ-217 должен быть фактически утверждён человеком до расчёта")

    alternative_defs = art_215.get("alternatives")
    criterion_defs = art_215.get("criteria")
    if not isinstance(alternative_defs, list) or len(alternative_defs) < 2:
        raise ComputationError("нужны как минимум две альтернативы")
    if not isinstance(criterion_defs, list) or not criterion_defs:
        raise ComputationError("нужен хотя бы один критерий")
    alternatives = {str(item["id"]): item for item in alternative_defs}
    criteria = {str(item["id"]): item for item in criterion_defs}

    rows = art_216.get("rows")
    if not isinstance(rows, list):
        raise ComputationError("art_216.rows должен быть списком")
    row_by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ComputationError("каждая строка art_216.rows должна быть объектом")
        pair = (str(row.get("alternative_id", "")), str(row.get("criterion_id", "")))
        if pair in row_by_pair:
            raise ComputationError(f"дублирующая пара {pair}")
        row_by_pair[pair] = row

    failed: dict[str, list[str]] = {alt_id: [] for alt_id in alternatives}
    blocked: dict[str, list[str]] = {alt_id: [] for alt_id in alternatives}
    for gate in art_215.get("hard_gates", []):
        if not isinstance(gate, dict):
            raise ComputationError("каждое жёсткое условие должно быть объектом")
        criterion_id = str(gate.get("criterion_id", ""))
        for alt_id in alternatives:
            row = row_by_pair.get((alt_id, criterion_id))
            if not row or row.get("status") != "known" or not finite_number(row.get("raw_value")):
                blocked[alt_id].append(str(gate.get("id", criterion_id)))
                continue
            if not gate_passes(float(row["raw_value"]), str(gate.get("operator")), gate.get("threshold")):
                failed[alt_id].append(str(gate.get("id", criterion_id)))

    admissible = [alt_id for alt_id in alternatives if not failed[alt_id] and not blocked[alt_id]]
    if not admissible:
        raise ComputationError("нет альтернатив, прошедших и оценённых по всем жёстким воротам")

    preferences_list = art_217.get("criteria_preferences")
    if not isinstance(preferences_list, list):
        raise ComputationError("art_217.criteria_preferences должен быть списком")
    preferences = {str(item["criterion_id"]): item for item in preferences_list if isinstance(item, dict)}
    weighted_criteria = [
        criterion_id
        for criterion_id, criterion in criteria.items()
        if criterion.get("compensatory") is True
    ]
    if not weighted_criteria:
        raise ComputationError("для аддитивной модели нужен хотя бы один компенсируемый критерий")

    weights: dict[str, float] = {}
    raw_values: dict[tuple[str, str], float] = {}
    for criterion_id in weighted_criteria:
        pref = preferences.get(criterion_id)
        if not pref or not finite_number(pref.get("weight")):
            raise ComputationError(f"нет численного веса для критерия {criterion_id}")
        weights[criterion_id] = float(pref["weight"])
        for alt_id in admissible:
            row = row_by_pair.get((alt_id, criterion_id))
            if not row or row.get("status") != "known" or not finite_number(row.get("raw_value")):
                raise ComputationError(
                    f"базовый точечный расчёт невозможен: {alt_id} × {criterion_id} не имеет известного численного значения"
                )
            if row.get("comparable") is not True:
                raise ComputationError(f"значение {alt_id} × {criterion_id} не подтверждено как сопоставимое")
            raw_values[(alt_id, criterion_id)] = float(row["raw_value"])
    if any(weight < 0 for weight in weights.values()) or not math.isclose(sum(weights.values()), 1.0, rel_tol=1e-7, abs_tol=1e-7):
        raise ComputationError(f"неотрицательные веса должны суммироваться в 1, получено {sum(weights.values()):.12g}")

    scores, contributions = calculate_scores(admissible, criteria, preferences, raw_values, weights)
    pareto = pareto_status(admissible, criteria, raw_values)
    baseline_leader = str(scores[0]["alternative_id"])

    sensitivity_scenarios: list[dict[str, Any]] = []
    any_switch = False
    for criterion_id in weighted_criteria:
        weight_range = preferences[criterion_id].get("weight_range")
        if not isinstance(weight_range, list) or len(weight_range) != 2 or not all(finite_number(x) for x in weight_range):
            raise ComputationError(f"критерий {criterion_id}: нужен численный weight_range [lower, upper]")
        lower = float(weight_range[0])
        upper = float(weight_range[1])
        if lower < -EPS or upper > 1 + EPS or lower > upper:
            raise ComputationError(f"критерий {criterion_id}: некорректный weight_range")
        tested: list[dict[str, Any]] = []
        leaders: list[str] = []
        if steps < 2:
            sample_weights = [lower, upper]
        else:
            sample_weights = [lower + (upper - lower) * index / (steps - 1) for index in range(steps)]
        for candidate_weight in sample_weights:
            scenario_weights = varied_weights(weights, criterion_id, candidate_weight)
            scenario_scores, _ = calculate_scores(admissible, criteria, preferences, raw_values, scenario_weights)
            leader = str(scenario_scores[0]["alternative_id"])
            leaders.append(leader)
            tested.append(
                {
                    "selected_weight": candidate_weight,
                    "leader": leader,
                    "scores": scenario_scores,
                    "weights": scenario_weights,
                }
            )
        switch_detected = any(leader != baseline_leader for leader in leaders)
        any_switch = any_switch or switch_detected
        sensitivity_scenarios.append(
            {
                "id": f"WEIGHT-{criterion_id}",
                "type": "one_way_weight",
                "criterion_id": criterion_id,
                "range": [lower, upper],
                "renormalization": "proportional_other_weights",
                "baseline_leader": baseline_leader,
                "leaders_observed": sorted(set(leaders)),
                "switch_detected": switch_detected,
                "tested_points": tested,
            }
        )

    result = copy.deepcopy(package)
    art_218 = result.setdefault("art_218", {})
    art_218.setdefault("id", f"ART-218-{package.get('decision_id', 'UNKNOWN')}")
    art_218["baseline"] = {
        "method": "weighted_additive_value",
        "model_version": package.get("model_version"),
        "scores": scores,
        "ranking": [{"alternative_id": item["alternative_id"], "rank": item["rank"]} for item in scores],
        "contributions": contributions,
        "excluded_by_hard_gates": [
            {"alternative_id": alt_id, "failed_gates": reasons} for alt_id, reasons in failed.items() if reasons
        ],
        "blocked_by_unknown_gates": [
            {"alternative_id": alt_id, "unevaluated_gates": reasons} for alt_id, reasons in blocked.items() if reasons
        ],
    }
    art_218["pareto_status"] = pareto
    art_218["sensitivity_scenarios"] = sensitivity_scenarios
    art_218["switch_conditions"] = [
        {"scenario_id": item["id"], "leaders_observed": item["leaders_observed"]}
        for item in sensitivity_scenarios
        if item["switch_detected"]
    ]
    art_218["robustness_scope"] = {
        "status": "local_diagnostic_only",
        "covered": "однофакторное варьирование утверждённых диапазонов весов с пропорциональной перенормировкой",
        "not_covered": [
            "совместное варьирование весов",
            "альтернативные функции ценности",
            "доказательная неопределённость",
            "альтернативная нормализация",
            "изменение состава альтернатив",
            "сравнение методических режимов",
        ],
    }
    art_218["classification"] = "fragile" if any_switch else "unclassified"
    art_218.setdefault("evidence_gaps", [])
    art_218.setdefault("routes", [])
    result["state"] = "draft_pending_human_decision"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Базовый аддитивный расчёт АТОМ-067")
    parser.add_argument("input", type=Path, help="JSON-пакет АТОМ-067")
    parser.add_argument("--out", type=Path, required=True, help="выходной JSON")
    parser.add_argument("--steps", type=int, default=21, help="число точек на диапазон веса, минимум 2")
    args = parser.parse_args()
    if args.steps < 2:
        parser.error("--steps должно быть не меньше 2")
    try:
        package = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(package, dict):
            raise ComputationError("корень JSON должен быть объектом")
        result = compute(package, args.steps)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, KeyError, ComputationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Сохранён расчёт: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
