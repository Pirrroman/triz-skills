#!/usr/bin/env python3
"""Deterministically summarize an ATOM-064 session-attempt CSV."""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist


REQUIRED_COLUMNS = {
    "session_sequence",
    "session_id",
    "participant_id",
    "participant_type",
    "segment",
    "protocol_version",
    "prototype_version",
    "task_id",
    "outcome",
    "consent_status",
    "evidence_ref",
    "human_verified",
}
OUTCOMES = {"full_success", "partial_success", "failure", "not_performed"}
TRUE_VALUES = {"1", "true", "yes", "y", "да"}
FALSE_VALUES = {"0", "false", "no", "n", "нет", ""}
COUNT_FIELDS = (
    "error_count",
    "critical_error_count",
    "help_count",
    "moderator_intervention_count",
)


def parse_bool(value: str, field: str, row_number: int, errors: list[str]) -> bool:
    normalized = (value or "").strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    errors.append(f"row {row_number}: {field} must be boolean, got {value!r}")
    return False


def parse_nonnegative_int(
    value: str, field: str, row_number: int, errors: list[str]
) -> int:
    if value is None or value.strip() == "":
        return 0
    try:
        parsed = int(value)
    except ValueError:
        errors.append(f"row {row_number}: {field} must be an integer")
        return 0
    if parsed < 0:
        errors.append(f"row {row_number}: {field} must be non-negative")
        return 0
    return parsed


def parse_optional_nonnegative_float(
    value: str, field: str, row_number: int, errors: list[str]
) -> float | None:
    if value is None or value.strip() == "":
        return None
    try:
        parsed = float(value)
    except ValueError:
        errors.append(f"row {row_number}: {field} must be numeric")
        return None
    if not math.isfinite(parsed) or parsed < 0:
        errors.append(f"row {row_number}: {field} must be finite and non-negative")
        return None
    return parsed


def wilson_interval(successes: int, trials: int, confidence: float) -> list[float] | None:
    if trials == 0:
        return None
    z = NormalDist().inv_cdf(1 - (1 - confidence) / 2)
    proportion = successes / trials
    denominator = 1 + z * z / trials
    centre = proportion + z * z / (2 * trials)
    radius = z * math.sqrt(
        proportion * (1 - proportion) / trials + z * z / (4 * trials * trials)
    )
    return [
        round((centre - radius) / denominator, 6),
        round((centre + radius) / denominator, 6),
    ]


def summarize_group(rows: list[dict], confidence: float) -> dict:
    started = [row for row in rows if row["outcome"] != "not_performed"]
    durations = [row["duration_seconds"] for row in started if row["duration_seconds"] is not None]
    subjective = [
        row["subjective_score"] for row in rows if row["subjective_score"] is not None
    ]
    outcome_counts = {name: 0 for name in sorted(OUTCOMES)}
    for row in rows:
        outcome_counts[row["outcome"]] += 1
    full_successes = outcome_counts["full_success"]
    any_success = full_successes + outcome_counts["partial_success"]
    return {
        "attempt_rows": len(rows),
        "started_attempts": len(started),
        "unique_participants": len({row["participant_id"] for row in rows}),
        "outcomes": outcome_counts,
        "full_success_rate_among_started": (
            round(full_successes / len(started), 6) if started else None
        ),
        "full_or_partial_success_rate_among_started": (
            round(any_success / len(started), 6) if started else None
        ),
        "full_success_wilson_interval": wilson_interval(
            full_successes, len(started), confidence
        ),
        "duration_seconds": {
            "n": len(durations),
            "mean": round(statistics.fmean(durations), 6) if durations else None,
            "median": round(statistics.median(durations), 6) if durations else None,
        },
        "counts": {
            field: sum(row[field] for row in rows) for field in COUNT_FIELDS
        },
        "technical_issue_rows": sum(1 for row in rows if row["technical_issue"]),
        "think_aloud_rows": sum(1 for row in rows if row["think_aloud"]),
        "subjective_score": {
            "n": len(subjective),
            "mean": round(statistics.fmean(subjective), 6) if subjective else None,
            "median": round(statistics.median(subjective), 6) if subjective else None,
        },
    }


