#!/usr/bin/env python3
"""Validate the machine-readable package for ATOM-066.

The validator checks structure, provenance-sensitive invariants, human gates,
and the distinction between stress severity and operational probability. It
does not certify safety or scientific validity of a real test.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATES = {
    "qualifying",
    "draft_pending_human_contract",
    "scenario_design",
    "draft_pending_human_authorization",
    "safe_execution",
    "analysis",
    "draft_pending_human_decision",
    "complete",
    "blocked",
    "routed",
}
EVIDENCE_MODES = {"REAL", "BENCH", "MODEL"}
SCENARIO_TYPES = {
    "single_factor",
    "combined",
    "sequential",
    "fault_injection",
    "accelerated",
    "reverse",
}
SCENARIO_STATUSES = {"candidate", "approved", "executed", "prohibited", "deferred"}
BOUNDARY_REPRESENTATIONS = {"point", "interval", "surface", "unknown"}
OUTCOME_STATES = {
    "normal",
    "acceptable_degradation",
    "unacceptable",
    "failure",
    "stopped_for_safety",
    "insufficient_evidence",
}
ROUTE_ATOMS = {
    "016", "032", "041", "042", "043", "044", "045", "046", "047",
    "048", "049", "050", "051", "052", "053", "054", "055", "056",
    "057", "058", "062", "063", "064", "065", "067", "068", "069",
    "070", "080", "085",
}
LATE_STATES = {"analysis", "draft_pending_human_decision", "complete"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_nonempty(value: Any) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return True


def require_object(parent: dict[str, Any], key: str, path: str, report: Report) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        report.error(f"{path}.{key}", "ожидается объект")
        return {}
    return value


def require_list(parent: dict[str, Any], key: str, path: str, report: Report) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        report.error(f"{path}.{key}", "ожидается список")
        return []
    return value


def require_fields(obj: dict[str, Any], fields: list[str], path: str, report: Report) -> None:
    for field in fields:
        if not is_nonempty(obj.get(field)):
            report.error(f"{path}.{field}", "обязательное непустое поле")


def validate_art_210(data: dict[str, Any], state: str, report: Report) -> None:
    path = "art_210"
    require_fields(
        data,
        ["id", "check_version", "solution_version", "decision_question", "evidence_mode"],
        path,
        report,
    )
    if data.get("evidence_mode") not in EVIDENCE_MODES:
        report.error(f"{path}.evidence_mode", f"допустимы {sorted(EVIDENCE_MODES)}")

    critical_functions = require_list(data, "critical_functions", path, report)
    if not critical_functions:
        report.error(f"{path}.critical_functions", "нужна хотя бы одна критическая функция")

    criteria = require_object(data, "state_criteria", path, report)
    require_fields(
        criteria,
        ["normal", "acceptable_degradation", "unacceptable", "failure", "recovery"],
        f"{path}.state_criteria",
        report,
    )

    factors = require_list(data, "stress_factors", path, report)
    if not factors:
        report.error(f"{path}.stress_factors", "нужен хотя бы один фактор")
    for index, factor in enumerate(factors):
        factor_path = f"{path}.stress_factors[{index}]"
        if not isinstance(factor, dict):
            report.error(factor_path, "ожидается объект")
            continue
        require_fields(
            factor,
            ["id", "meaning", "unit", "working_range", "test_range", "control_method", "measurement_method"],
            factor_path,
            report,
        )
        if "safe_limit" not in factor:
            report.warn(f"{factor_path}.safe_limit", "нет явного безопасного предела или отметки неприменимости")

    stop_rules = require_list(data, "stop_rules", path, report)
    if not stop_rules:
        report.error(f"{path}.stop_rules", "нужно хотя бы одно правило остановки")
    if not is_nonempty(data.get("instrumentation")):
        report.error(f"{path}.instrumentation", "нужно описать наблюдаемость и измерение")
    if not is_nonempty(data.get("replication_rules")):
        report.error(f"{path}.replication_rules", "нужно описать правило повторов или неприменимость")

    approvals = require_object(data, "human_approvals", path, report)
    approval_fields = ["unacceptable_outcomes", "safety_limits", "stop_rules", "evidence_transfer"]
    for field in approval_fields:
        if field not in approvals:
            report.error(f"{path}.human_approvals.{field}", "нет поля человеческого ворота")
        elif not is_nonempty(approvals.get(field)):
            if state == "complete":
                report.error(f"{path}.human_approvals.{field}", "для complete требуется фактическое утверждение")
            else:
                report.warn(f"{path}.human_approvals.{field}", "ожидается человеческое утверждение")

    if data.get("evidence_mode") == "MODEL":
        model_refs = require_object(data, "model_refs", path, report)
        require_fields(model_refs, ["art_030", "art_031", "validity_scope"], f"{path}.model_refs", report)


def validate_art_211(
    data: dict[str, Any], state: str, report: Report
) -> tuple[set[str], dict[str, dict[str, Any]]]:
    path = "art_211"
    scenarios = require_list(data, "scenarios", path, report)
    if not scenarios and state not in {"qualifying", "draft_pending_human_contract", "blocked", "routed"}:
        report.error(f"{path}.scenarios", "в этом состоянии каталог не может быть пустым")

    ids: set[str] = set()
    by_id: dict[str, dict[str, Any]] = {}
    for index, scenario in enumerate(scenarios):
        scenario_path = f"{path}.scenarios[{index}]"
        if not isinstance(scenario, dict):
            report.error(scenario_path, "ожидается объект")
            continue
        require_fields(
            scenario,
            ["id", "source", "rationale", "type", "factors", "severity", "plausibility", "evidence_mode", "status"],
            scenario_path,
            report,
        )
        scenario_id = str(scenario.get("id", "")).strip()
        if scenario_id in ids:
            report.error(f"{scenario_path}.id", "дублирующий ИД")
        elif scenario_id:
            ids.add(scenario_id)
            by_id[scenario_id] = scenario
        if scenario.get("type") not in SCENARIO_TYPES:
            report.error(f"{scenario_path}.type", f"допустимы {sorted(SCENARIO_TYPES)}")
        if scenario.get("evidence_mode") not in EVIDENCE_MODES:
            report.error(f"{scenario_path}.evidence_mode", f"допустимы {sorted(EVIDENCE_MODES)}")
        if scenario.get("status") not in SCENARIO_STATUSES:
            report.error(f"{scenario_path}.status", f"допустимы {sorted(SCENARIO_STATUSES)}")
        if not isinstance(scenario.get("factors"), list) or not scenario.get("factors"):
            report.error(f"{scenario_path}.factors", "нужен непустой список факторов/воздействий")
        if scenario.get("type") == "reverse" and not is_nonempty(scenario.get("target_unacceptable_outcome")):
            report.error(f"{scenario_path}.target_unacceptable_outcome", "обязательно для reverse")
        if scenario.get("type") == "accelerated" and not is_nonempty(scenario.get("acceleration_model")):
            report.warn(f"{scenario_path}.acceleration_model", "без модели ускорения запрещена прямая экстраполяция")
        if scenario.get("status") in {"prohibited", "deferred"} and not is_nonempty(scenario.get("status_reason")):
            report.error(f"{scenario_path}.status_reason", "нужна причина запрета/отложения")
        if scenario.get("evidence_mode") == "REAL" and scenario.get("status") in {"approved", "executed"}:
            if not is_nonempty(scenario.get("human_authorization")):
                report.error(f"{scenario_path}.human_authorization", "реальный утверждённый/исполненный стресс требует разрешения")
        if "probability" in scenario:
            probability = scenario.get("probability")
            if not isinstance(probability, dict) or probability.get("source_atom") != "062" or not is_nonempty(probability.get("source_ref")):
                report.error(
                    f"{scenario_path}.probability",
                    "вероятность допустима только объектом с source_atom='062' и source_ref",
                )
    return ids, by_id


def validate_art_212(
    data: dict[str, Any],
    state: str,
    scenario_ids: set[str],
    scenarios: dict[str, dict[str, Any]],
    report: Report,
) -> set[str]:
    path = "art_212"
    runs = require_list(data, "runs", path, report)
    if not runs and state in LATE_STATES:
        report.error(f"{path}.runs", "для анализа/решения нужен хотя бы один фактический прогон")

    run_ids: set[str] = set()
    executed_scenarios: set[str] = set()
    for index, run in enumerate(runs):
        run_path = f"{path}.runs[{index}]"
        if not isinstance(run, dict):
            report.error(run_path, "ожидается объект")
            continue
        require_fields(
            run,
            [
                "id", "scenario_id", "solution_version", "evidence_mode", "executed_at",
                "exact_inputs", "initial_state", "observed_outcome", "raw_evidence_refs",
                "recovery", "interpretation",
            ],
            run_path,
            report,
        )
        run_id = str(run.get("id", "")).strip()
        if run_id in run_ids:
            report.error(f"{run_path}.id", "дублирующий ИД")
        elif run_id:
            run_ids.add(run_id)
        scenario_id = str(run.get("scenario_id", "")).strip()
        if scenario_id not in scenario_ids:
            report.error(f"{run_path}.scenario_id", "нет соответствующего сценария АРТ-211")
        else:
            executed_scenarios.add(scenario_id)
        if run.get("evidence_mode") not in EVIDENCE_MODES:
            report.error(f"{run_path}.evidence_mode", f"допустимы {sorted(EVIDENCE_MODES)}")
        outcome = run.get("observed_outcome")
        if not isinstance(outcome, dict) or outcome.get("state") not in OUTCOME_STATES:
            report.error(f"{run_path}.observed_outcome.state", f"допустимы {sorted(OUTCOME_STATES)}")
        for field in ["raw_evidence_refs", "manual_interventions", "deviations"]:
            if field not in run:
                report.error(f"{run_path}.{field}", "обязательное поле")
            elif not isinstance(run.get(field), list):
                report.error(f"{run_path}.{field}", "ожидается список")
        if run.get("stochastic") is True:
            stochastic = require_object(run, "stochastic_control", run_path, report)
            require_fields(stochastic, ["repetitions", "seed_policy", "sufficiency_rule"], f"{run_path}.stochastic_control", report)
        scenario = scenarios.get(scenario_id, {})
        if scenario.get("evidence_mode") and run.get("evidence_mode") != scenario.get("evidence_mode"):
            report.error(f"{run_path}.evidence_mode", "не совпадает с режимом сценария")

    for scenario_id, scenario in scenarios.items():
        if scenario.get("status") == "executed" and scenario_id not in executed_scenarios:
            report.error(f"art_211.scenarios[{scenario_id}].status", "executed без фактического АРТ-212")
    return run_ids


def validate_art_213(
    data: dict[str, Any], state: str, run_ids: set[str], report: Report
) -> None:
    path = "art_213"
    boundaries = require_list(data, "boundaries", path, report)
    if not boundaries and state in {"draft_pending_human_decision", "complete"}:
        report.error(f"{path}.boundaries", "для решения нужна карта границ")
    for index, boundary in enumerate(boundaries):
        boundary_path = f"{path}.boundaries[{index}]"
        if not isinstance(boundary, dict):
            report.error(boundary_path, "ожидается объект")
            continue
        require_fields(
            boundary,
            [
                "id", "critical_function", "stress_condition", "representation",
                "uncertainty", "run_ids", "evidence_mode", "recovery", "validity_scope",
            ],
            boundary_path,
            report,
        )
        if boundary.get("representation") not in BOUNDARY_REPRESENTATIONS:
            report.error(f"{boundary_path}.representation", f"допустимы {sorted(BOUNDARY_REPRESENTATIONS)}")
        if boundary.get("evidence_mode") not in EVIDENCE_MODES:
            report.error(f"{boundary_path}.evidence_mode", f"допустимы {sorted(EVIDENCE_MODES)}")
        refs = boundary.get("run_ids")
        if not isinstance(refs, list) or not refs:
            report.error(f"{boundary_path}.run_ids", "нужна ссылка хотя бы на один прогон")
        else:
            unknown = [ref for ref in refs if ref not in run_ids]
            if unknown:
                report.error(f"{boundary_path}.run_ids", f"неизвестные ИД прогонов: {unknown}")
        if "failure_reached" not in boundary or not isinstance(boundary.get("failure_reached"), bool):
            report.error(f"{boundary_path}.failure_reached", "ожидается true/false")
        elif boundary.get("failure_reached") is False:
            require_fields(boundary, ["max_tested_range", "conclusion"], boundary_path, report)
            conclusion = str(boundary.get("conclusion", "")).lower()
            if "испытан" not in conclusion and "tested range" not in conclusion:
                report.error(
                    f"{boundary_path}.conclusion",
                    "при ненайденном отказе вывод должен быть ограничен испытанным диапазоном",
                )


def validate_art_214(data: dict[str, Any], state: str, report: Report) -> None:
    path = "art_214"
    base_fields = ["id", "solution_version", "key_boundaries", "transfer_limits", "scope_warning"]
    require_fields(data, base_fields, path, report)
    for field in ["tested_scenarios", "untested_scenarios", "key_boundaries", "unexpected_failures", "cascades", "safety_stops", "routes"]:
        if field not in data:
            report.error(f"{path}.{field}", "обязательное поле")
        elif not isinstance(data.get(field), list):
            report.error(f"{path}.{field}", "ожидается список")
    if state in LATE_STATES and isinstance(data.get("tested_scenarios"), list) and not data.get("tested_scenarios"):
        report.error(f"{path}.tested_scenarios", "для анализа/решения нужен хотя бы один выполненный сценарий")
    if not isinstance(data.get("recovery"), (dict, list)):
        report.error(f"{path}.recovery", "ожидается объект или список")
    warning = str(data.get("scope_warning", "")).lower()
    if warning and not any(token in warning for token in ["вероят", "probab"]):
        report.warn(f"{path}.scope_warning", "нужно явно сказать, что стресс не оценивает вероятность")
    if warning and not any(token in warning for token in ["диапазон", "range", "область валид"]):
        report.warn(f"{path}.scope_warning", "нужно ограничить вывод испытанным/валидным диапазоном")
    if state == "complete" and not is_nonempty(data.get("human_decision")):
        report.error(f"{path}.human_decision", "complete требует фактического человеческого решения")
    elif not is_nonempty(data.get("human_decision")):
        report.warn(f"{path}.human_decision", "ожидается человеческое решение")


def validate_routing(routes: Any, report: Report) -> None:
    if not isinstance(routes, list):
        report.error("routing", "ожидается список")
        return
    for index, route in enumerate(routes):
        route_path = f"routing[{index}]"
        if not isinstance(route, dict):
            report.error(route_path, "ожидается объект")
            continue
        require_fields(route, ["target_atom", "reason"], route_path, report)
        target = str(route.get("target_atom", "")).zfill(3)
        if target not in ROUTE_ATOMS:
            report.warn(f"{route_path}.target_atom", "неизвестный прямой маршрут; проверьте АТОМ-016")


def validate_package(payload: Any) -> Report:
    report = Report()
    if not isinstance(payload, dict):
        report.error("$", "верхний уровень должен быть объектом")
        return report

    if payload.get("atom") != "066":
        report.error("atom", "ожидается строка '066'")
    if payload.get("card_version") != "0.1":
        report.error("card_version", "ожидается строка '0.1'")
    state = payload.get("state")
    if state not in ALLOWED_STATES:
        report.error("state", f"допустимы {sorted(ALLOWED_STATES)}")
        state = "qualifying"

    art_210 = require_object(payload, "art_210", "$", report)
    art_211 = require_object(payload, "art_211", "$", report)
    art_212 = require_object(payload, "art_212", "$", report)
    art_213 = require_object(payload, "art_213", "$", report)
    art_214 = require_object(payload, "art_214", "$", report)

    validate_art_210(art_210, state, report)
    scenario_ids, scenarios = validate_art_211(art_211, state, report)
    run_ids = validate_art_212(art_212, state, scenario_ids, scenarios, report)
    validate_art_213(art_213, state, run_ids, report)
    validate_art_214(art_214, state, report)
    validate_routing(payload.get("routing"), report)

    solution_version = art_210.get("solution_version")
    if is_nonempty(solution_version) and is_nonempty(art_214.get("solution_version")):
        if solution_version != art_214.get("solution_version"):
            report.error("art_214.solution_version", "не совпадает с АРТ-210")

    if state == "complete" and report.warnings:
        report.warn("state", "complete содержит предупреждения; перенесите их в ограничения АРТ-214 или устраните")
    return report


def main() -> int:
    if len(sys.argv) != 2:
        print("Использование: validate_stress_package.py <stress-package.json>", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ОШИБКА: файл не найден: {path}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ОШИБКА: не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2

    report = validate_package(payload)
    for item in report.errors:
        print(f"ERROR: {item}")
    for item in report.warnings:
        print(f"WARNING: {item}")
    print(f"RESULT: errors={len(report.errors)} warnings={len(report.warnings)}")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
