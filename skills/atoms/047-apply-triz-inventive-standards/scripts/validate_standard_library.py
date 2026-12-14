#!/usr/bin/env python3
"""Validate a local machine-readable library for ATOM-047."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any


EXPECTED_COUNTS = {1: 13, 2: 23, 3: 6, 4: 17, 5: 17}
ROOT_FIELDS = ("library_id", "version", "as_of_date", "source", "checksum", "standards")
STANDARD_FIELDS = (
    "id",
    "class",
    "subclass",
    "title",
    "applicability_condition",
    "problem_model",
    "solution_model",
    "source_ref",
)


def is_nonempty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict, tuple, set)):
        return bool(value)
    return True


def canonical_checksum(standards: list[dict[str, Any]]) -> str:
    payload = json.dumps(
        standards,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def validate(data: Any) -> tuple[list[str], dict[str, Any]]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Корень файла должен быть JSON-объектом."], {}

    for field in ROOT_FIELDS:
        if field not in data or not is_nonempty(data[field]):
            errors.append(f"Отсутствует или пусто корневое поле: {field}.")

    standards = data.get("standards")
    if not isinstance(standards, list):
        return errors + ["Поле standards должно быть массивом."], {}

    if len(standards) != 76:
        errors.append(f"Ожидалось 76 стандартов, получено {len(standards)}.")

    ids: list[str] = []
    class_counts: Counter[int] = Counter()
    for index, record in enumerate(standards, start=1):
        prefix = f"standards[{index - 1}]"
        if not isinstance(record, dict):
            errors.append(f"{prefix} должен быть объектом.")
            continue
        for field in STANDARD_FIELDS:
            if field not in record or not is_nonempty(record[field]):
                errors.append(f"{prefix}: отсутствует или пусто поле {field}.")

        record_id = record.get("id")
        if isinstance(record_id, str) and record_id.strip():
            ids.append(record_id.strip())

        class_value = record.get("class")
        if isinstance(class_value, bool) or not isinstance(class_value, int):
            errors.append(f"{prefix}: class должен быть целым числом 1–5.")
        elif class_value not in EXPECTED_COUNTS:
            errors.append(f"{prefix}: недопустимый class={class_value}.")
        else:
            class_counts[class_value] += 1

    duplicates = sorted(item for item, count in Counter(ids).items() if count > 1)
    if duplicates:
        errors.append("Дублирующиеся идентификаторы: " + ", ".join(duplicates) + ".")

    actual_counts = {key: class_counts.get(key, 0) for key in EXPECTED_COUNTS}
    if actual_counts != EXPECTED_COUNTS:
        errors.append(
            "Неверное распределение по классам: "
            + json.dumps(actual_counts, ensure_ascii=False, sort_keys=True)
            + f"; ожидалось {EXPECTED_COUNTS}."
        )

    computed = canonical_checksum(standards)
    declared = data.get("checksum")
    if is_nonempty(declared):
        if not isinstance(declared, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", declared):
            errors.append("checksum должен иметь формат sha256:<64 строчных hex-символа>.")
        elif declared != computed:
            errors.append("Контрольная сумма не совпадает с массивом standards.")

    summary = {
        "status": "PASS" if not errors else "FAIL",
        "library_id": data.get("library_id"),
        "version": data.get("version"),
        "standards_count": len(standards),
        "class_counts": actual_counts,
        "declared_checksum": declared,
        "computed_checksum": computed,
        "errors": errors,
    }
    return errors, summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="Path to the standards library JSON file")
    args = parser.parse_args()

    try:
        raw = args.library.read_text(encoding="utf-8")
        data = json.loads(raw)
    except FileNotFoundError:
        print(json.dumps({"status": "FAIL", "errors": ["Файл не найден."]}, ensure_ascii=False))
        return 2
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "errors": [f"Не удалось прочитать JSON: {exc}"]}, ensure_ascii=False))
        return 2

    errors, summary = validate(data)
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
