#!/usr/bin/env python3
"""Validate the structural contract of an ATOM-011 user-jobs JSON package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "blocked_inputs",
    "extracting_candidates",
    "testing_and_mapping",
    "pending_human_approval",
    "validation_required",
    "reentry_required",
    "not_applicable",
    "complete",
    "blocked",
}
ALLOWED_MODES = {"standard", "hypothesis_only", "pb001_disrupt"}
ALLOWED_EVIDENCE = {"confirmed", "supported", "hypothesis", "disputed", "unknown"}
ALLOWED_LEVELS = {"parent", "focus", "subjob"}
ALLOWED_APPROVALS = {
    "approved",
    "approved_with_changes",
    "pending",
    "rejected",
    "not_required",
}
ALLOWED_CHECKS = {"pass", "fail", "unknown", "not_applicable"}
REQUIRED_QUALITY_CHECKS = {
    "solution_disappearance",
    "multiple_alternatives",
    "abstraction_level",
    "performer_separation",
    "context_specificity",
    "result_distinction",
    "evidence_traceability",
}
ALLOWED_NODE_TYPES = {
    "parent_job",
    "focus_job",
    "subjob",
    "related_job",
    "desired_outcome",
}
ALLOWED_RELATION_TYPES = {"serves", "part_of", "precedes", "related_to", "evaluated_by"}
ALLOWED_RETURN_ATOMS = {"008", "009", "010"}
ALLOWED_VALIDATION_ATOMS = {"018", "019", "020", "078", "080"}
ALLOWED_DOWNSTREAM_ATOMS = {
    "012",
    "013",
    "014",
    "015",
    "016",
    "040",
    "041",
    "052",
    "053",
    "056",
    "064",
    "069",
    "070",
}
METRIC_PATTERN = re.compile(
    r"(?:\b\d+(?:[.,]\d+)?\s*(?:%|сек(?:унд)?|мин(?:ут)?|час(?:ов)?|дн(?:ей|я)|руб(?:лей)?|₽|шт\.?|раз(?:а|ов)?)\b|"
    r"\b(?:не\s+более|не\s+менее|минимум|максимум)\s+\d+)",
    re.IGNORECASE,
)


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def is_mapping(value: Any) -> bool:
    return isinstance(value, dict)


def require_mapping(parent: dict[str, Any], key: str, path: str, report: Report) -> dict[str, Any]:
    value = parent.get(key)
    if not is_mapping(value):
        report.error(f"{path}.{key} must be an object")
        return {}
    return value


def require_list(parent: dict[str, Any], key: str, path: str, report: Report) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        report.error(f"{path}.{key} must be an array")
        return []
    return value


def require_text(parent: dict[str, Any], key: str, path: str, report: Report) -> str:
    value = parent.get(key)
    if not isinstance(value, str) or not value.strip():
        report.error(f"{path}.{key} must be a non-empty string")
        return ""
    return value.strip()


def normalize_atom(value: Any) -> str:
    text = str(value).strip()
    return text.zfill(3) if text.isdigit() else text


def validate_artifact_id(value: str, expected: str, path: str, report: Report) -> None:
    if value != expected and not value.startswith(expected + "-") and not value.startswith(expected + "@"): 
        report.error(f"{path} must be {expected} or a versioned identifier starting with {expected}")


def validate_string_list(value: Any, path: str, report: Report, allow_empty: bool = True) -> list[str]:
    if not isinstance(value, list):
        report.error(f"{path} must be an array")
        return []
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            report.error(f"{path}[{index}] must be a non-empty string")
        else:
            result.append(item.strip())
    if not allow_empty and not result:
        report.error(f"{path} must not be empty")
    return result


def validate_performer(value: Any, path: str, report: Report) -> None:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return
    require_text(value, "id", path, report)
    require_text(value, "role", path, report)


def validate_quality_checks(value: Any, path: str, report: Report, strict: bool) -> None:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return
    missing = sorted(REQUIRED_QUALITY_CHECKS - set(value))
    for key in missing:
        report.error(f"{path}.{key} is required")
    for key in REQUIRED_QUALITY_CHECKS & set(value):
        status = value.get(key)
        if status not in ALLOWED_CHECKS:
            report.error(f"{path}.{key} must be one of {sorted(ALLOWED_CHECKS)}")
        elif strict and status != "pass":
            report.error(f"{path}.{key} must be 'pass' for a completed focus job")


def validate_human_approval(value: Any, path: str, report: Report, strict: bool) -> str:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return ""
    status = value.get("status")
    if status not in ALLOWED_APPROVALS:
        report.error(f"{path}.status must be one of {sorted(ALLOWED_APPROVALS)}")
        return ""
    if strict and status not in {"approved", "approved_with_changes"}:
        report.error(f"{path}.status must record human approval for a completed focus job")
    return status


def validate_art_114(
    value: Any, status: str, report: Report
) -> tuple[set[str], set[str], dict[str, str], set[str]]:
    path = "$.art_114"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), set(), {}, set()

    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-114", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "frame_id", path, report)
    require_text(value, "frame_version", path, report)
    jobs = require_list(value, "jobs", path, report)

    job_ids: set[str] = set()
    focus_ids: set[str] = set()
    evidence_by_job: dict[str, str] = {}
    approved_focus_ids: set[str] = set()

    for index, item in enumerate(jobs):
        job_path = f"{path}.jobs[{index}]"
        if not is_mapping(item):
            report.error(f"{job_path} must be an object")
            continue
        job_id = require_text(item, "id", job_path, report)
        if job_id in job_ids:
            report.error(f"duplicate job id: {job_id}")
        if job_id:
            job_ids.add(job_id)

        validate_performer(item.get("performer"), f"{job_path}.performer", report)
        require_text(item, "context_trigger", job_path, report)
        require_text(item, "functional_job", job_path, report)
        require_text(item, "desired_state", job_path, report)

        level = item.get("abstraction_level")
        if level not in ALLOWED_LEVELS:
            report.error(f"{job_path}.abstraction_level must be one of {sorted(ALLOWED_LEVELS)}")
        if level == "focus" and job_id:
            focus_ids.add(job_id)

        evidence_status = item.get("evidence_status")
        if evidence_status not in ALLOWED_EVIDENCE:
            report.error(f"{job_path}.evidence_status must be one of {sorted(ALLOWED_EVIDENCE)}")
        elif job_id:
            evidence_by_job[job_id] = evidence_status

        evidence_refs = validate_string_list(item.get("evidence_refs"), f"{job_path}.evidence_refs", report)
        validate_string_list(item.get("counterevidence_refs"), f"{job_path}.counterevidence_refs", report)
        validate_string_list(item.get("current_alternatives"), f"{job_path}.current_alternatives", report)
        validate_string_list(item.get("boundaries"), f"{job_path}.boundaries", report)
        if not isinstance(item.get("sensitive"), bool):
            report.error(f"{job_path}.sensitive must be a boolean")

        strict = status == "complete" and level == "focus"
        validate_quality_checks(item.get("quality_checks"), f"{job_path}.quality_checks", report, strict)
        approval = validate_human_approval(
            item.get("human_approval"), f"{job_path}.human_approval", report, strict
        )
        if level == "focus" and approval in {"approved", "approved_with_changes"} and job_id:
            approved_focus_ids.add(job_id)

        if evidence_status in {"confirmed", "supported", "disputed"} and not evidence_refs:
            report.error(f"{job_path}.evidence_refs must not be empty for evidence status {evidence_status}")

        if item.get("social_dimension") and not is_mapping(item.get("social_dimension")):
            report.error(f"{job_path}.social_dimension must be an object when present")
        if item.get("emotional_dimension") and not is_mapping(item.get("emotional_dimension")):
            report.error(f"{job_path}.emotional_dimension must be an object when present")

    if status not in {"qualifying", "blocked_inputs", "blocked"} and not jobs:
        report.error(f"{path}.jobs must not be empty for status {status}")
    if status == "complete" and not focus_ids:
        report.error(f"{path} must contain at least one focus job for status complete")

    return job_ids, focus_ids, evidence_by_job, approved_focus_ids


def validate_art_115(value: Any, status: str, job_ids: set[str], report: Report) -> set[str]:
    path = "$.art_115"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set()

    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-115", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    job_registry_id = require_text(value, "job_registry_id", path, report)
    validate_artifact_id(job_registry_id, "АРТ-114", f"{path}.job_registry_id", report)
    nodes = require_list(value, "nodes", path, report)
    relationships = require_list(value, "relationships", path, report)
    focus_job_ids = set(validate_string_list(value.get("focus_job_ids"), f"{path}.focus_job_ids", report))
    require_list(value, "alternative_hierarchies", path, report)
    validate_human_approval(
        value.get("human_focus_approval"),
        f"{path}.human_focus_approval",
        report,
        strict=status == "complete",
    )

    unknown_focus = focus_job_ids - job_ids
    for job_id in sorted(unknown_focus):
        report.error(f"{path}.focus_job_ids references unknown ART-114 job: {job_id}")

    node_ids: set[str] = set()
    for index, item in enumerate(nodes):
        node_path = f"{path}.nodes[{index}]"
        if not is_mapping(item):
            report.error(f"{node_path} must be an object")
            continue
        node_id = require_text(item, "id", node_path, report)
        if node_id in node_ids:
            report.error(f"duplicate hierarchy node id: {node_id}")
        if node_id:
            node_ids.add(node_id)
        node_type = item.get("type")
        if node_type not in ALLOWED_NODE_TYPES:
            report.error(f"{node_path}.type must be one of {sorted(ALLOWED_NODE_TYPES)}")
        label = require_text(item, "label", node_path, report)
        require_text(item, "performer_id", node_path, report)
        require_text(item, "context_ref", node_path, report)
        evidence_status = item.get("evidence_status")
        if evidence_status not in ALLOWED_EVIDENCE:
            report.error(f"{node_path}.evidence_status must be one of {sorted(ALLOWED_EVIDENCE)}")
        validate_string_list(item.get("evidence_refs"), f"{node_path}.evidence_refs", report)
        if node_type == "desired_outcome" and METRIC_PATTERN.search(label):
            report.warn(f"{node_path}.label may contain a metric/target that belongs to ATOM-013")

    for index, item in enumerate(relationships):
        rel_path = f"{path}.relationships[{index}]"
        if not is_mapping(item):
            report.error(f"{rel_path} must be an object")
            continue
        source = require_text(item, "from", rel_path, report)
        target = require_text(item, "to", rel_path, report)
        rel_type = item.get("type")
        if rel_type not in ALLOWED_RELATION_TYPES:
            report.error(f"{rel_path}.type must be one of {sorted(ALLOWED_RELATION_TYPES)}")
        if source and source not in node_ids:
            report.error(f"{rel_path}.from references unknown node: {source}")
        if target and target not in node_ids:
            report.error(f"{rel_path}.to references unknown node: {target}")
        evidence_status = item.get("evidence_status")
        if evidence_status not in ALLOWED_EVIDENCE:
            report.error(f"{rel_path}.evidence_status must be one of {sorted(ALLOWED_EVIDENCE)}")
        validate_string_list(item.get("evidence_refs"), f"{rel_path}.evidence_refs", report)

    if status == "complete" and not nodes:
        report.error(f"{path}.nodes must not be empty for status complete")
    if status == "complete" and not focus_job_ids:
        report.error(f"{path}.focus_job_ids must not be empty for status complete")
    return focus_job_ids


def validate_boundaries(value: Any, path: str, report: Report, strict: bool) -> None:
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return
    for key in ("solutions_not_designed", "metrics_not_defined", "constraints_not_formulated"):
        if value.get(key) is not True:
            message = f"{path}.{key} must be true"
            if strict:
                report.error(message)
            else:
                report.warn(message)


def validate_art_116(
    value: Any,
    status: str,
    job_ids: set[str],
    focus_ids: set[str],
    report: Report,
) -> tuple[set[str], str]:
    path = "$.art_116"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), ""

    artifact_id = require_text(value, "artifact_id", path, report)
    validate_artifact_id(artifact_id, "АРТ-116", f"{path}.artifact_id", report)
    require_text(value, "version", path, report)
    require_text(value, "date", path, report)

    frame = require_mapping(value, "frame", path, report)
    require_text(frame, "id", f"{path}.frame", report)
    require_text(frame, "version", f"{path}.frame", report)
    if not isinstance(frame.get("approved"), bool):
        report.error(f"{path}.frame.approved must be a boolean")

    performers = require_list(value, "performers", path, report)
    for index, performer in enumerate(performers):
        validate_performer(performer, f"{path}.performers[{index}]", report)

    approved_focus_ids = set(
        validate_string_list(value.get("approved_focus_job_ids"), f"{path}.approved_focus_job_ids", report)
    )
    for job_id in sorted(approved_focus_ids - job_ids):
        report.error(f"{path}.approved_focus_job_ids references unknown ART-114 job: {job_id}")
    for job_id in sorted(approved_focus_ids - focus_ids):
        report.error(f"{path}.approved_focus_job_ids references a non-focus job: {job_id}")

    job_registry_id = require_text(value, "job_registry_id", path, report)
    validate_artifact_id(job_registry_id, "АРТ-114", f"{path}.job_registry_id", report)
    hierarchy_id = require_text(value, "job_hierarchy_id", path, report)
    validate_artifact_id(hierarchy_id, "АРТ-115", f"{path}.job_hierarchy_id", report)

    require_list(value, "approved_jobs", path, report)
    outcomes = require_list(value, "qualitative_outcomes", path, report)
    for index, outcome in enumerate(outcomes):
        text = outcome if isinstance(outcome, str) else outcome.get("statement") if is_mapping(outcome) else ""
        if isinstance(text, str) and METRIC_PATTERN.search(text):
            report.warn(f"{path}.qualitative_outcomes[{index}] may contain a metric/target for ATOM-013")
    require_list(value, "current_alternatives", path, report)
    require_mapping(value, "evidence_summary", path, report)
    require_list(value, "contradictions", path, report)
    require_list(value, "unknowns", path, report)
    require_list(value, "validation_questions", path, report)

    checkpoint = require_mapping(value, "human_checkpoint", path, report)
    decision = checkpoint.get("decision")
    if decision not in ALLOWED_APPROVALS:
        report.error(f"{path}.human_checkpoint.decision must be one of {sorted(ALLOWED_APPROVALS)}")
        decision = ""
    if status == "complete":
        for key in ("approver_role", "date", "rationale"):
            require_text(checkpoint, key, f"{path}.human_checkpoint", report)
        if decision not in {"approved", "approved_with_changes"}:
            report.error(f"{path}.human_checkpoint.decision must record approval for status complete")

    require_mapping(value, "routing", path, report)
    validate_boundaries(
        value.get("explicit_boundaries"),
        f"{path}.explicit_boundaries",
        report,
        strict=status == "complete",
    )

    if status == "complete" and not performers:
        report.error(f"{path}.performers must not be empty for status complete")
    if status == "complete" and not approved_focus_ids:
        report.error(f"{path}.approved_focus_job_ids must not be empty for status complete")
    return approved_focus_ids, decision


def validate_atom_list(
    value: Any, path: str, allowed: set[str], report: Report
) -> set[str]:
    if not isinstance(value, list):
        report.error(f"{path} must be an array")
        return set()
    result: set[str] = set()
    for index, item in enumerate(value):
        atom = normalize_atom(item)
        if atom not in allowed:
            report.error(f"{path}[{index}] must be one of {sorted(allowed)}")
        else:
            result.add(atom)
    return result


def validate_routing(value: Any, status: str, report: Report) -> tuple[set[str], set[str], set[str]]:
    path = "$.routing"
    if not is_mapping(value):
        report.error(f"{path} must be an object")
        return set(), set(), set()
    returns = validate_atom_list(value.get("return_to"), f"{path}.return_to", ALLOWED_RETURN_ATOMS, report)
    validation = validate_atom_list(
        value.get("validation_atoms"), f"{path}.validation_atoms", ALLOWED_VALIDATION_ATOMS, report
    )
    downstream = validate_atom_list(
        value.get("downstream_atoms"), f"{path}.downstream_atoms", ALLOWED_DOWNSTREAM_ATOMS, report
    )
    if status == "reentry_required" and "010" not in returns:
        report.error(f"{path}.return_to must include 010 for status reentry_required")
    if status == "validation_required" and not validation:
        report.error(f"{path}.validation_atoms must not be empty for status validation_required")
    if status == "complete" and returns:
        report.error(f"{path}.return_to must be empty for status complete")
    return returns, validation, downstream


def validate_package(data: Any) -> Report:
    report = Report()
    if not is_mapping(data):
        report.error("$ must be an object")
        return report

    atom_id = normalize_atom(data.get("atom_id"))
    if atom_id != "011":
        report.error("$.atom_id must be '011'")
    atom_version = data.get("atom_version")
    if str(atom_version).strip() != "0.2":
        report.error("$.atom_version must be '0.2'")

    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"$.status must be one of {sorted(ALLOWED_STATUSES)}")
        status = ""
    mode = data.get("mode")
    if mode not in ALLOWED_MODES:
        report.error(f"$.mode must be one of {sorted(ALLOWED_MODES)}")

    context = require_mapping(data, "execution_context", "$", report)
    if status == "complete":
        require_text(context, "purpose", "$.execution_context", report)
        require_text(context, "owner", "$.execution_context", report)
    require_list(context, "input_artifacts", "$.execution_context", report)
    require_list(context, "evidence_sources", "$.execution_context", report)

    if status == "not_applicable":
        require_text(data, "not_applicable_reason", "$", report)
        _, _, downstream_atoms = validate_routing(data.get("routing"), status, report)
        if not downstream_atoms:
            report.warn("$.routing.downstream_atoms is empty for status not_applicable")
        return report

    job_ids, focus_ids, evidence_by_job, approved_in_114 = validate_art_114(
        data.get("art_114"), status, report
    )
    focus_in_115 = validate_art_115(data.get("art_115"), status, job_ids, report)
    approved_in_116, checkpoint_decision = validate_art_116(
        data.get("art_116"), status, job_ids, focus_ids, report
    )
    _, validation_atoms, downstream_atoms = validate_routing(data.get("routing"), status, report)

    if focus_in_115 - focus_ids:
        for job_id in sorted(focus_in_115 - focus_ids):
            report.error(f"ART-115 marks {job_id} as focus, but ART-114 does not")
    if approved_in_116 - approved_in_114:
        for job_id in sorted(approved_in_116 - approved_in_114):
            report.error(f"ART-116 approves {job_id}, but ART-114 lacks matching human approval")

    if status == "complete":
        for job_id in sorted(approved_in_116):
            evidence_status = evidence_by_job.get(job_id)
            if evidence_status not in {"confirmed", "supported"}:
                report.error(
                    f"completed focus job {job_id} must be confirmed or supported, not {evidence_status!r}"
                )
        if checkpoint_decision not in {"approved", "approved_with_changes"}:
            report.error("status complete requires an approved human checkpoint")
        if not downstream_atoms:
            report.warn("$.routing.downstream_atoms is empty for a completed package")
    if status == "validation_required" and not validation_atoms:
        report.error("status validation_required requires at least one validation atom")
    if mode == "hypothesis_only" and status == "complete":
        report.warn("hypothesis_only mode is unusual with status complete; verify evidence and human decision")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path, help="Path to the ATOM-011 JSON package")
    args = parser.parse_args()

    try:
        data = json.loads(args.json_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.json_file}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}", file=sys.stderr)
        return 2

    report = validate_package(data)
    for message in report.errors:
        print(f"ERROR: {message}")
    for message in report.warnings:
        print(f"WARNING: {message}")

    if report.errors:
        print(f"FAIL: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"PASS: 0 errors, {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
