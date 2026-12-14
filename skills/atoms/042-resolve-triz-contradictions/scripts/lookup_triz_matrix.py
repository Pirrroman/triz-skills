#!/usr/bin/env python3
"""Validate and query a local versioned TRIZ contradiction matrix."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REQUIRED_TOP_LEVEL = {
    "schema_version",
    "reference_id",
    "version",
    "title",
    "parameters",
    "principles",
    "matrix",
}


def present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def load_json(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"Невозможно прочитать корректный JSON: {exc}"]
    if not isinstance(data, dict):
        return None, ["Корневое значение справочника должно быть объектом"]
    return data, []


def validate_entries(
    value: Any,
    label: str,
    expected_count: int,
    allow_partial: bool,
    errors: list[str],
) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list):
        errors.append(f"{label}: ожидается массив")
        return {}
    if not allow_partial and len(value) != expected_count:
        errors.append(f"{label}: ожидается {expected_count} записей, получено {len(value)}")
    if allow_partial and not value:
        errors.append(f"{label}: массив не должен быть пустым")

    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(value):
        path = f"{label}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{path}: ожидается объект")
            continue
        for field in ("id", "name", "definition"):
            if not present(item.get(field)):
                errors.append(f"{path}.{field}: обязательное непустое поле")
        item_id = str(item.get("id", ""))
        if item_id in result:
            errors.append(f"{path}.id: дублирующийся идентификатор {item_id!r}")
        elif item_id:
            result[item_id] = item
    return result


def validate_reference(data: dict[str, Any], allow_partial: bool) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    missing = sorted(REQUIRED_TOP_LEVEL - data.keys())
    for field in missing:
        errors.append(f"$.{field}: отсутствует поле")
    if missing:
        return errors, warnings

    for field in ("schema_version", "reference_id", "version", "title"):
        if not present(data.get(field)):
            errors.append(f"$.{field}: обязательное непустое поле")

    parameters = validate_entries(data["parameters"], "$.parameters", 39, allow_partial, errors)
    principles = validate_entries(data["principles"], "$.principles", 40, allow_partial, errors)

    matrix = data["matrix"]
    if not isinstance(matrix, dict):
        errors.append("$.matrix: ожидается объект направленных ячеек")
        return errors, warnings

    expected_keys = {f"{left}>{right}" for left in parameters for right in parameters}
    actual_keys = set(matrix)
    if not allow_partial:
        missing_keys = expected_keys - actual_keys
        extra_keys = actual_keys - expected_keys
        if missing_keys:
            preview = ", ".join(sorted(missing_keys)[:5])
            errors.append(f"$.matrix: отсутствует {len(missing_keys)} ячеек; примеры: {preview}")
        if extra_keys:
            preview = ", ".join(sorted(extra_keys)[:5])
            errors.append(f"$.matrix: неизвестные ключи; примеры: {preview}")

    for key, principle_ids in matrix.items():
        if key not in expected_keys:
            if allow_partial:
                errors.append(f"$.matrix.{key}: параметры ключа отсутствуют в справочнике")
            continue
        if not isinstance(principle_ids, list):
            errors.append(f"$.matrix.{key}: ожидается массив идентификаторов")
            continue
        seen: set[str] = set()
        for raw_id in principle_ids:
            principle_id = str(raw_id)
            if principle_id not in principles:
                errors.append(f"$.matrix.{key}: неизвестный принцип {principle_id!r}")
            if principle_id in seen:
                errors.append(f"$.matrix.{key}: повтор принципа {principle_id!r}")
            seen.add(principle_id)

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Проверить или запросить направленную ячейку локальной матрицы ТРИЗ"
    )
    parser.add_argument("reference", type=Path)
    parser.add_argument("improving_id", nargs="?")
    parser.add_argument("worsening_id", nargs="?")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Разрешить неполный тестовый справочник; не использовать в рабочем проходе АТОМА-042",
    )
    args = parser.parse_args()

    data, load_errors = load_json(args.reference)
    if load_errors:
        for error in load_errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    assert data is not None

    errors, warnings = validate_reference(data, args.allow_partial)
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"INVALID: {len(errors)} error(s)", file=sys.stderr)
        return 1

    if args.validate_only:
        print(
            json.dumps(
                {
                    "status": "valid",
                    "reference_id": data["reference_id"],
                    "version": data["version"],
                    "parameters": len(data["parameters"]),
                    "principles": len(data["principles"]),
                    "matrix_cells": len(data["matrix"]),
                    "partial_test_mode": args.allow_partial,
                },
                ensure_ascii=False,
                indent=2 if args.pretty else None,
            )
        )
        return 0

    if args.improving_id is None or args.worsening_id is None:
        parser.error("для поиска нужны improving_id и worsening_id либо --validate-only")

    improving_id = str(args.improving_id)
    worsening_id = str(args.worsening_id)
    parameters = {str(item["id"]): item for item in data["parameters"]}
    principles = {str(item["id"]): item for item in data["principles"]}

    if improving_id not in parameters:
        print(f"ERROR: неизвестный улучшаемый параметр {improving_id!r}", file=sys.stderr)
        return 1
    if worsening_id not in parameters:
        print(f"ERROR: неизвестный ухудшаемый параметр {worsening_id!r}", file=sys.stderr)
        return 1

    matrix_key = f"{improving_id}>{worsening_id}"
    if matrix_key not in data["matrix"]:
        print(f"ERROR: ячейка {matrix_key!r} отсутствует; пустая ячейка должна быть записана как []", file=sys.stderr)
        return 1

    principle_ids = [str(value) for value in data["matrix"][matrix_key]]
    result = {
        "reference_id": data["reference_id"],
        "version": data["version"],
        "title": data["title"],
        "direction": "improving>worsening",
        "matrix_key": matrix_key,
        "improving_parameter": parameters[improving_id],
        "worsening_parameter": parameters[worsening_id],
        "cell_status": "recommendations" if principle_ids else "empty",
        "principle_ids_in_source_order": principle_ids,
        "principles": [principles[item_id] for item_id in principle_ids],
        "partial_test_mode": args.allow_partial,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
