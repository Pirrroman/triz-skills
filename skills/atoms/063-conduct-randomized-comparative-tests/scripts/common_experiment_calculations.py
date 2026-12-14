#!/usr/bin/env python3
"""Transparent planning helpers for simple ATOM-063 designs.

These helpers intentionally cover only independent, equal-allocation,
two-arm normal approximations and a Pearson allocation check. They are not a
replacement for a design-specific statistical package.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from statistics import NormalDist


def probability(value: float, name: str, *, open_interval: bool = True) -> float:
    ok = 0 < value < 1 if open_interval else 0 <= value <= 1
    if not ok:
        interval = "(0, 1)" if open_interval else "[0, 1]"
        raise ValueError(f"{name} must be in {interval}")
    return value


def critical_values(alpha: float, power: float, sided: str) -> tuple[float, float]:
    probability(alpha, "alpha")
    probability(power, "power")
    tail_alpha = alpha / 2 if sided == "two" else alpha
    normal = NormalDist()
    return normal.inv_cdf(1 - tail_alpha), normal.inv_cdf(power)


def binary_two_arm(args: argparse.Namespace) -> dict:
    p_control = probability(args.baseline, "baseline", open_interval=False)
    p_treatment = p_control + args.absolute_effect
    probability(p_treatment, "baseline + absolute_effect", open_interval=False)
    delta = abs(args.absolute_effect)
    if delta == 0:
        raise ValueError("absolute_effect must be non-zero")

    z_alpha, z_power = critical_values(args.alpha, args.power, args.sided)
    pooled = (p_control + p_treatment) / 2
    numerator = (
        z_alpha * math.sqrt(2 * pooled * (1 - pooled))
        + z_power
        * math.sqrt(
            p_control * (1 - p_control)
            + p_treatment * (1 - p_treatment)
        )
    ) ** 2
    n_per_arm = math.ceil(numerator / (delta**2))
    return {
        "calculation": "binary-two-arm",
        "method": "normal approximation for two independent proportions, equal allocation",
        "inputs": {
            "control_rate": p_control,
            "treatment_rate_under_mde": p_treatment,
            "absolute_effect": args.absolute_effect,
            "alpha": args.alpha,
            "power": args.power,
            "sided": args.sided,
        },
        "result": {"n_per_arm": n_per_arm, "total_n": 2 * n_per_arm},
        "limitations": [
            "Planning approximation only; verify with a design-specific package.",
            "Does not include attrition, clustering, repeated observations, multiplicity, or sequential monitoring.",
        ],
    }


def continuous_two_arm(args: argparse.Namespace) -> dict:
    if args.sd <= 0:
        raise ValueError("sd must be positive")
    delta = abs(args.absolute_effect)
    if delta == 0:
        raise ValueError("absolute_effect must be non-zero")
    z_alpha, z_power = critical_values(args.alpha, args.power, args.sided)
    n_per_arm = math.ceil(2 * ((z_alpha + z_power) * args.sd / delta) ** 2)
    return {
        "calculation": "continuous-two-arm",
        "method": "normal approximation for two independent means, equal allocation and common SD",
        "inputs": {
            "sd": args.sd,
            "absolute_effect": args.absolute_effect,
            "alpha": args.alpha,
            "power": args.power,
            "sided": args.sided,
        },
        "result": {"n_per_arm": n_per_arm, "total_n": 2 * n_per_arm},
        "limitations": [
            "Planning approximation only; verify with a design-specific package.",
            "Does not include attrition, clustering, repeated observations, multiplicity, or sequential monitoring.",
        ],
    }


def gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x), Numerical Recipes form."""
    if a <= 0 or x < 0:
        raise ValueError("invalid incomplete-gamma arguments")
    if x == 0:
        return 1.0
    eps = 3e-14
    fpmin = 1e-300
    max_iter = 10000
    gln = math.lgamma(a)

    if x < a + 1:
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(max_iter):
            ap += 1
            term *= x / ap
            total += term
            if abs(term) < abs(total) * eps:
                lower = total * math.exp(-x + a * math.log(x) - gln)
                return max(0.0, min(1.0, 1.0 - lower))
        raise RuntimeError("incomplete-gamma series did not converge")

    b = x + 1 - a
    c = 1 / fpmin
    d = 1 / b
    h = d
    for i in range(1, max_iter + 1):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < eps:
            upper = math.exp(-x + a * math.log(x) - gln) * h
            return max(0.0, min(1.0, upper))
    raise RuntimeError("incomplete-gamma continued fraction did not converge")


def parse_csv_numbers(raw: str, cast, name: str) -> list:
    try:
        values = [cast(part.strip()) for part in raw.split(",") if part.strip()]
    except ValueError as exc:
        raise ValueError(f"{name} must be a comma-separated numeric list") from exc
    if len(values) < 2:
        raise ValueError(f"{name} must contain at least two values")
    return values


def allocation_check(args: argparse.Namespace) -> dict:
    counts = parse_csv_numbers(args.counts, int, "counts")
    proportions = parse_csv_numbers(args.proportions, float, "proportions")
    if len(counts) != len(proportions):
        raise ValueError("counts and proportions must have the same length")
    if any(value < 0 for value in counts):
        raise ValueError("counts cannot be negative")
    if any(value <= 0 for value in proportions):
        raise ValueError("proportions must be positive")
    total_prop = sum(proportions)
    if not math.isclose(total_prop, 1.0, rel_tol=0, abs_tol=1e-9):
        raise ValueError("proportions must sum to 1")
    total = sum(counts)
    if total == 0:
        raise ValueError("total count must be positive")

    expected = [total * p for p in proportions]
    chi_square = sum((observed - exp) ** 2 / exp for observed, exp in zip(counts, expected))
    df = len(counts) - 1
    p_value = gammaincc(df / 2, chi_square / 2)
    warnings = []
    if any(exp < 5 for exp in expected):
        warnings.append("At least one expected count is below 5; use an exact or design-appropriate method.")
    return {
        "calculation": "allocation-check",
        "method": "Pearson chi-square goodness-of-fit check",
        "inputs": {"counts": counts, "planned_proportions": proportions},
        "result": {
            "expected_counts": expected,
            "chi_square": chi_square,
            "degrees_of_freedom": df,
            "p_value": p_value,
            "diagnostic_flag_at_requested_alpha": p_value < args.alpha,
        },
        "warnings": warnings,
        "interpretation_guardrail": "A flag requires investigation; it is not by itself proof of a broken experiment.",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    binary = sub.add_parser("binary-two-arm")
    binary.add_argument("--baseline", type=float, required=True)
    binary.add_argument("--absolute-effect", type=float, required=True)
    binary.add_argument("--alpha", type=float, required=True)
    binary.add_argument("--power", type=float, required=True)
    binary.add_argument("--sided", choices=("one", "two"), required=True)
    binary.set_defaults(handler=binary_two_arm)

    continuous = sub.add_parser("continuous-two-arm")
    continuous.add_argument("--sd", type=float, required=True)
    continuous.add_argument("--absolute-effect", type=float, required=True)
    continuous.add_argument("--alpha", type=float, required=True)
    continuous.add_argument("--power", type=float, required=True)
    continuous.add_argument("--sided", choices=("one", "two"), required=True)
    continuous.set_defaults(handler=continuous_two_arm)

    allocation = sub.add_parser("allocation-check")
    allocation.add_argument("--counts", required=True)
    allocation.add_argument("--proportions", required=True)
    allocation.add_argument("--alpha", type=float, default=0.001)
    allocation.set_defaults(handler=allocation_check)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        result = args.handler(args)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
