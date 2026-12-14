#!/usr/bin/env python3
"""Deterministic calculator for ATOM-061 investment models.

The script never chooses discount rates, ROI definitions, thresholds, or
probabilities. It executes an already human-approved calculation contract.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any


class ModelError(ValueError):
    pass


def require_dict(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ModelError(f"{path}: expected object")
    return value


def require_list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        raise ModelError(f"{path}: expected array")
    return value


def require_text(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ModelError(f"{path}: expected non-empty string")
    return value.strip()


def require_number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelError(f"{path}: expected number")
    result = float(value)
    if not math.isfinite(result):
        raise ModelError(f"{path}: expected finite number")
    return result


def canonical_hash(data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_rows(model: dict[str, Any]) -> list[dict[str, Any]]:
    rows = require_list(model.get("cash_flows"), "$.cash_flows")
    if not rows:
        raise ModelError("$.cash_flows: at least one row is required")
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(rows):
        path = f"$.cash_flows[{index}]"
        row = require_dict(raw, path)
        row_id = require_text(row.get("row_id"), f"{path}.row_id")
        if row_id in seen:
            raise ModelError(f"{path}.row_id: duplicate {row_id}")
        seen.add(row_id)
        period = require_number(row.get("period"), f"{path}.period")
        if period < 0:
            raise ModelError(f"{path}.period: must be >= 0")
        baseline = require_number(row.get("baseline"), f"{path}.baseline")
        solution = require_number(row.get("solution"), f"{path}.solution")
        category = require_text(row.get("category"), f"{path}.category")
        source_ref = require_text(row.get("source_ref"), f"{path}.source_ref")
        epistemic_status = require_text(row.get("epistemic_status"), f"{path}.epistemic_status")
        cash_or_accounting = row.get("cash_or_accounting", "cash")
        if cash_or_accounting not in {"cash", "accounting"}:
            raise ModelError(f"{path}.cash_or_accounting: expected cash or accounting")
        include = row.get("include_in_cash_model", cash_or_accounting == "cash")
        if not isinstance(include, bool):
            raise ModelError(f"{path}.include_in_cash_model: expected boolean")
        sunk_cost = row.get("sunk_cost", False)
        if not isinstance(sunk_cost, bool):
            raise ModelError(f"{path}.sunk_cost: expected boolean")
        if sunk_cost and include:
            raise ModelError(f"{path}: sunk cost cannot be included in the decision cash model")
        if cash_or_accounting == "accounting" and include:
            raise ModelError(f"{path}: accounting-only row cannot enter the cash model")
        parsed.append(
            {
                **row,
                "row_id": row_id,
                "period": period,
                "baseline": baseline,
                "solution": solution,
                "incremental": solution - baseline,
                "category": category,
                "source_ref": source_ref,
                "epistemic_status": epistemic_status,
                "cash_or_accounting": cash_or_accounting,
                "include_in_cash_model": include,
                "sunk_cost": sunk_cost,
            }
        )
    return parsed


def discount_factor(discounting: dict[str, Any], period: float) -> float:
    method = discounting.get("method")
    if method == "constant_rate":
        rate = require_number(discounting.get("rate"), "$.discounting.rate")
        if rate <= -1:
            raise ModelError("$.discounting.rate: must be greater than -1")
        return 1.0 / ((1.0 + rate) ** period)
    if method == "explicit_factors":
        factors = require_list(discounting.get("factors"), "$.discounting.factors")
        for index, raw in enumerate(factors):
            item = require_dict(raw, f"$.discounting.factors[{index}]")
            item_period = require_number(item.get("period"), f"$.discounting.factors[{index}].period")
            if math.isclose(item_period, period, rel_tol=0, abs_tol=1e-12):
                factor = require_number(item.get("factor"), f"$.discounting.factors[{index}].factor")
                if factor <= 0:
                    raise ModelError(f"$.discounting.factors[{index}].factor: must be > 0")
                return factor
        raise ModelError(f"$.discounting.factors: no factor for period {period}")
    raise ModelError("$.discounting.method: expected constant_rate or explicit_factors")


def aggregate_periods(
    rows: list[dict[str, Any]],
    discounting: dict[str, Any],
    driver_id: str | None = None,
    multiplier: float = 1.0,
) -> list[dict[str, float]]:
    totals: dict[float, float] = {}
    for row in rows:
        if not row["include_in_cash_model"]:
            continue
        incremental = float(row["incremental"])
        if driver_id is not None and row.get("driver_id") == driver_id:
            incremental *= multiplier
        totals[row["period"]] = totals.get(row["period"], 0.0) + incremental
    result: list[dict[str, float]] = []
    for period in sorted(totals):
        factor = discount_factor(discounting, period)
        result.append(
            {
                "period": period,
                "incremental_cash_flow": totals[period],
                "discount_factor": factor,
                "discounted_cash_flow": totals[period] * factor,
            }
        )
    return result


def payback(periods: list[dict[str, float]], key: str) -> dict[str, Any]:
    cumulative: list[float] = []
    total = 0.0
    for item in periods:
        total += item[key]
        cumulative.append(total)
    if not any(value < 0 for value in cumulative):
        return {"value": None, "reason": "no_negative_cumulative_investment", "repeated_crossings": 0}
    crossings = 0
    for index in range(1, len(cumulative)):
        if cumulative[index - 1] < 0 <= cumulative[index]:
            crossings += 1
    sustainable_index = None
    for index, value in enumerate(cumulative):
        if value >= 0 and any(prior < 0 for prior in cumulative[:index]) and all(later >= 0 for later in cumulative[index:]):
            sustainable_index = index
            break
    if sustainable_index is None:
        return {"value": None, "reason": "not_repaid_sustainably_within_horizon", "repeated_crossings": crossings}
    previous_index = sustainable_index - 1
    previous_total = cumulative[previous_index]
    current_total = cumulative[sustainable_index]
    previous_period = periods[previous_index]["period"]
    current_period = periods[sustainable_index]["period"]
    delta = current_total - previous_total
    fraction = 0.0 if math.isclose(delta, 0.0) else -previous_total / delta
    value = previous_period + fraction * (current_period - previous_period)
    return {"value": value, "reason": "first_sustainable_crossing", "repeated_crossings": max(0, crossings - 1)}


def irr_roots(periods: list[dict[str, float]]) -> tuple[list[float], str, list[str]]:
    warnings: list[str] = []
    integer_periods = all(float(item["period"]).is_integer() for item in periods)
    if integer_periods:
        max_period = int(max(item["period"] for item in periods))
        flows = [0.0] * (max_period + 1)
        for item in periods:
            flows[int(item["period"])] += item["incremental_cash_flow"]
        nonzero = [value for value in flows if not math.isclose(value, 0.0, abs_tol=1e-12)]
        sign_changes = sum(1 for a, b in zip(nonzero, nonzero[1:]) if a * b < 0)
        if sign_changes > 1:
            warnings.append(f"cash-flow sequence has {sign_changes} sign changes; multiple IRR roots are possible")
        try:
            import numpy as np

            roots = np.roots(list(reversed(flows)))
            rates: list[float] = []
            for root in roots:
                if abs(float(root.imag)) <= 1e-8 and float(root.real) > 0:
                    rate = 1.0 / float(root.real) - 1.0
                    if rate > -1.0 and math.isfinite(rate):
                        rates.append(rate)
            unique = sorted({round(value, 12) for value in rates})
            return unique, "polynomial_roots", warnings
        except ImportError:
            warnings.append("numpy unavailable; IRR roots found by bounded sign-scan and may miss tangent roots")

    def npv_at(rate: float) -> float:
        return sum(item["incremental_cash_flow"] / ((1.0 + rate) ** item["period"]) for item in periods)

    grid = [math.exp(-13.815510558 + i * (20.723265837 / 20000)) - 1.0 for i in range(20001)]
    roots: list[float] = []
    left = grid[0]
    left_value = npv_at(left)
    for right in grid[1:]:
        right_value = npv_at(right)
        if math.isclose(right_value, 0.0, abs_tol=1e-10):
            roots.append(right)
        elif left_value * right_value < 0:
            lo, hi = left, right
            flo = left_value
            for _ in range(100):
                mid = (lo + hi) / 2.0
                fmid = npv_at(mid)
                if abs(fmid) <= 1e-12:
                    lo = hi = mid
                    break
                if flo * fmid <= 0:
                    hi = mid
                else:
                    lo, flo = mid, fmid
            roots.append((lo + hi) / 2.0)
        left, left_value = right, right_value
    unique = sorted({round(value, 10) for value in roots if value > -1.0})
    return unique, "bounded_sign_scan", warnings


def core_metrics(periods: list[dict[str, float]], model: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    metrics: dict[str, Any] = {
        "npv": sum(item["discounted_cash_flow"] for item in periods),
        "payback": payback(periods, "incremental_cash_flow"),
        "discounted_payback": payback(periods, "discounted_cash_flow"),
    }
    roi_policy = model.get("roi_policy")
    if roi_policy is not None:
        roi = require_dict(roi_policy, "$.roi_policy")
        if roi.get("approved") is not True:
            raise ModelError("$.roi_policy.approved: ROI definition must be human-approved")
        numerator = require_number(roi.get("numerator"), "$.roi_policy.numerator")
        denominator = require_number(roi.get("denominator"), "$.roi_policy.denominator")
        if math.isclose(denominator, 0.0):
            raise ModelError("$.roi_policy.denominator: must be non-zero")
        metrics["roi"] = {
            "value": numerator / denominator,
            "numerator": numerator,
            "denominator": denominator,
            "definition": require_text(roi.get("definition"), "$.roi_policy.definition"),
            "horizon": require_text(roi.get("horizon"), "$.roi_policy.horizon"),
            "source_ref": require_text(roi.get("source_ref"), "$.roi_policy.source_ref"),
        }
    else:
        metrics["roi"] = None
        warnings.append("ROI not calculated: no human-approved roi_policy")
    if model.get("calculate_irr", False):
        roots, method, irr_warnings = irr_roots(periods)
        metrics["irr"] = {"roots": roots, "root_count": len(roots), "method": method}
        warnings.extend(irr_warnings)
    else:
        metrics["irr"] = None
    return metrics, warnings


def sensitivity_results(rows: list[dict[str, Any]], discounting: dict[str, Any], model: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, raw in enumerate(require_list(model.get("sensitivity", []), "$.sensitivity")):
        item = require_dict(raw, f"$.sensitivity[{index}]")
        driver_id = require_text(item.get("driver_id"), f"$.sensitivity[{index}].driver_id")
        if not any(row.get("driver_id") == driver_id for row in rows):
            raise ModelError(f"$.sensitivity[{index}].driver_id: no matching rows")
        multipliers = require_list(item.get("multipliers"), f"$.sensitivity[{index}].multipliers")
        for multiplier_raw in multipliers:
            multiplier = require_number(multiplier_raw, f"$.sensitivity[{index}].multipliers")
            periods = aggregate_periods(rows, discounting, driver_id, multiplier)
            result.append({"driver_id": driver_id, "multiplier": multiplier, "npv": sum(p["discounted_cash_flow"] for p in periods)})
    return result


def break_even_results(rows: list[dict[str, Any]], discounting: dict[str, Any], model: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, raw in enumerate(require_list(model.get("break_even", []), "$.break_even")):
        item = require_dict(raw, f"$.break_even[{index}]")
        driver_id = require_text(item.get("driver_id"), f"$.break_even[{index}].driver_id")
        if not any(row.get("driver_id") == driver_id for row in rows):
            raise ModelError(f"$.break_even[{index}].driver_id: no matching rows")
        lo = require_number(item.get("min_multiplier"), f"$.break_even[{index}].min_multiplier")
        hi = require_number(item.get("max_multiplier"), f"$.break_even[{index}].max_multiplier")
        target = require_number(item.get("target_npv", 0), f"$.break_even[{index}].target_npv")
        if lo >= hi:
            raise ModelError(f"$.break_even[{index}]: min_multiplier must be less than max_multiplier")

        def objective(multiplier: float) -> float:
            periods = aggregate_periods(rows, discounting, driver_id, multiplier)
            return sum(p["discounted_cash_flow"] for p in periods) - target

        flo, fhi = objective(lo), objective(hi)
        if math.isclose(flo, 0.0, abs_tol=1e-10):
            root = lo
        elif math.isclose(fhi, 0.0, abs_tol=1e-10):
            root = hi
        elif flo * fhi > 0:
            result.append({"driver_id": driver_id, "target_npv": target, "multiplier": None, "status": "not_bracketed"})
            continue
        else:
            for _ in range(100):
                mid = (lo + hi) / 2.0
                fmid = objective(mid)
                if abs(fmid) <= 1e-10:
                    lo = hi = mid
                    break
                if flo * fmid <= 0:
                    hi = mid
                else:
                    lo, flo = mid, fmid
            root = (lo + hi) / 2.0
        result.append({"driver_id": driver_id, "target_npv": target, "multiplier": root, "status": "solved"})
    return result


def scenario_results(rows: list[dict[str, Any]], discounting: dict[str, Any], model: dict[str, Any]) -> list[dict[str, Any]]:
    by_id = {row["row_id"]: row for row in rows}
    result: list[dict[str, Any]] = []
    for index, raw in enumerate(require_list(model.get("scenarios", []), "$.scenarios")):
        scenario = require_dict(raw, f"$.scenarios[{index}]")
        if any(key in scenario for key in ("probability", "likelihood", "distribution")):
            raise ModelError(f"$.scenarios[{index}]: probabilities belong to ATOM-062")
        scenario_id = require_text(scenario.get("scenario_id"), f"$.scenarios[{index}].scenario_id")
        overrides = require_dict(scenario.get("overrides", {}), f"$.scenarios[{index}].overrides")
        scenario_rows = [dict(row) for row in rows]
        scenario_map = {row["row_id"]: row for row in scenario_rows}
        for row_id, raw_override in overrides.items():
            if row_id not in by_id:
                raise ModelError(f"$.scenarios[{index}].overrides.{row_id}: unknown row")
            override = require_dict(raw_override, f"$.scenarios[{index}].overrides.{row_id}")
            target = scenario_map[row_id]
            for field in ("baseline", "solution"):
                if field in override:
                    target[field] = require_number(override[field], f"$.scenarios[{index}].overrides.{row_id}.{field}")
            target["incremental"] = target["solution"] - target["baseline"]
        periods = aggregate_periods(scenario_rows, discounting)
        result.append(
            {
                "scenario_id": scenario_id,
                "npv": sum(p["discounted_cash_flow"] for p in periods),
                "payback": payback(periods, "incremental_cash_flow"),
                "discounted_payback": payback(periods, "discounted_cash_flow"),
            }
        )
    return result


def calculate(model: dict[str, Any]) -> dict[str, Any]:
    require_text(model.get("model_id"), "$.model_id")
    require_text(model.get("currency"), "$.currency")
    require_text(model.get("period_unit"), "$.period_unit")
    if model.get("contract_approved") is not True:
        raise ModelError("$.contract_approved: calculation requires an approved ART-189 contract")
    if model.get("data_confirmed") is not True:
        raise ModelError("$.data_confirmed: calculation requires human-confirmed critical inputs")
    discounting = require_dict(model.get("discounting"), "$.discounting")
    if discounting.get("approved") is not True:
        raise ModelError("$.discounting.approved: discounting policy must be human-approved")
    require_text(discounting.get("source_ref"), "$.discounting.source_ref")
    rows = parse_rows(model)
    periods = aggregate_periods(rows, discounting)
    if not periods:
        raise ModelError("$.cash_flows: no included cash rows")
    metrics, warnings = core_metrics(periods, model)
    return {
        "model_id": model["model_id"],
        "model_sha256": canonical_hash(model),
        "currency": model["currency"],
        "period_unit": model["period_unit"],
        "period_cash_flows": periods,
        "metrics": metrics,
        "sensitivity": sensitivity_results(rows, discounting, model),
        "break_even": break_even_results(rows, discounting, model),
        "scenarios": scenario_results(rows, discounting, model),
        "warnings": warnings,
        "interpretation_guard": "Calculated values are conditional on the approved contract and inputs; they are not an automatic investment decision.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Calculate deterministic ATOM-061 investment metrics")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        model = require_dict(json.loads(args.input.read_text(encoding="utf-8")), "$")
        result = calculate(model)
    except (OSError, json.JSONDecodeError, ModelError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
