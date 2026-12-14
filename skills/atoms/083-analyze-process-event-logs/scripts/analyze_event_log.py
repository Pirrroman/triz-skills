#!/usr/bin/env python3
"""Deterministic baseline executor for ATOM-083 event-log analysis.

Uses only the Python standard library. It produces ART-096..099 compatible
JSON/CSV outputs. The discovered direct-follow graph is deliberately labelled
as a baseline observed representation, not a complete normative process model.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = "0.2"
ALGORITHM = "atom-083-baseline-direct-follow-v1"


class ValidationError(Exception):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_records(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            delimiter = "\t" if suffix == ".tsv" else ","
            return [dict(row) for row in csv.DictReader(handle, delimiter=delimiter)]
    if suffix == ".jsonl":
        with path.open("r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [dict(row) for row in data]
        if isinstance(data, dict) and isinstance(data.get("records"), list):
            return [dict(row) for row in data["records"]]
        raise ValidationError(f"JSON {path} must be a list or contain a records list")
    raise ValidationError(f"Unsupported input format: {path.suffix}; use CSV, TSV, JSON or JSONL")


def require_columns(records: list[dict[str, Any]], columns: Iterable[str], label: str) -> None:
    if not records:
        raise ValidationError(f"{label} is empty")
    available = set().union(*(row.keys() for row in records))
    missing = [column for column in columns if column not in available]
    if missing:
        raise ValidationError(f"{label} lacks columns: {', '.join(missing)}")


def parse_offset(value: str | None) -> timezone | None:
    if not value:
        return None
    if value == "Z" or value == "+00:00":
        return timezone.utc
    sign = 1 if value.startswith("+") else -1 if value.startswith("-") else 0
    if not sign:
        raise ValidationError("--naive-utc-offset must look like +05:00 or -03:30")
    try:
        hours, minutes = map(int, value[1:].split(":"))
    except Exception as exc:
        raise ValidationError("--naive-utc-offset must look like +05:00 or -03:30") from exc
    if hours > 23 or minutes > 59:
        raise ValidationError("Invalid UTC offset")
    return timezone(sign * timedelta(hours=hours, minutes=minutes))


def parse_timestamp(value: Any, naive_zone: timezone | None) -> datetime:
    text = str(value).strip()
    if not text:
        raise ValidationError("Empty timestamp")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        result = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"Timestamp is not ISO-8601: {value!r}") from exc
    if result.tzinfo is None:
        if naive_zone is None:
            raise ValidationError(
                f"Naive timestamp {value!r}; provide timezone in data or --naive-utc-offset"
            )
        result = result.replace(tzinfo=naive_zone)
    return result.astimezone(timezone.utc)


def sort_key(value: Any) -> tuple[int, Any]:
    text = str(value).strip()
    try:
        return (0, float(text))
    except ValueError:
        return (1, text)


@dataclass(frozen=True)
class Event:
    event_id: str
    activity: str
    timestamp: datetime
    order_value: str | None
    raw: dict[str, Any]


@dataclass
class Execution:
    execution_type: str
    execution_id: str
    events: list[Event]


def prepare_events(records: list[dict[str, Any]], args: argparse.Namespace) -> tuple[dict[str, Event], dict[str, Any]]:
    required = [args.event_id_col, args.activity_col, args.timestamp_col]
    if args.order_col:
        required.append(args.order_col)
    if args.mode == "case-centric":
        required.append(args.case_id_col)
    require_columns(records, required, "event log")

    naive_zone = parse_offset(args.naive_utc_offset)
    events: dict[str, Event] = {}
    missing = Counter()
    for index, row in enumerate(records, start=2):
        for column in required:
            if row.get(column) is None or str(row.get(column)).strip() == "":
                missing[column] += 1
        event_id = str(row.get(args.event_id_col, "")).strip()
        activity = str(row.get(args.activity_col, "")).strip()
        if not event_id or not activity:
            continue
        if event_id in events:
            raise ValidationError(f"Duplicate event id {event_id!r} at input row {index}")
        timestamp = parse_timestamp(row.get(args.timestamp_col), naive_zone)
        order_value = str(row.get(args.order_col)).strip() if args.order_col else None
        events[event_id] = Event(event_id, activity, timestamp, order_value, row)
    if missing:
        details = ", ".join(f"{key}={value}" for key, value in sorted(missing.items()))
        raise ValidationError(f"Missing required values: {details}")
    return events, {"input_rows": len(records), "valid_events": len(events)}


def build_executions(events: dict[str, Event], args: argparse.Namespace) -> tuple[list[Execution], dict[str, Any]]:
    groups: dict[tuple[str, str], list[Event]] = defaultdict(list)
    relation_stats: dict[str, Any] = {}
    if args.mode == "case-centric":
        for event in events.values():
            case_id = str(event.raw.get(args.case_id_col, "")).strip()
            groups[("case", case_id)].append(event)
    else:
        if not args.relations:
            raise ValidationError("object-centric mode requires --relations")
        records = read_records(args.relations)
        cols = [args.relation_event_id_col, args.object_type_col, args.object_id_col]
        require_columns(records, cols, "event-object relations")
        seen_relations: set[tuple[str, str, str]] = set()
        linked_events: set[str] = set()
        by_type = Counter()
        for row in records:
            event_id = str(row[args.relation_event_id_col]).strip()
            object_type = str(row[args.object_type_col]).strip()
            object_id = str(row[args.object_id_col]).strip()
            if not event_id or not object_type or not object_id:
                raise ValidationError("Empty event_id, object_type or object_id in relations")
            if event_id not in events:
                raise ValidationError(f"Relation refers to unknown event {event_id!r}")
            key = (event_id, object_type, object_id)
            if key in seen_relations:
                continue
            seen_relations.add(key)
            linked_events.add(event_id)
            by_type[object_type] += 1
            groups[(object_type, object_id)].append(events[event_id])
        unlinked = sorted(set(events) - linked_events)
        if unlinked:
            sample = ", ".join(unlinked[:10])
            raise ValidationError(f"Events without object relations: {sample}")
        relation_stats = {
            "relation_file": str(args.relations),
            "relation_sha256": sha256(args.relations),
            "event_object_relations": len(seen_relations),
            "relations_by_object_type": dict(sorted(by_type.items())),
        }
        if args.object_relations:
            object_links = read_records(args.object_relations)
            relation_stats.update(
                {
                    "object_relation_file": str(args.object_relations),
                    "object_relation_sha256": sha256(args.object_relations),
                    "object_object_relations": len(object_links),
                }
            )

    executions = [Execution(kind, identifier, items) for (kind, identifier), items in groups.items()]
    if not executions:
        raise ValidationError("No process executions could be formed")
    return executions, relation_stats


def event_batches(execution: Execution, args: argparse.Namespace) -> tuple[list[list[Event]], int]:
    ordered = sorted(
        execution.events,
        key=lambda event: (
            event.timestamp,
            sort_key(event.order_value) if args.order_col else (0, 0),
            event.event_id,
        ),
    )
    by_time: dict[datetime, list[Event]] = defaultdict(list)
    for event in ordered:
        by_time[event.timestamp].append(event)
    tie_groups = sum(1 for values in by_time.values() if len(values) > 1)
    if args.order_col:
        for timestamp, values in by_time.items():
            orders = [event.order_value for event in values]
            if len(orders) != len(set(orders)):
                raise ValidationError(
                    f"Ambiguous order in {execution.execution_type}:{execution.execution_id} at {timestamp.isoformat()}"
                )
        return [[event] for event in ordered], tie_groups
    if tie_groups and args.tie_policy == "error":
        raise ValidationError(
            f"Equal timestamps in {execution.execution_type}:{execution.execution_id}; "
            "provide --order-col or use --tie-policy concurrent"
        )
    batches = []
    for timestamp in sorted(by_time):
        batches.append(sorted(by_time[timestamp], key=lambda event: (event.activity, event.event_id)))
    return batches, tie_groups


def batch_token(batch: list[Event]) -> str:
    activities = sorted(event.activity for event in batch)
    return activities[0] if len(activities) == 1 else "{" + "|".join(activities) + "}"


def analyze(executions: list[Execution], args: argparse.Namespace) -> dict[str, Any]:
    variants: dict[tuple[str, str], list[float]] = defaultdict(list)
    variant_examples: dict[tuple[str, str], list[str]] = defaultdict(list)
    denominators = Counter(execution.execution_type for execution in executions)
    activities = Counter()
    activities_by_type: dict[str, Counter[str]] = defaultdict(Counter)
    transitions = Counter()
    waits: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    starts = Counter()
    ends = Counter()
    tie_groups_total = 0
    execution_rows = []

    for execution in executions:
        batches, tie_groups = event_batches(execution, args)
        tie_groups_total += tie_groups
        tokens = [batch_token(batch) for batch in batches]
        trace = " → ".join(tokens)
        duration = (batches[-1][0].timestamp - batches[0][0].timestamp).total_seconds()
        key = (execution.execution_type, trace)
        variants[key].append(duration)
        if len(variant_examples[key]) < 20:
            variant_examples[key].append(execution.execution_id)
        execution_rows.append(
            {
                "execution_type": execution.execution_type,
                "execution_id": execution.execution_id,
                "trace": trace,
                "event_batches": [[event.event_id for event in batch] for batch in batches],
                "start_time_utc": batches[0][0].timestamp.isoformat(),
                "end_time_utc": batches[-1][0].timestamp.isoformat(),
                "duration_seconds": duration,
            }
        )

        for batch in batches:
            for event in batch:
                activities[event.activity] += 1
                activities_by_type[execution.execution_type][event.activity] += 1
        for event in batches[0]:
            starts[(execution.execution_type, event.activity)] += 1
        for event in batches[-1]:
            ends[(execution.execution_type, event.activity)] += 1
        for left, right in zip(batches, batches[1:]):
            wait = (right[0].timestamp - left[0].timestamp).total_seconds()
            for source in left:
                for target in right:
                    edge = (execution.execution_type, source.activity, target.activity)
                    transitions[edge] += 1
                    waits[edge].append(wait)

    variant_rows = []
    for index, ((execution_type, trace), durations) in enumerate(
        sorted(variants.items(), key=lambda item: (-len(item[1]), item[0])), start=1
    ):
        count = len(durations)
        denominator = denominators[execution_type]
        variant_rows.append(
            {
                "variant_id": f"VAR-{index:04d}",
                "execution_type": execution_type,
                "trace": trace,
                "count": count,
                "denominator": denominator,
                "share": count / denominator,
                "median_duration_seconds": statistics.median(durations),
                "mean_duration_seconds": statistics.fmean(durations),
                "min_duration_seconds": min(durations),
                "max_duration_seconds": max(durations),
                "example_execution_ids": variant_examples[(execution_type, trace)],
            }
        )

    edge_rows = []
    for (execution_type, source, target), count in sorted(transitions.items()):
        edge_rows.append(
            {
                "execution_type": execution_type,
                "source": source,
                "target": target,
                "count": count,
                "median_wait_seconds": statistics.median(waits[(execution_type, source, target)]),
            }
        )

    return {
        "variant_rows": variant_rows,
        "edge_rows": edge_rows,
        "activity_counts": dict(sorted(activities.items())),
        "activity_counts_by_execution_type": {
            key: dict(sorted(value.items())) for key, value in sorted(activities_by_type.items())
        },
        "denominators": dict(sorted(denominators.items())),
        "starts": [
            {"execution_type": key[0], "activity": key[1], "count": value}
            for key, value in sorted(starts.items())
        ],
        "ends": [
            {"execution_type": key[0], "activity": key[1], "count": value}
            for key, value in sorted(ends.items())
        ],
        "equal_timestamp_groups": tie_groups_total,
        "execution_rows": execution_rows,
    }


def conformance(observed_edges: list[dict[str, Any]], args: argparse.Namespace) -> dict[str, Any] | None:
    if not args.reference_model:
        return None
    if not args.reference_independent:
        raise ValidationError(
            "Conformance requires --reference-independent after human confirmation of independence"
        )
    reference = json.loads(args.reference_model.read_text(encoding="utf-8"))
    reference_mode = reference.get("representation_mode")
    if reference_mode and reference_mode != args.mode:
        raise ValidationError("Reference model representation_mode is incompatible with analysis mode")

    def key(edge: dict[str, Any]) -> tuple[str, str, str]:
        return (
            str(edge.get("execution_type", "case")),
            str(edge["source"]),
            str(edge["target"]),
        )

    observed = {key(edge): int(edge["count"]) for edge in observed_edges}
    expected = {key(edge) for edge in reference.get("edges", [])}
    if not expected:
        raise ValidationError("Reference model has no edges")
    covered = sum(count for edge, count in observed.items() if edge in expected)
    total = sum(observed.values())
    return {
        "reference_path": str(args.reference_model),
        "reference_sha256": sha256(args.reference_model),
        "independence_confirmed_by_human": True,
        "observed_transition_coverage": covered / total if total else None,
        "unexpected_observed_edges": [list(edge) for edge in sorted(set(observed) - expected)],
        "expected_edges_not_observed": [list(edge) for edge in sorted(expected - set(observed))],
        "warning": "Transition coverage is a baseline diagnostic, not a complete conformance fitness measure.",
    }


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_variants_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    columns = [
        "variant_id", "execution_type", "trace", "count", "denominator", "share",
        "median_duration_seconds", "mean_duration_seconds", "min_duration_seconds",
        "max_duration_seconds", "example_execution_ids",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            item = dict(row)
            item["example_execution_ids"] = json.dumps(item["example_execution_ids"], ensure_ascii=False)
            writer.writerow(item)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Execute ATOM-083 baseline event-log analysis")
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--research-task", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--mode", choices=["case-centric", "object-centric"], required=True)
    parser.add_argument("--event-id-col", default="event_id")
    parser.add_argument("--activity-col", default="activity")
    parser.add_argument("--timestamp-col", default="timestamp")
    parser.add_argument("--case-id-col", default="case_id")
    parser.add_argument("--order-col")
    parser.add_argument("--tie-policy", choices=["error", "concurrent"], default="error")
    parser.add_argument("--naive-utc-offset")
    parser.add_argument("--relations", type=Path)
    parser.add_argument("--relation-event-id-col", default="event_id")
    parser.add_argument("--object-type-col", default="object_type")
    parser.add_argument("--object-id-col", default="object_id")
    parser.add_argument("--object-relations", type=Path)
    parser.add_argument("--reference-model", type=Path)
    parser.add_argument("--reference-independent", action="store_true")
    parser.add_argument("--period-label", required=True)
    parser.add_argument("--coverage-notes", required=True)
    parser.add_argument("--filters-notes", default="No additional filters declared")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    for path in [args.events, args.research_task, args.relations, args.object_relations, args.reference_model]:
        if path and not path.is_file():
            raise ValidationError(f"File not found: {path}")
    if args.mode == "case-centric" and args.relations:
        raise ValidationError("--relations is only used in object-centric mode")

    started = datetime.now(timezone.utc)
    records = read_records(args.events)
    events, event_stats = prepare_events(records, args)
    executions, relation_stats = build_executions(events, args)
    result = analyze(executions, args)
    conformance_result = conformance(result["edge_rows"], args)

    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    task_text = args.research_task.read_text(encoding="utf-8", errors="replace")
    specification = {
        "artifact_id": "АРТ-096",
        "artifact_type": "СПЕЦИФИКАЦИЯ_АНАЛИЗА_ПРОЦЕССА_ПО_СОБЫТИЯМ",
        "schema_version": SCHEMA_VERSION,
        "representation_mode": args.mode,
        "research_task": {
            "path": str(args.research_task),
            "sha256": sha256(args.research_task),
            "preview": task_text[:1000],
        },
        "event_log": {
            "path": str(args.events),
            "sha256": sha256(args.events),
            "event_id_column": args.event_id_col,
            "activity_column": args.activity_col,
            "timestamp_column": args.timestamp_col,
            "case_id_column": args.case_id_col if args.mode == "case-centric" else None,
            "order_column": args.order_col,
            "tie_policy": args.tie_policy,
            "naive_utc_offset": args.naive_utc_offset,
            "period": args.period_label,
            "coverage": args.coverage_notes,
            "filters": args.filters_notes,
        },
        "object_relations": relation_stats or None,
        "analysis_modes": {
            "discovery": True,
            "variants": True,
            "performance": True,
            "conformance": bool(args.reference_model),
        },
        "algorithm": {"name": ALGORITHM, "script_sha256": sha256(Path(__file__))},
        "limitations": [
            "Direct-follow output is a baseline observed representation, not a complete normative model.",
            "Coverage notes are human-declared and must be independently reviewed.",
            "Sensitivity analysis is not automated by the baseline executor and remains required.",
        ],
    }
    model = {
        "artifact_id": "АРТ-097",
        "artifact_type": "МОДЕЛЬ_ПРОЦЕССА_ПО_ЖУРНАЛУ_СОБЫТИЙ",
        "schema_version": SCHEMA_VERSION,
        "source_kind": "observed",
        "representation_mode": args.mode,
        "activities": dict(sorted(Counter(event.activity for event in events.values()).items())),
        "activities_by_execution_type": result["activity_counts_by_execution_type"],
        "starts": result["starts"],
        "ends": result["ends"],
        "edges": result["edge_rows"],
        "algorithm": specification["algorithm"],
        "event_log_sha256": specification["event_log"]["sha256"],
        "execution_index_file": "art-097-execution-index.jsonl",
        "warning": "Observed model; do not treat as normative truth or an independent reference for this log.",
    }
    variants = {
        "artifact_id": "АРТ-098",
        "artifact_type": "РЕЕСТР_ВАРИАНТОВ_И_ПОКАЗАТЕЛЕЙ_ПРОЦЕССА",
        "schema_version": SCHEMA_VERSION,
        "representation_mode": args.mode,
        "denominators": result["denominators"],
        "variants": result["variant_rows"],
        "conformance": conformance_result,
    }
    diagnostics = {
        **event_stats,
        "executions": len(executions),
        "denominators": result["denominators"],
        "equal_timestamp_groups": result["equal_timestamp_groups"],
        "tie_policy": args.tie_policy,
        "coverage_notes": args.coverage_notes,
        "relation_stats": relation_stats or None,
        "sensitivity_status": "not_performed_by_baseline_executor",
        "elapsed_seconds": (datetime.now(timezone.utc) - started).total_seconds(),
        "human_review_required": [
            "event/case/object semantics",
            "coverage and missing events",
            "normative meaning and independence of reference",
            "high-consequence interpretation",
        ],
    }

    paths = {
        "art_096": output / "art-096-specification.json",
        "art_097": output / "art-097-process-model.json",
        "art_098_json": output / "art-098-variants-metrics.json",
        "art_098_csv": output / "art-098-variants-metrics.csv",
        "execution_index": output / "art-097-execution-index.jsonl",
        "diagnostics": output / "diagnostics.json",
    }
    write_json(paths["art_096"], specification)
    write_json(paths["art_097"], model)
    write_json(paths["art_098_json"], variants)
    write_variants_csv(paths["art_098_csv"], result["variant_rows"])
    write_jsonl(paths["execution_index"], result["execution_rows"])
    write_json(paths["diagnostics"], diagnostics)

    package = {
        "artifact_id": "АРТ-099",
        "artifact_type": "ПАКЕТ_АНАЛИЗА_ПРОЦЕССА_ПО_СОБЫТИЯМ",
        "schema_version": SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "representation_mode": args.mode,
        "event_log_sha256": specification["event_log"]["sha256"],
        "files": {
            key: {"path": path.name, "sha256": sha256(path)} for key, path in paths.items()
        },
        "interpretation_limits": [
            "A deviation is not automatically an error or a cause.",
            "A rare variant is not automatically noise.",
            "The system log is not assumed to cover the complete real process.",
        ],
        "next_routes": [
            "028 for data remediation",
            "034 for causal hypotheses",
            "080 for synthesis",
            "088 for criteria-based diagnosis",
        ],
    }
    package_path = output / "art-099-analysis-package.json"
    write_json(package_path, package)
    print(json.dumps({"status": "ok", "output_dir": str(output), "package": str(package_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValidationError as exc:
        print(f"VALIDATION_ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
