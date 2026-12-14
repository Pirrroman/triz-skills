#!/usr/bin/env python3
"""Create reproducible ATOM-063 assignments from a CSV cohort."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path


def parse_variants(raw: str) -> list[tuple[str, float]]:
    parsed: list[tuple[str, float]] = []
    seen: set[str] = set()
    for item in raw.split(","):
        if "=" not in item:
            raise ValueError("variants must use name=weight pairs")
        name, weight_raw = item.split("=", 1)
        name = name.strip()
        if not name or name in seen:
            raise ValueError("variant names must be non-empty and unique")
        try:
            weight = float(weight_raw)
        except ValueError as exc:
            raise ValueError(f"invalid weight for {name}") from exc
        if weight <= 0:
            raise ValueError("variant weights must be positive")
        parsed.append((name, weight))
        seen.add(name)
    total = sum(weight for _, weight in parsed)
    if len(parsed) < 2:
        raise ValueError("at least two variants are required")
    if not math.isclose(total, 1.0, rel_tol=0, abs_tol=1e-9):
        raise ValueError("variant weights must sum to 1")
    return parsed


def resolve_salt(args: argparse.Namespace) -> str:
    supplied = sum(bool(value) for value in (args.salt, args.salt_env, args.salt_file))
    if supplied != 1:
        raise ValueError("provide exactly one of --salt, --salt-env, or --salt-file")
    if args.salt:
        salt = args.salt
    elif args.salt_env:
        salt = os.environ.get(args.salt_env, "")
        if not salt:
            raise ValueError(f"environment variable {args.salt_env} is empty or missing")
    else:
        salt = Path(args.salt_file).read_text(encoding="utf-8").strip()
    if not salt:
        raise ValueError("salt cannot be empty")
    return salt


def score(salt: str, stratum: str, unit_id: str) -> float:
    digest = hashlib.sha256(f"{salt}\x1f{stratum}\x1f{unit_id}".encode("utf-8")).digest()
    return int.from_bytes(digest, "big") / (1 << (8 * len(digest)))


def choose_hash(value: float, variants: list[tuple[str, float]]) -> str:
    cumulative = 0.0
    for name, weight in variants:
        cumulative += weight
        if value < cumulative:
            return name
    return variants[-1][0]


def quotas(n: int, variants: list[tuple[str, float]]) -> dict[str, int]:
    raw = [n * weight for _, weight in variants]
    base = [math.floor(value) for value in raw]
    remaining = n - sum(base)
    order = sorted(range(len(variants)), key=lambda i: (-(raw[i] - base[i]), i))
    for index in order[:remaining]:
        base[index] += 1
    return {variants[i][0]: base[i] for i in range(len(variants))}


def assign_balanced(
    rows: list[dict[str, str]],
    id_column: str,
    stratum_column: str | None,
    variants: list[tuple[str, float]],
    salt: str,
) -> None:
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[row.get(stratum_column, "") if stratum_column else "__all__"].append(row)
    for stratum, group in sorted(groups.items()):
        group.sort(key=lambda row: row[id_column])
        seed = int.from_bytes(hashlib.sha256(f"{salt}\x1f{stratum}".encode()).digest()[:8], "big")
        random.Random(seed).shuffle(group)
        allocation = quotas(len(group), variants)
        labels = [name for name, _ in variants for _ in range(allocation[name])]
        random.Random(seed ^ 0x9E3779B97F4A7C15).shuffle(labels)
        for index, (row, label) in enumerate(zip(group, labels), start=1):
            row["assigned_variant"] = label
            row["assignment_score"] = ""
            row["assignment_order"] = str(index)


def assign_hash(
    rows: list[dict[str, str]],
    id_column: str,
    stratum_column: str | None,
    variants: list[tuple[str, float]],
    salt: str,
) -> None:
    for row in rows:
        stratum = row.get(stratum_column, "") if stratum_column else "__all__"
        value = score(salt, stratum, row[id_column])
        row["assigned_variant"] = choose_hash(value, variants)
        row["assignment_score"] = f"{value:.17g}"
        row["assignment_order"] = ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv")
    parser.add_argument("output_csv")
    parser.add_argument("--id-column", required=True)
    parser.add_argument("--variants", required=True)
    parser.add_argument("--method", choices=("balanced", "hash"), required=True)
    parser.add_argument("--stratum-column")
    parser.add_argument("--salt")
    parser.add_argument("--salt-env")
    parser.add_argument("--salt-file")
    parser.add_argument("--salt-reference", required=True)
    args = parser.parse_args()

    try:
        variants = parse_variants(args.variants)
        salt = resolve_salt(args)
        with open(args.input_csv, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError("input CSV has no header")
            if args.id_column not in reader.fieldnames:
                raise ValueError(f"missing id column: {args.id_column}")
            if args.stratum_column and args.stratum_column not in reader.fieldnames:
                raise ValueError(f"missing stratum column: {args.stratum_column}")
            rows = list(reader)
            fieldnames = list(reader.fieldnames)
        if not rows:
            raise ValueError("input CSV has no units")
        ids = [row[args.id_column].strip() for row in rows]
        if any(not unit_id for unit_id in ids):
            raise ValueError("unit IDs cannot be empty")
        duplicates = [unit_id for unit_id, count in Counter(ids).items() if count > 1]
        if duplicates:
            raise ValueError(f"duplicate unit IDs: {duplicates[:5]}")
        for row, unit_id in zip(rows, ids):
            row[args.id_column] = unit_id

        if args.method == "balanced":
            assign_balanced(rows, args.id_column, args.stratum_column, variants, salt)
        else:
            assign_hash(rows, args.id_column, args.stratum_column, variants, salt)

        output_fields = fieldnames + [
            "assigned_variant",
            "assignment_method",
            "assignment_score",
            "assignment_order",
            "salt_reference",
        ]
        for row in rows:
            row["assignment_method"] = args.method
            row["salt_reference"] = args.salt_reference
        with open(args.output_csv, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=output_fields)
            writer.writeheader()
            writer.writerows(rows)

        summary = {
            "units": len(rows),
            "method": args.method,
            "id_column": args.id_column,
            "stratum_column": args.stratum_column,
            "salt_reference": args.salt_reference,
            "counts": dict(sorted(Counter(row["assigned_variant"] for row in rows).items())),
            "output": str(Path(args.output_csv).resolve()),
            "guardrail": "Human approval is required before these assignments are exposed.",
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
