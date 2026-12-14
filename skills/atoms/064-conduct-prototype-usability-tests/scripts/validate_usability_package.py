#!/usr/bin/env python3
"""Validate the structural and epistemic contract of ATOM-064 artifacts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


OUTCOMES = {"full_success", "partial_success", "failure", "not_performed"}
LEADING_CUE = re.compile(
    r"\b(нажм(?:ите|и)|кликн(?:ите|и)|перейд(?:ите|и)|"
    r"открой(?:те|и)\s+(?:вкладку|раздел|меню)|выбер(?:ите|и)\s+(?:пункт|кнопку))\b",
    re.IGNORECASE,
)


def require_dict(
    parent: dict[str, Any], key: str, path: str, errors: list[str]
) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        errors.append(f"{path}.{key}: required object")
        return {}
    return value


def require_list(
    parent: dict[str, Any], key: str, path: str, errors: list[str]
) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list) or not value:
        errors.append(f"{path}.{key}: required non-empty array")
        return []
    return value


def require_fields(
    obj: dict[str, Any], fields: set[str], path: str, errors: list[str]
) -> None:
    for field in sorted(fields):
        value = obj.get(field)
        if value is None or value == "" or value == [] or value == {}:
            errors.append(f"{path}.{field}: required")


def approval_valid(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and bool(value.get("approved_by"))
        and bool(value.get("approved_at"))
        and value.get("approved", True) is not False
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("json_path", type=Path)
    args = parser.parse_args()

    try:
        package = json.loads(args.json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 1
    if not isinstance(package, dict):
        print(json.dumps({"errors": ["root: required object"]}, ensure_ascii=False, indent=2))
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    art202 = require_dict(package, "art_202", "root", errors)
    art203 = require_dict(package, "art_203", "root", errors)
    art204 = require_dict(package, "art_204", "root", errors)
    art205 = require_dict(package, "art_205", "root", errors)

    require_fields(
        art202,
        {
            "id",
            "version",
            "prototype_version",
            "decision_question",
            "goal_type",
            "mode",
            "target_segments",
            "tasks",
            "sampling_plan",
            "objective_metrics",
            "subjective_metrics",
            "consent_and_data",
            "severity_rubric",
            "pilot",
            "human_approval",
        },
        "art_202",
        errors,
    )
    if art202 and not approval_valid(art202.get("human_approval")):
        errors.append("art_202.human_approval: approved_by and approved_at are required")

    tasks = art202.get("tasks", [])
    if not isinstance(tasks, list) or not tasks:
        errors.append("art_202.tasks: required non-empty array")
        tasks = []
    task_ids: set[str] = set()
    for index, task in enumerate(tasks):
        path = f"art_202.tasks[{index}]"
        if not isinstance(task, dict):
            errors.append(f"{path}: required object")
            continue
        require_fields(
            task,
            {
                "task_id",
                "user_goal",
                "initial_state",
                "full_success",
                "partial_success",
                "critical_error",
                "help_rule",
                "stop_rule",
            },
            path,
            errors,
        )
        task_id = str(task.get("task_id", ""))
        if task_id in task_ids:
            errors.append(f"{path}.task_id: duplicate {task_id!r}")
        task_ids.add(task_id)
        if LEADING_CUE.search(str(task.get("user_goal", ""))):
            warnings.append(f"{path}.user_goal: possible interface-route cue")

    require_fields(
        art203,
        {"id", "protocol_version", "prototype_version", "sessions"},
        "art_203",
        errors,
    )
    sessions = art203.get("sessions", [])
    if not isinstance(sessions, list) or not sessions:
        errors.append("art_203.sessions: required non-empty array")
        sessions = []

    evidence_ids: set[str] = set()
    for index, session in enumerate(sessions):
        path = f"art_203.sessions[{index}]"
        if not isinstance(session, dict):
            errors.append(f"{path}: required object")
            continue
        require_fields(
            session,
            {
                "session_id",
                "participant_id",
                "participant_type",
                "segment",
                "protocol_version",
                "prototype_version",
                "task_id",
                "outcome",
                "consent_status",
                "evidence_ids",
                "human_verified",
            },
            path,
            errors,
        )
        if str(session.get("participant_type", "")).lower() != "real":
            errors.append(f"{path}.participant_type: must be real")
        if str(session.get("consent_status", "")).lower() != "valid":
            errors.append(f"{path}.consent_status: must be valid")
        if session.get("outcome") not in OUTCOMES:
            errors.append(f"{path}.outcome: unsupported value")
        if session.get("task_id") not in task_ids:
            errors.append(f"{path}.task_id: not defined in art_202")
        if session.get("prototype_version") != art202.get("prototype_version"):
            errors.append(f"{path}.prototype_version: differs from art_202")
        if session.get("protocol_version") != art202.get("version"):
            errors.append(f"{path}.protocol_version: differs from art_202.version")
        if session.get("human_verified") is not True:
            warnings.append(f"{path}.human_verified: evidence remains unverified")
        refs = session.get("evidence_ids")
        if not isinstance(refs, list) or not refs:
            errors.append(f"{path}.evidence_ids: required non-empty array")
        else:
            evidence_ids.update(str(item) for item in refs if item)

    require_fields(
        art204,
        {"id", "prototype_version"},
        "art_204",
        errors,
    )
    problems = art204.get("problems")
    if not isinstance(problems, list):
        errors.append("art_204.problems: required array; an empty array is allowed")
        problems = []
    problem_ids: set[str] = set()
    for index, problem in enumerate(problems):
        path = f"art_204.problems[{index}]"
        if not isinstance(problem, dict):
            errors.append(f"{path}: required object")
            continue
        require_fields(
            problem,
            {
                "problem_id",
                "evidence_refs",
                "observed_behavior",
                "interpretation_hypothesis",
                "consequence",
                "recovery",
                "affected_count",
                "denominator",
                "severity_category",
                "severity_rationale",
                "human_approval",
                "status",
            },
            path,
            errors,
        )
        problem_id = str(problem.get("problem_id", ""))
        if problem_id in problem_ids:
            errors.append(f"{path}.problem_id: duplicate {problem_id!r}")
        problem_ids.add(problem_id)
        refs = problem.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            errors.append(f"{path}.evidence_refs: required non-empty array")
        else:
            unknown = sorted(str(ref) for ref in refs if str(ref) not in evidence_ids)
            if unknown:
                errors.append(f"{path}.evidence_refs: unknown evidence {unknown}")
        if str(problem.get("observed_behavior", "")).strip() == str(
            problem.get("interpretation_hypothesis", "")
        ).strip():
            warnings.append(f"{path}: observation and interpretation are identical")
        if not approval_valid(problem.get("human_approval")):
            errors.append(f"{path}.human_approval: severity requires human approval")
        try:
            affected = int(problem.get("affected_count"))
            denominator = int(problem.get("denominator"))
            if affected < 0 or denominator <= 0 or affected > denominator:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(
                f"{path}: affected_count and denominator must satisfy 0 <= affected <= denominator"
            )

    require_fields(
        art205,
        {
            "id",
            "prototype_version",
            "art_202_ref",
            "art_203_ref",
            "art_204_ref",
            "participant_summary",
            "objective_results",
            "subjective_results",
            "limitations",
            "routes",
            "boundary_statements",
            "human_approval",
        },
        "art_205",
        errors,
    )
    if art205 and not approval_valid(art205.get("human_approval")):
        errors.append("art_205.human_approval: approved_by and approved_at are required")

    for artifact_name, artifact in (("art_203", art203), ("art_204", art204), ("art_205", art205)):
        if artifact and artifact.get("prototype_version") != art202.get("prototype_version"):
            errors.append(f"{artifact_name}.prototype_version: differs from art_202")

    boundaries = art205.get("boundary_statements")
    if not isinstance(boundaries, dict):
        errors.append("art_205.boundary_statements: required object")
    else:
        for claim in (
            "causal_claim",
            "population_frequency_claim",
            "scaling_readiness_claim",
        ):
            if boundaries.get(claim) is not False:
                errors.append(f"art_205.boundary_statements.{claim}: must be false")

    result = {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "tasks": len(tasks),
            "session_task_records": len(sessions),
            "evidence_ids": len(evidence_ids),
            "problems": len(problems),
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
