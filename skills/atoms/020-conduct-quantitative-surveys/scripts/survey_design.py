#!/usr/bin/env python3
"""Детерминированные базовые расчёты и отбор для АТОМА-020."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist
from typing import Any


META_COLUMNS = [
    "__survey_stratum",
    "__survey_selection_probability",
    "__survey_seed",
    "__survey_selection_order",
]


def positive(value: float, name: str) -> float:
    if value <= 0:
        raise ValueError(f"{name} должно быть > 0")
    return value


def unit_interval(value: float, name: str, *, open_interval: bool = True) -> float:
    if open_interval and not 0 < value < 1:
        raise ValueError(f"{name} должно быть между 0 и 1")
    if not open_interval and not 0 <= value <= 1:
        raise ValueError(f"{name} должно быть от 0 до 1")
    return value


def z_value(confidence: float) -> float:
    unit_interval(confidence, "confidence")
    return NormalDist().inv_cdf((1 + confidence) / 2)


def finite_population_adjustment(n0: float, population: int | None) -> float:
    if population is None:
        return n0
    if population <= 0:
        raise ValueError("population должно быть > 0")
    return n0 / (1 + (n0 - 1) / population)


def complete_and_invited(
    n0: float,
    population: int | None,
    design_effect: float,
    response_rate: float,
) -> tuple[int, int, list[str]]:
    positive(design_effect, "design-effect")
    unit_interval(response_rate, "response-rate", open_interval=False)
    if response_rate == 0:
        raise ValueError("response-rate не может быть 0")
    adjusted = finite_population_adjustment(n0, population) * design_effect
    complete = math.ceil(adjusted)
    if population is not None:
        complete = min(complete, population)
    invited = math.ceil(complete / response_rate)
    if population is not None:
        uncapped_invited = invited
        invited = min(invited, population)
    warnings: list[str] = []
    if design_effect < 1:
        warnings.append("design-effect < 1 требует отдельного обоснования")
    if response_rate < 0.2:
        warnings.append("низкий ожидаемый отклик повышает риск неответа; объём не устраняет смещение")
    if population is not None and complete == population:
        warnings.append("расчёт требует полного охвата рамки; отдельно учитывать недопокрытие и неответ")
    elif population is not None and uncapped_invited > population:
        warnings.append("при заданном отклике всей рамки может не хватить для целевого числа завершений")
    return complete, invited, warnings


def sample_size_proportion(args: argparse.Namespace) -> dict[str, Any]:
    margin = unit_interval(args.margin, "margin")
    proportion = unit_interval(args.proportion, "proportion")
    z = z_value(args.confidence)
    n0 = z * z * proportion * (1 - proportion) / (margin * margin)
    complete, invited, warnings = complete_and_invited(
        n0, args.population, args.design_effect, args.response_rate
    )
    return {
        "method": "single_proportion_precision",
        "parameters": {
            "confidence": args.confidence,
            "margin": margin,
            "proportion": proportion,
            "population": args.population,
            "design_effect": args.design_effect,
            "response_rate": args.response_rate,
        },
        "z_value": z,
        "srs_infinite_population_n": n0,
        "completed_responses_required": complete,
        "invitations_required": invited,
        "warnings": warnings + [
            "расчёт описывает точность одной доли при заданных предпосылках",
            "для невероятностной выборки размер не доказывает репрезентативность",
        ],
    }


def sample_size_mean(args: argparse.Namespace) -> dict[str, Any]:
    margin = positive(args.margin, "margin")
    standard_deviation = positive(args.standard_deviation, "standard-deviation")
    z = z_value(args.confidence)
    n0 = (z * standard_deviation / margin) ** 2
    complete, invited, warnings = complete_and_invited(
        n0, args.population, args.design_effect, args.response_rate
    )
    return {
        "method": "single_mean_precision",
        "parameters": {
            "confidence": args.confidence,
            "margin": margin,
            "standard_deviation": standard_deviation,
            "population": args.population,
            "design_effect": args.design_effect,
            "response_rate": args.response_rate,
        },
        "z_value": z,
        "srs_infinite_population_n": n0,
        "completed_responses_required": complete,
        "invitations_required": invited,
        "warnings": warnings + [
            "обосновать standard-deviation пилотом, предыдущей волной или сценариями",
            "для сравнений/мощности и сложного дизайна нужен отдельный расчёт",
        ],
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_frame(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV не содержит заголовок")
        rows = [dict(row) for row in reader]
        return list(reader.fieldnames), rows


def stratum_key(row: dict[str, str], columns: list[str]) -> tuple[str, ...]:
    return tuple(row[column] for column in columns)


def allocate_proportional(
    groups: dict[tuple[str, ...], list[dict[str, str]]], size: int
) -> dict[tuple[str, ...], int]:
    total = sum(len(rows) for rows in groups.values())
    raw = {key: size * len(rows) / total for key, rows in groups.items()}
    allocation = {key: math.floor(value) for key, value in raw.items()}
    remaining = size - sum(allocation.values())
    ranked = sorted(groups, key=lambda key: (-(raw[key] - allocation[key]), key))
    for key in ranked[:remaining]:
        allocation[key] += 1
    return allocation


def allocate_equal(
    groups: dict[tuple[str, ...], list[dict[str, str]]], size: int
) -> dict[tuple[str, ...], int]:
    allocation = {key: 0 for key in groups}
    keys = sorted(groups)
    for _ in range(size):
        candidates = [key for key in keys if allocation[key] < len(groups[key])]
        if not candidates:
            raise ValueError("невозможно распределить заданный объём по стратам")
        chosen = min(candidates, key=lambda key: (allocation[key], key))
        allocation[chosen] += 1
    return allocation


def validate_frame(
    fieldnames: list[str], rows: list[dict[str, str]], id_column: str, strata: list[str]
) -> None:
    if id_column not in fieldnames:
        raise ValueError(f"нет столбца ИД: {id_column}")
    missing_strata = [column for column in strata if column not in fieldnames]
    if missing_strata:
        raise ValueError(f"нет столбцов страт: {', '.join(missing_strata)}")
    collisions = [column for column in META_COLUMNS if column in fieldnames]
    if collisions:
        raise ValueError(f"служебные столбцы уже существуют: {', '.join(collisions)}")
    seen: set[str] = set()
    for index, row in enumerate(rows, 2):
        value = (row.get(id_column) or "").strip()
        if not value:
            raise ValueError(f"пустой ИД в строке {index}")
        if value in seen:
            raise ValueError(f"дублирующийся ИД: {value}")
        seen.add(value)


def draw_sample(args: argparse.Namespace) -> dict[str, Any]:
    input_path = Path(args.input)
    output_path = Path(args.output)
    manifest_path = Path(args.manifest)
    if input_path.resolve() in {output_path.resolve(), manifest_path.resolve()}:
        raise ValueError("нельзя перезаписывать исходную рамку")
    fieldnames, rows = read_frame(input_path)
    strata = [part.strip() for part in (args.strata or "").split(",") if part.strip()]
    validate_frame(fieldnames, rows, args.id_column, strata)
    if not rows:
        raise ValueError("рамка пуста")
    if not 1 <= args.size <= len(rows):
        raise ValueError(f"size должно быть от 1 до {len(rows)}")

    ordered = sorted(rows, key=lambda row: row[args.id_column])
    group_columns = strata
    groups: dict[tuple[str, ...], list[dict[str, str]]] = {}
    for row in ordered:
        key = stratum_key(row, group_columns) if group_columns else ("__all__",)
        groups.setdefault(key, []).append(row)

    if not group_columns:
        allocation = {("__all__",): args.size}
    elif args.allocation == "proportional":
        allocation = allocate_proportional(groups, args.size)
    else:
        allocation = allocate_equal(groups, args.size)

    selected: list[dict[str, str]] = []
    manifest_strata: list[dict[str, Any]] = []
    for key in sorted(groups):
        group_rows = groups[key]
        take = allocation[key]
        rng = random.Random(f"{args.seed}|{json.dumps(key, ensure_ascii=False)}")
        chosen = rng.sample(group_rows, take)
        chosen.sort(key=lambda row: row[args.id_column])
        probability = take / len(group_rows)
        label = " | ".join(key)
        manifest_strata.append(
            {
                "stratum": dict(zip(group_columns, key)) if group_columns else {"all": "all"},
                "frame_size": len(group_rows),
                "selected_size": take,
                "selection_probability": probability,
            }
        )
        for row in chosen:
            enriched = dict(row)
            enriched["__survey_stratum"] = label
            enriched["__survey_selection_probability"] = format(probability, ".17g")
            enriched["__survey_seed"] = args.seed
            selected.append(enriched)

    selected.sort(key=lambda row: (row["__survey_stratum"], row[args.id_column]))
    for index, row in enumerate(selected, 1):
        row["__survey_selection_order"] = str(index)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames + META_COLUMNS)
        writer.writeheader()
        writer.writerows(selected)

    manifest = {
        "method": "stratified_random" if group_columns else "simple_random",
        "allocation": args.allocation if group_columns else "not_applicable",
        "id_column": args.id_column,
        "strata_columns": group_columns,
        "seed": args.seed,
        "frame_rows": len(rows),
        "selected_rows": len(selected),
        "input_sha256": sha256_file(input_path),
        "output_sha256": sha256_file(output_path),
        "strata": manifest_strata,
        "warnings": [
            "вероятность относится к предоставленной рамке, а не доказывает полноту охвата целевой совокупности",
            "фактическое приглашение и поле остаются человеческим/уполномоченным контуром",
        ],
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Базовые детерминированные расчёты и отбор для АТОМА-020"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    proportion = subparsers.add_parser("sample-size-proportion")
    proportion.add_argument("--confidence", type=float, default=0.95)
    proportion.add_argument("--margin", type=float, required=True)
    proportion.add_argument("--proportion", type=float, default=0.5)
    proportion.add_argument("--population", type=int)
    proportion.add_argument("--design-effect", type=float, default=1.0)
    proportion.add_argument("--response-rate", type=float, default=1.0)
    proportion.set_defaults(handler=sample_size_proportion)

    mean = subparsers.add_parser("sample-size-mean")
    mean.add_argument("--confidence", type=float, default=0.95)
    mean.add_argument("--margin", type=float, required=True)
    mean.add_argument("--standard-deviation", type=float, required=True)
    mean.add_argument("--population", type=int)
    mean.add_argument("--design-effect", type=float, default=1.0)
    mean.add_argument("--response-rate", type=float, default=1.0)
    mean.set_defaults(handler=sample_size_mean)

    draw = subparsers.add_parser("draw-sample")
    draw.add_argument("--input", required=True)
    draw.add_argument("--output", required=True)
    draw.add_argument("--manifest", required=True)
    draw.add_argument("--id-column", required=True)
    draw.add_argument("--size", type=int, required=True)
    draw.add_argument("--seed", required=True)
    draw.add_argument("--strata", help="Столбцы через запятую")
    draw.add_argument("--allocation", choices=["proportional", "equal"], default="proportional")
    draw.set_defaults(handler=draw_sample)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        result = args.handler(args)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