def discovery_curves(rows: list[dict]) -> list[dict]:
    by_design: dict[tuple[str, str], dict[tuple[int, str], set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for row in rows:
        design = (row["prototype_version"], row["protocol_version"])
        session_key = (row["session_sequence"], row["session_id"])
        by_design[design][session_key].update(row["problem_ids"])

    result = []
    for (prototype_version, protocol_version), sessions in sorted(by_design.items()):
        seen: set[str] = set()
        points = []
        for (sequence, session_id), problems in sorted(sessions.items()):
            new_problems = sorted(problems - seen)
            seen.update(problems)
            points.append(
                {
                    "session_sequence": sequence,
                    "session_id": session_id,
                    "new_problem_ids": new_problems,
                    "new_problem_count": len(new_problems),
                    "cumulative_unique_problem_count": len(seen),
                }
            )
        result.append(
            {
                "prototype_version": prototype_version,
                "protocol_version": protocol_version,
                "points": points,
            }
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--confidence", type=float, default=0.95)
    args = parser.parse_args()

    if not 0 < args.confidence < 1:
        parser.error("--confidence must be between 0 and 1")

    errors: list[str] = []
    warnings: list[str] = []
    normalized_rows: list[dict] = []

    with args.csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing_columns = sorted(REQUIRED_COLUMNS - columns)
        if missing_columns:
            print(
                json.dumps(
                    {"errors": [f"missing columns: {', '.join(missing_columns)}"]},
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1

        for row_number, raw in enumerate(reader, start=2):
            for field in REQUIRED_COLUMNS:
                if (raw.get(field) or "").strip() == "":
                    errors.append(f"row {row_number}: missing {field}")

            try:
                session_sequence = int((raw.get("session_sequence") or "").strip())
                if session_sequence < 1:
                    raise ValueError
            except ValueError:
                errors.append(f"row {row_number}: session_sequence must be a positive integer")
                session_sequence = row_number

            outcome = (raw.get("outcome") or "").strip()
            if outcome not in OUTCOMES:
                errors.append(f"row {row_number}: unsupported outcome {outcome!r}")

            participant_type = (raw.get("participant_type") or "").strip().lower()
            if participant_type != "real":
                errors.append(
                    f"row {row_number}: participant_type must be real; synthetic evidence is forbidden"
                )

            consent_status = (raw.get("consent_status") or "").strip().lower()
            if consent_status != "valid":
                errors.append(f"row {row_number}: consent_status must be valid")

            human_verified = parse_bool(
                raw.get("human_verified", ""), "human_verified", row_number, errors
            )
            if not human_verified:
                warnings.append(f"row {row_number}: evidence has not been human-verified")

            duration = parse_optional_nonnegative_float(
                raw.get("duration_seconds", ""),
                "duration_seconds",
                row_number,
                errors,
            )
            if outcome in {"full_success", "partial_success", "failure"} and duration is None:
                warnings.append(f"row {row_number}: started task has no duration")

            counts = {
                field: parse_nonnegative_int(raw.get(field, ""), field, row_number, errors)
                for field in COUNT_FIELDS
            }
            subjective_score = parse_optional_nonnegative_float(
                raw.get("subjective_score", ""),
                "subjective_score",
                row_number,
                errors,
            )
            technical_issue = parse_bool(
                raw.get("technical_issue", ""),
                "technical_issue",
                row_number,
                errors,
            )
            think_aloud = parse_bool(
                raw.get("think_aloud", ""),
                "think_aloud",
                row_number,
                errors,
            )
            problem_ids = {
                item.strip()
                for item in (raw.get("problem_ids") or "").split(";")
                if item.strip()
            }

            normalized_rows.append(
                {
                    "session_sequence": session_sequence,
                    "session_id": (raw.get("session_id") or "").strip(),
                    "participant_id": (raw.get("participant_id") or "").strip(),
                    "segment": (raw.get("segment") or "").strip(),
                    "protocol_version": (raw.get("protocol_version") or "").strip(),
                    "prototype_version": (raw.get("prototype_version") or "").strip(),
                    "task_id": (raw.get("task_id") or "").strip(),
                    "outcome": outcome,
                    "duration_seconds": duration,
                    "subjective_score": subjective_score,
                    "technical_issue": technical_issue,
                    "think_aloud": think_aloud,
                    "problem_ids": problem_ids,
                    **counts,
                }
            )

    if errors:
        print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
        return 1

    grouped: dict[tuple[str, str, str, str], list[dict]] = defaultdict(list)
    for row in normalized_rows:
        key = (
            row["prototype_version"],
            row["protocol_version"],
            row["segment"],
            row["task_id"],
        )
        grouped[key].append(row)

    group_results = []
    for key, rows in sorted(grouped.items()):
        prototype_version, protocol_version, segment, task_id = key
        group_results.append(
            {
                "prototype_version": prototype_version,
                "protocol_version": protocol_version,
                "segment": segment,
                "task_id": task_id,
                **summarize_group(rows, args.confidence),
            }
        )

    output = {
        "source": str(args.csv_path),
        "confidence": args.confidence,
        "interpretation_warning": (
            "Описательные результаты относятся только к фактически наблюдавшейся "
            "выборке. Они не устанавливают причинное превосходство, популяционную "
            "частоту или готовность к масштабированию."
        ),
        "row_count": len(normalized_rows),
        "groups": group_results,
        "problem_discovery_curves": discovery_curves(normalized_rows),
        "warnings": warnings,
    }
    serialized = json.dumps(output, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(serialized + "\n", encoding="utf-8")
    else:
        print(serialized)
    return 0


if __name__ == "__main__":
    sys.exit(main())
