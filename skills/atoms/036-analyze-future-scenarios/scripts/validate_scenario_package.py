#!/usr/bin/env python3
"""Validate a machine-readable ATOM-036 scenario-analysis package."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Any


EXECUTION_STATUSES = {
    "qualifying",
    "building",
    "checking",
    "simulating",
    "draft_pending_human_validation",
    "complete",
    "blocked",
}
MODES = {"qualitative_hybrid", "model_supported"}
DESCRIPTOR_TYPES = {"predetermined", "critical_uncertainty", "context_driver"}
PROBABILITY_STATUSES = {"not_assigned", "externally_modeled"}
CONSISTENCY_STATUSES = {"passed", "failed", "conditional", "pending_human_validation"}
ROBUSTNESS_STATUSES = {"robust", "scenario_dependent", "fragile", "not_assessed"}
PLAYBOOK_ROUTES = {
    ("PB-001", "PB1-N034"): {
        "handoff_node": "PB1-N036",
        "handoff_atom": "080",
        "handoff_stream": "EVIDENCE_STREAM",
    },
    ("PB-002", "PB2-N025"): {
        "handoff_node": "PB2-N026",
        "handoff_atom": "080",
        "handoff_stream": "SCENARIOS",
    },
}


def nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_strings(obj: dict[str, Any], fields: tuple[str, ...], prefix: str, errors: list[str]) -> None:
    for field in fields:
        if not nonempty_string(obj.get(field)):
            errors.append(f"{prefix}.{field} must be a non-empty string")


def require_lists(obj: dict[str, Any], fields: tuple[str, ...], prefix: str, errors: list[str]) -> None:
    for field in fields:
        if not isinstance(obj.get(field), list):
            errors.append(f"{prefix}.{field} must be a list")


def validate_package(package: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if package.get("atom") != "036":
        errors.append("atom must equal '036'")
    if not nonempty_string(package.get("schema_version")):
        errors.append("schema_version must be a non-empty string")
    status = package.get("execution_status")
    if status not in EXECUTION_STATUSES:
        errors.append(f"execution_status must be one of {sorted(EXECUTION_STATUSES)}")
    mode = package.get("mode")
    if mode not in MODES:
        errors.append(f"mode must be one of {sorted(MODES)}")

    workflow_context = package.get("workflow_context")
    if workflow_context is not None:
        if not isinstance(workflow_context, dict):
            errors.append("workflow_context must be an object or null")
        else:
            require_strings(
                workflow_context,
                (
                    "playbook_id",
                    "node_id",
                    "activation_ref",
                    "task_ref",
                    "handoff_node",
                    "handoff_atom",
                    "handoff_stream",
                ),
                "workflow_context",
                errors,
            )
            if workflow_context.get("kind") != "playbook":
                errors.append("workflow_context.kind must equal 'playbook'")
            task_ref = workflow_context.get("task_ref", "")
            if nonempty_string(task_ref) and not any(marker in task_ref for marker in ("АРТ-001", "ART-001")):
                errors.append("workflow_context.task_ref must reference ART-001/АРТ-001")
            route_key = (workflow_context.get("playbook_id"), workflow_context.get("node_id"))
            expected_route = PLAYBOOK_ROUTES.get(route_key)
            if expected_route is None:
                errors.append(
                    "workflow_context playbook/node must be one of: "
                    + ", ".join(f"{playbook}/{node}" for playbook, node in sorted(PLAYBOOK_ROUTES))
                )
            else:
                for field, expected_value in expected_route.items():
                    if workflow_context.get(field) != expected_value:
                        errors.append(
                            f"workflow_context.{field} must equal '{expected_value}' "
                            f"for {route_key[0]}/{route_key[1]}"
                        )
                if route_key == ("PB-002", "PB2-N025") and "SCENARIOS" not in workflow_context.get(
                    "activation_ref", ""
                ):
                    errors.append("PB-002 workflow_context.activation_ref must record the SCENARIOS gate")
                if route_key == ("PB-001", "PB1-N034") and "PB1-N017" not in workflow_context.get(
                    "activation_ref", ""
                ):
                    errors.append("PB-001 workflow_context.activation_ref must reference PB1-N017")

    analysis = package.get("analysis")
    if not isinstance(analysis, dict):
        errors.append("analysis must be an object")
    else:
        require_strings(
            analysis,
            (
                "analysis_id",
                "version",
                "focus_question",
                "question_type",
                "result_user",
                "baseline_date",
                "horizon",
                "boundary",
                "method",
            ),
            "analysis",
            errors,
        )
        if analysis.get("question_type") != "exploratory":
            errors.append("analysis.question_type must equal 'exploratory' for ATOM-036")
        if not nonempty_string(analysis.get("task_ref")):
            if status == "complete":
                errors.append("complete package must have analysis.task_ref referencing ART-001/АРТ-001")
            else:
                warnings.append("analysis.task_ref is missing; record the ART-001/АРТ-001 reference before complete")
        elif not any(marker in analysis["task_ref"] for marker in ("АРТ-001", "ART-001")):
            errors.append("analysis.task_ref must reference ART-001/АРТ-001")
        if not isinstance(analysis.get("evidence_basis"), list):
            errors.append("analysis.evidence_basis must be a list")
        elif not analysis["evidence_basis"]:
            warnings.append("analysis.evidence_basis is empty")

    registry = package.get("registry")
    descriptor_ids: set[str] = set()
    state_ids_by_descriptor: dict[str, set[str]] = {}
    scenario_ids: set[str] = set()
    scenario_vectors: dict[tuple[tuple[str, str], ...], tuple[str, tuple[str, ...]]] = {}
    scenarios: list[dict[str, Any]] = []

    if not isinstance(registry, dict):
        errors.append("registry must be an object")
    else:
        dependencies_reviewed = registry.get("dependencies_reviewed")
        if not isinstance(dependencies_reviewed, bool):
            errors.append("registry.dependencies_reviewed must be boolean")
        elif status == "complete" and not dependencies_reviewed:
            errors.append("complete package must have registry.dependencies_reviewed = true")
        elif not dependencies_reviewed:
            warnings.append("registry dependencies have not been reviewed")
        if not isinstance(registry.get("dependencies"), list):
            errors.append("registry.dependencies must be a list")

        descriptors = registry.get("descriptors")
        if not isinstance(descriptors, list):
            errors.append("registry.descriptors must be a list")
            descriptors = []
        if not descriptors:
            errors.append("registry.descriptors must contain at least one descriptor")

        for index, descriptor in enumerate(descriptors):
            prefix = f"registry.descriptors[{index}]"
            if not isinstance(descriptor, dict):
                errors.append(f"{prefix} must be an object")
                continue
            require_strings(descriptor, ("id", "name", "definition"), prefix, errors)
            descriptor_id = descriptor.get("id")
            if nonempty_string(descriptor_id):
                if descriptor_id in descriptor_ids:
                    errors.append(f"duplicate descriptor id: {descriptor_id}")
                descriptor_ids.add(descriptor_id)
            if descriptor.get("type") not in DESCRIPTOR_TYPES:
                errors.append(f"{prefix}.type must be one of {sorted(DESCRIPTOR_TYPES)}")
            states = descriptor.get("states")
            if not isinstance(states, list) or not states:
                errors.append(f"{prefix}.states must contain at least one state")
                states = []
            elif descriptor.get("type") == "critical_uncertainty" and len(states) < 2:
                errors.append(f"{prefix}.states must contain at least two states for a critical uncertainty")
            local_state_ids: set[str] = set()
            for state_index, state in enumerate(states):
                state_prefix = f"{prefix}.states[{state_index}]"
                if not isinstance(state, dict):
                    errors.append(f"{state_prefix} must be an object")
                    continue
                require_strings(state, ("id", "label", "definition"), state_prefix, errors)
                state_id = state.get("id")
                if nonempty_string(state_id):
                    if state_id in local_state_ids:
                        errors.append(f"duplicate state id in {descriptor_id}: {state_id}")
                    local_state_ids.add(state_id)
                if not isinstance(state.get("basis"), list) or not state.get("basis"):
                    warnings.append(f"{state_prefix}.basis is empty or missing")
            if nonempty_string(descriptor_id):
                state_ids_by_descriptor[descriptor_id] = local_state_ids

        raw_scenarios = registry.get("scenarios")
        if not isinstance(raw_scenarios, list):
            errors.append("registry.scenarios must be a list")
            raw_scenarios = []
        scenarios = [item for item in raw_scenarios if isinstance(item, dict)]
        if len(scenarios) != len(raw_scenarios):
            errors.append("every registry.scenarios item must be an object")
        if status == "complete" and len(scenarios) < 2:
            errors.append("complete package must contain at least two scenarios")
        elif len(scenarios) < 2:
            warnings.append("scenario set contains fewer than two scenarios")

        for index, scenario in enumerate(scenarios):
            prefix = f"registry.scenarios[{index}]"
            require_strings(
                scenario,
                ("id", "name", "summary", "distinctiveness", "covered_uncertainty_area", "approval_status"),
                prefix,
                errors,
            )
            scenario_id = scenario.get("id")
            if nonempty_string(scenario_id):
                if scenario_id in scenario_ids:
                    errors.append(f"duplicate scenario id: {scenario_id}")
                scenario_ids.add(scenario_id)

            vector = scenario.get("state_vector")
            if not isinstance(vector, dict):
                errors.append(f"{prefix}.state_vector must be an object")
                vector = {}
            missing = descriptor_ids - set(vector)
            extra = set(vector) - descriptor_ids
            if missing:
                errors.append(f"{prefix}.state_vector misses descriptors: {sorted(missing)}")
            if extra:
                errors.append(f"{prefix}.state_vector has unknown descriptors: {sorted(extra)}")
            for descriptor_id, state_id in vector.items():
                if descriptor_id in state_ids_by_descriptor and state_id not in state_ids_by_descriptor[descriptor_id]:
                    errors.append(f"{prefix}.state_vector references unknown state: {descriptor_id}:{state_id}")
            if vector:
                vector_key = tuple(sorted((str(key), str(value)) for key, value in vector.items()))
                path_key = tuple(str(item) for item in scenario.get("path", []))
                if vector_key in scenario_vectors:
                    prior_id, prior_path = scenario_vectors[vector_key]
                    if path_key and path_key == prior_path:
                        errors.append(
                            f"scenarios {prior_id} and {scenario_id} have identical state vectors and paths"
                        )
                    else:
                        warnings.append(
                            f"scenarios {prior_id} and {scenario_id} have identical state vectors; verify path-level distinctiveness"
                        )
                elif nonempty_string(scenario_id):
                    scenario_vectors[vector_key] = (scenario_id, path_key)

            require_lists(
                scenario,
                (
                    "path",
                    "key_assumptions",
                    "plausibility_basis",
                    "excluded_possibilities",
                    "early_signals",
                    "falsifying_signals",
                ),
                prefix,
                errors,
            )
            for required_nonempty in ("path", "plausibility_basis"):
                if isinstance(scenario.get(required_nonempty), list) and not scenario[required_nonempty]:
                    errors.append(f"{prefix}.{required_nonempty} must not be empty")
            if not scenario.get("early_signals") and not scenario.get("falsifying_signals"):
                warnings.append(f"{prefix} has no early or falsifying signals")

            consistency = scenario.get("consistency_check")
            if not isinstance(consistency, dict):
                errors.append(f"{prefix}.consistency_check must be an object")
            elif consistency.get("status") not in CONSISTENCY_STATUSES:
                errors.append(
                    f"{prefix}.consistency_check.status must be one of {sorted(CONSISTENCY_STATUSES)}"
                )

            probability = scenario.get("probability")
            if not isinstance(probability, dict):
                errors.append(f"{prefix}.probability must be an object")
            else:
                probability_status = probability.get("status")
                if probability_status not in PROBABILITY_STATUSES:
                    errors.append(f"{prefix}.probability.status must be one of {sorted(PROBABILITY_STATUSES)}")
                if probability_status == "not_assigned" and "value" in probability:
                    errors.append(f"{prefix}.probability.value is forbidden when status is not_assigned")
                if probability_status == "externally_modeled":
                    if not nonempty_string(probability.get("model_ref")):
                        errors.append(f"{prefix}.probability.model_ref is required for externally_modeled")
                    elif not any(
                        marker in probability["model_ref"] for marker in ("031", "АРТ-024", "ART-024")
                    ):
                        errors.append(
                            f"{prefix}.probability.model_ref must trace to atom 031 or ART-024/АРТ-024"
                        )
                    if "value" in probability:
                        value = probability.get("value")
                        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
                            errors.append(f"{prefix}.probability.value must be a number from 0 to 1")

    consequence_matrix = package.get("consequence_matrix")
    rows: list[dict[str, Any]] = []
    if not isinstance(consequence_matrix, dict):
        errors.append("consequence_matrix must be an object")
    else:
        if not isinstance(consequence_matrix.get("criteria_locked_before_results"), bool):
            errors.append("consequence_matrix.criteria_locked_before_results must be boolean")
        elif not consequence_matrix["criteria_locked_before_results"]:
            warnings.append("consequence criteria were not locked before results")
        raw_rows = consequence_matrix.get("rows")
        if not isinstance(raw_rows, list):
            errors.append("consequence_matrix.rows must be a list")
            raw_rows = []
        rows = [item for item in raw_rows if isinstance(item, dict)]
        if len(rows) != len(raw_rows):
            errors.append("every consequence_matrix.rows item must be an object")
        criteria_by_option_scenario: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        for index, row in enumerate(rows):
            prefix = f"consequence_matrix.rows[{index}]"
            require_strings(
                row,
                ("scenario_id", "option_id", "criterion", "horizon", "result_type", "source_type", "robustness"),
                prefix,
                errors,
            )
            scenario_id = row.get("scenario_id")
            if nonempty_string(scenario_id) and scenario_id not in scenario_ids:
                errors.append(f"{prefix}.scenario_id references unknown scenario: {scenario_id}")
            if row.get("robustness") not in ROBUSTNESS_STATUSES:
                errors.append(f"{prefix}.robustness must be one of {sorted(ROBUSTNESS_STATUSES)}")
            if "value" not in row:
                errors.append(f"{prefix}.value is required")
            if all(nonempty_string(row.get(field)) for field in ("option_id", "scenario_id", "criterion")):
                criteria_by_option_scenario[row["option_id"]][row["scenario_id"]].add(row["criterion"])

        for option_id, scenario_criteria in criteria_by_option_scenario.items():
            if scenario_ids - set(scenario_criteria):
                errors.append(
                    f"option {option_id} has no consequence rows for scenarios: {sorted(scenario_ids - set(scenario_criteria))}"
                )
            criterion_sets = {tuple(sorted(criteria)) for criteria in scenario_criteria.values()}
            if len(criterion_sets) > 1:
                errors.append(f"option {option_id} uses different criteria across scenarios")

    experiment = package.get("experiment_specification")
    if mode == "model_supported":
        if not isinstance(experiment, dict):
            errors.append("experiment_specification must be an object in model_supported mode")
        else:
            require_strings(
                experiment,
                (
                    "experiment_id",
                    "version",
                    "horizon",
                    "replication_policy",
                    "random_seed_policy",
                    "failure_handling",
                    "stop_criteria",
                    "environment",
                ),
                "experiment_specification",
                errors,
            )
            model_ref = experiment.get("model_ref")
            if not isinstance(model_ref, dict):
                errors.append("experiment_specification.model_ref must be an object")
            else:
                require_strings(model_ref, ("id", "version"), "experiment_specification.model_ref", errors)
            if not isinstance(experiment.get("outputs"), list) or not experiment.get("outputs"):
                errors.append("experiment_specification.outputs must be a non-empty list")
            runs = experiment.get("scenario_runs")
            if not isinstance(runs, list):
                errors.append("experiment_specification.scenario_runs must be a list")
                runs = []
            covered_scenarios: set[str] = set()
            for index, run in enumerate(runs):
                prefix = f"experiment_specification.scenario_runs[{index}]"
                if not isinstance(run, dict):
                    errors.append(f"{prefix} must be an object")
                    continue
                scenario_id = run.get("scenario_id")
                if scenario_id not in scenario_ids:
                    errors.append(f"{prefix}.scenario_id references unknown scenario: {scenario_id}")
                else:
                    covered_scenarios.add(scenario_id)
                if not isinstance(run.get("joint_configuration"), dict) or not run.get("joint_configuration"):
                    errors.append(f"{prefix}.joint_configuration must be a non-empty object")
            if scenario_ids - covered_scenarios:
                errors.append(
                    "experiment_specification misses scenario runs for: "
                    f"{sorted(scenario_ids - covered_scenarios)}"
                )
    elif experiment not in (None, {}):
        warnings.append("experiment_specification is present outside model_supported mode")

    summary = package.get("package")
    if not isinstance(summary, dict):
        errors.append("package must be an object")
    else:
        require_lists(
            summary,
            (
                "stable_findings",
                "scenario_dependent_findings",
                "limitations",
                "uncovered_uncertainties",
                "human_decisions",
                "next_routes",
            ),
            "package",
            errors,
        )
        if status == "complete" and not summary.get("human_decisions"):
            errors.append("complete package must record human_decisions")
        if not summary.get("next_routes"):
            warnings.append("package.next_routes is empty")

    if isinstance(workflow_context, dict) and isinstance(analysis, dict):
        workflow_task_ref = workflow_context.get("task_ref")
        analysis_task_ref = analysis.get("task_ref")
        if nonempty_string(workflow_task_ref) and nonempty_string(analysis_task_ref):
            if workflow_task_ref != analysis_task_ref:
                errors.append("workflow_context.task_ref must equal analysis.task_ref")

    if status == "complete":
        pending = [scenario.get("id") for scenario in scenarios if scenario.get("approval_status") != "approved"]
        if pending:
            errors.append(f"complete package has unapproved scenarios: {pending}")
        failed = [
            scenario.get("id")
            for scenario in scenarios
            if isinstance(scenario.get("consistency_check"), dict)
            and scenario["consistency_check"].get("status") != "passed"
        ]
        if failed:
            errors.append(f"complete package has scenarios without passed consistency check: {failed}")
        if not rows:
            errors.append("complete package must contain consequence rows")

    return errors, warnings


def self_test() -> int:
    valid: dict[str, Any] = {
        "schema_version": "1.0",
        "atom": "036",
        "execution_status": "complete",
        "mode": "qualitative_hybrid",
        "analysis": {
            "analysis_id": "SCN-TEST",
            "version": "1.0",
            "task_ref": "АРТ-001:SCN-TEST:v1",
            "focus_question": "Что может произойти?",
            "question_type": "exploratory",
            "result_user": "Владелец решения",
            "baseline_date": "2026-08-21",
            "horizon": "2030",
            "boundary": "Тестовая граница",
            "method": "two_uncertainties",
            "evidence_basis": [{"type": "source", "ref": "SRC-1"}],
        },
        "registry": {
            "dependencies_reviewed": True,
            "dependencies": [],
            "descriptors": [
                {
                    "id": "D1",
                    "name": "Режим",
                    "type": "critical_uncertainty",
                    "definition": "Тестовый режим",
                    "states": [
                        {"id": "S1", "label": "А", "definition": "Состояние А", "basis": [{"type": "source", "ref": "SRC-1"}]},
                        {"id": "S2", "label": "Б", "definition": "Состояние Б", "basis": [{"type": "source", "ref": "SRC-2"}]},
                    ],
                }
            ],
            "scenarios": [],
        },
        "consequence_matrix": {"criteria_locked_before_results": True, "rows": []},
        "experiment_specification": None,
        "package": {
            "stable_findings": ["F1"],
            "scenario_dependent_findings": ["F2"],
            "limitations": [],
            "uncovered_uncertainties": [],
            "human_decisions": ["Сценарии утверждены"],
            "next_routes": ["067"],
        },
    }
    scenario_template = {
        "name": "",
        "summary": "",
        "path": ["Переход"],
        "key_assumptions": ["Допущение"],
        "consistency_check": {"status": "passed", "notes": []},
        "plausibility_basis": [{"type": "source", "ref": "SRC-1"}],
        "distinctiveness": "Отличается режимом",
        "covered_uncertainty_area": "Область",
        "excluded_possibilities": [],
        "early_signals": ["Сигнал"],
        "falsifying_signals": ["Опровержение"],
        "probability": {"status": "not_assigned"},
        "approval_status": "approved",
    }
    for scenario_id, state_id in (("SC-1", "S1"), ("SC-2", "S2")):
        scenario = deepcopy(scenario_template)
        scenario.update({"id": scenario_id, "name": scenario_id, "summary": state_id, "state_vector": {"D1": state_id}})
        valid["registry"]["scenarios"].append(scenario)
        valid["consequence_matrix"]["rows"].append(
            {
                "scenario_id": scenario_id,
                "option_id": "O1",
                "criterion": "C1",
                "horizon": "2030",
                "result_type": "qualitative",
                "value": state_id,
                "source_type": "expert_judgement",
                "robustness": "scenario_dependent",
            }
        )

    errors, warnings = validate_package(valid)
    if errors or warnings:
        print(json.dumps({"valid_fixture_errors": errors, "valid_fixture_warnings": warnings}, ensure_ascii=False, indent=2))
        return 1

    model_valid = deepcopy(valid)
    model_valid["mode"] = "model_supported"
    model_valid["experiment_specification"] = {
        "experiment_id": "EXP-TEST",
        "version": "1.0",
        "model_ref": {"id": "MODEL-1", "version": "2.0"},
        "outputs": ["Y"],
        "horizon": "2030",
        "replication_policy": "10 replications per scenario",
        "random_seed_policy": "fixed documented seeds",
        "failure_handling": "record and stop after threshold",
        "stop_criteria": "all planned runs complete",
        "environment": "test-runtime-1",
        "scenario_runs": [
            {"scenario_id": "SC-1", "joint_configuration": {"D1": "S1"}},
            {"scenario_id": "SC-2", "joint_configuration": {"D1": "S2"}},
        ],
    }
    errors, warnings = validate_package(model_valid)
    if errors or warnings:
        print(json.dumps({"model_fixture_errors": errors, "model_fixture_warnings": warnings}, ensure_ascii=False, indent=2))
        return 1

    playbook_fixtures = (
        {
            "kind": "playbook",
            "playbook_id": "PB-001",
            "node_id": "PB1-N034",
            "activation_ref": "PB1-N017:active node",
            "task_ref": "АРТ-001:TEST-PB1:v1",
            "handoff_node": "PB1-N036",
            "handoff_atom": "080",
            "handoff_stream": "EVIDENCE_STREAM",
        },
        {
            "kind": "playbook",
            "playbook_id": "PB-002",
            "node_id": "PB2-N025",
            "activation_ref": "PB2-N014:SCENARIOS",
            "task_ref": "АРТ-001:TEST-PB2:v1",
            "handoff_node": "PB2-N026",
            "handoff_atom": "080",
            "handoff_stream": "SCENARIOS",
        },
    )
    for fixture in playbook_fixtures:
        playbook_valid = deepcopy(valid)
        playbook_valid["workflow_context"] = fixture
        playbook_valid["analysis"]["task_ref"] = fixture["task_ref"]
        errors, warnings = validate_package(playbook_valid)
        if errors or warnings:
            print(
                json.dumps(
                    {
                        "playbook_fixture": fixture["playbook_id"],
                        "playbook_fixture_errors": errors,
                        "playbook_fixture_warnings": warnings,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1

    invalid = deepcopy(valid)
    invalid["registry"]["scenarios"][1]["state_vector"] = {"D1": "S1"}
    invalid["registry"]["scenarios"][0]["probability"] = {"status": "not_assigned", "value": 0.6}
    invalid["registry"]["scenarios"][1]["probability"] = {
        "status": "externally_modeled",
        "model_ref": "MODEL-WITHOUT-ATOM-TRACE",
        "value": 0.4,
    }
    invalid["consequence_matrix"]["rows"] = invalid["consequence_matrix"]["rows"][:1]
    invalid["workflow_context"] = {
        "kind": "playbook",
        "playbook_id": "PB-002",
        "node_id": "PB2-N025",
        "activation_ref": "PB2-N014:SCENARIOS",
        "task_ref": "АРТ-001:TEST:v1",
        "handoff_node": "PB2-N999",
        "handoff_atom": "080",
        "handoff_stream": "SCENARIOS",
    }
    errors, _ = validate_package(invalid)
    expected = (
        "identical state vectors",
        "value is forbidden",
        "has no consequence rows",
        "must trace to atom 031",
        "workflow_context.handoff_node",
    )
    if not all(any(fragment in error for error in errors) for fragment in expected):
        print(json.dumps({"invalid_fixture_errors": errors}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps({"self_test": "passed", "checks": len(expected) + 4}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if args.input is None:
        parser.error("input is required unless --self-test is used")

    try:
        package = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(package, dict):
            raise ValueError("package must be a JSON object")
        errors, warnings = validate_package(package)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    report = {"valid": not errors, "errors": errors, "warnings": warnings}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
