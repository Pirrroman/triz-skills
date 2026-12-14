#!/usr/bin/env python3
"""Validate a machine-readable ATOM-062 risk package.

Exit codes: 0 = valid, 1 = validation errors, 2 = invocation or JSON error.
Only the Python standard library is required.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "draft_pending_human_risk_contract",
    "identifying",
    "analyzing_qualitative",
    "blocked_evidence",
    "draft_pending_human_assumptions",
    "analyzing_quantitative",
    "draft_pending_human_response",
    "independent_review",
    "draft_pending_human_acceptance",
    "complete",
    "blocked",
    "routed",
}
RISK_KINDS = {"threat", "opportunity", "угроза", "возможность"}
RISK_STATUSES = {
    "candidate", "qualified", "needs_data", "responding", "accepted", "closed", "not_applicable",
    "кандидат", "квалифицирован", "требует данных", "на реагировании", "принят", "закрыт", "неприменим",
}
THREAT_STRATEGIES = {
    "avoid", "reduce", "transfer", "share", "accept", "escalate",
    "избежать", "снизить", "передать", "разделить", "принять", "эскалировать",
}
OPPORTUNITY_STRATEGIES = {
    "exploit", "enhance", "share", "accept", "escalate",
    "использовать", "усилить", "разделить", "принять", "эскалировать",
}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_nonempty(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def require_mapping(value: Any, path: str, report: Report) -> dict[str, Any]:
    if not isinstance(value, dict):
        report.error(path, "ожидался объект")
        return {}
    return value


def require_list(value: Any, path: str, report: Report) -> list[Any]:
    if not isinstance(value, list):
        report.error(path, "ожидался список")
        return []
    return value


def require_fields(obj: dict[str, Any], fields: list[str], path: str, report: Report) -> None:
    for field in fields:
        if not is_nonempty(obj.get(field)):
            report.error(f"{path}.{field}", "обязательное поле отсутствует или пусто")


def human_approval_present(value: Any) -> bool:
    if isinstance(value, list):
        return any(human_approval_present(item) for item in value)
    if not isinstance(value, dict):
        return False
    actor = value.get("person") or value.get("role") or value.get("authority")
    decision = value.get("decision") or value.get("status")
    return is_nonempty(actor) and is_nonempty(decision)


def validate_art_193(art: dict[str, Any], report: Report) -> None:
    path = "artifacts.ART-193"
    require_fields(
        art,
        [
            "solution_id", "solution_version", "objectives", "scope", "horizon", "scenario_unit",
            "risk_criteria", "qualitative_scales", "quantitative_gate", "human_approvals",
        ],
        path,
        report,
    )
    if is_nonempty(art.get("human_approvals")) and not human_approval_present(art["human_approvals"]):
        report.error(f"{path}.human_approvals", "нет решения и идентифицируемой человеческой роли/полномочия")
    text = str(art.get("scenario_unit", "")).lower()
    english = all(token in text for token in ("cause", "event", "consequence", "objective"))
    russian = all(token in text for token in ("прич", "событ", "послед", "цел"))
    if text and not (english or russian):
        report.warn(f"{path}.scenario_unit", "неочевидна цепочка причина → событие → последствия → цель")


def validate_risk_entry(risk: Any, index: int, report: Report) -> tuple[str | None, str | None]:
    path = f"artifacts.ART-194.risks[{index}]"
    risk = require_mapping(risk, path, report)
    require_fields(
        risk,
        [
            "id", "kind", "cause", "event_or_condition", "consequences", "affected_objectives",
            "evidence_basis", "epistemic_status", "owner", "status",
        ],
        path,
        report,
    )
    kind = str(risk.get("kind", "")).lower()
    if kind and kind not in RISK_KINDS:
        report.error(f"{path}.kind", f"неподдерживаемый тип {kind!r}")
    status = str(risk.get("status", "")).lower()
    if status and status not in RISK_STATUSES:
        report.error(f"{path}.status", f"неподдерживаемый статус {status!r}")
    if isinstance(risk.get("risk_score"), (int, float)) and not is_nonempty(risk.get("cardinal_basis")):
        report.error(f"{path}.risk_score", "числовой риск-балл требует кардинального основания; порядковые номера не перемножать")
    likelihood = risk.get("likelihood")
    if isinstance(likelihood, (int, float)) and not is_nonempty(risk.get("likelihood_source")):
        report.error(f"{path}.likelihood_source", "числовая вероятность или частота не имеет происхождения")
    risk_id = str(risk.get("id")) if is_nonempty(risk.get("id")) else None
    return risk_id, kind or None


def validate_art_194(art: dict[str, Any], report: Report) -> dict[str, str]:
    path = "artifacts.ART-194"
    risks = require_list(art.get("risks"), f"{path}.risks", report)
    if not risks:
        report.warn(f"{path}.risks", "реестр пуст; в АРТ-197 нужно объяснить покрытие и независимый проход")
    ids: dict[str, str] = {}
    for index, risk in enumerate(risks):
        risk_id, kind = validate_risk_entry(risk, index, report)
        if risk_id:
            if risk_id in ids:
                report.error(f"{path}.risks[{index}].id", "дублирующийся идентификатор")
            ids[risk_id] = kind or ""
    return ids


def validate_art_195(art: dict[str, Any], risk_ids: set[str], report: Report) -> None:
    path = "artifacts.ART-195"
    require_fields(
        art,
        [
            "model_id", "model_version", "covered_risk_ids", "method", "inputs", "decision_outputs",
            "reproducibility", "results", "limitations",
        ],
        path,
        report,
    )
    covered = require_list(art.get("covered_risk_ids"), f"{path}.covered_risk_ids", report)
    for risk_id in covered:
        if risk_id not in risk_ids:
            report.error(f"{path}.covered_risk_ids", f"неизвестный риск {risk_id!r}")
    inputs = require_list(art.get("inputs"), f"{path}.inputs", report)
    for index, item in enumerate(inputs):
        item = require_mapping(item, f"{path}.inputs[{index}]", report)
        require_fields(item, ["id", "unit", "distribution", "basis_type", "source"], f"{path}.inputs[{index}]", report)
    reproducibility = require_mapping(art.get("reproducibility"), f"{path}.reproducibility", report)
    require_fields(reproducibility, ["implementation_version", "environment"], f"{path}.reproducibility", report)
    method = str(art.get("method", "")).lower()
    if "monte" in method or "карло" in method:
        require_fields(reproducibility, ["actual_runs", "numerical_accuracy"], f"{path}.reproducibility", report)
        accuracy = require_mapping(
            reproducibility.get("numerical_accuracy"),
            f"{path}.reproducibility.numerical_accuracy",
            report,
        )
        require_fields(
            accuracy,
            ["targets", "criterion", "observed_error_or_convergence"],
            f"{path}.reproducibility.numerical_accuracy",
            report,
        )
        if not is_nonempty(reproducibility.get("rng_seed")):
            report.warn(f"{path}.reproducibility.rng_seed", "зерно не указано; объяснить неприменимость или сохранить его")
    if not is_nonempty(art.get("dependencies")):
        report.warn(f"{path}.dependencies", "зависимости не описаны; независимость должна быть явным допущением")


def validate_art_196(art: dict[str, Any], risk_kinds: dict[str, str], report: Report) -> None:
    path = "artifacts.ART-196"
    responses = require_list(art.get("responses"), f"{path}.responses", report)
    for index, response in enumerate(responses):
        item_path = f"{path}.responses[{index}]"
        response = require_mapping(response, item_path, report)
        require_fields(
            response,
            [
                "id", "risk_ids", "strategy", "owner", "trigger", "preventive_action",
                "contingency_plan", "resources_or_cost", "expected_effect", "verification_method",
                "residual_risk", "human_decision", "implementation_status",
            ],
            item_path,
            report,
        )
        linked = require_list(response.get("risk_ids"), f"{item_path}.risk_ids", report)
        strategy = str(response.get("strategy", "")).lower()
        for risk_id in linked:
            if risk_id not in risk_kinds:
                report.error(f"{item_path}.risk_ids", f"неизвестный риск {risk_id!r}")
                continue
            kind = risk_kinds[risk_id]
            allowed = OPPORTUNITY_STRATEGIES if kind in {"opportunity", "возможность"} else THREAT_STRATEGIES
            if strategy and strategy not in allowed:
                report.error(f"{item_path}.strategy", f"стратегия {strategy!r} не соответствует типу {kind!r}")
        effect = response.get("expected_effect")
        if isinstance(effect, dict):
            require_fields(effect, ["hypothesis", "basis"], f"{item_path}.expected_effect", report)
        else:
            report.warn(f"{item_path}.expected_effect", "ожидаемый эффект лучше хранить как гипотезу с основанием")
        if is_nonempty(response.get("human_decision")) and not human_approval_present(response["human_decision"]):
            report.error(f"{item_path}.human_decision", "нет решения и идентифицируемой человеческой роли/полномочия")


def validate_art_197(art: dict[str, Any], complete: bool, report: Report) -> None:
    path = "artifacts.ART-197"
    require_fields(
        art,
        [
            "solution", "objectives_and_horizon", "artifact_links", "coverage_summary", "above_tolerance",
            "insufficient_data", "dependencies_and_cascades", "response_summary", "residual_profile",
            "secondary_risks", "machine_independent_review", "human_acceptance", "routes", "limitations",
            "plan_is_not_proof_warning",
        ],
        path,
        report,
    )
    if complete and not human_approval_present(art.get("human_acceptance")):
        report.error(f"{path}.human_acceptance", "статус complete требует полномочного человеческого решения")
    warning = str(art.get("plan_is_not_proof_warning", "")).lower()
    if warning and not any(token in warning for token in ("не рав", "not proof", "not implemented", "не реализ")):
        report.warn(f"{path}.plan_is_not_proof_warning", "предупреждение неочевидно отделяет план от реализации")


def validate_package(data: Any) -> Report:
    report = Report()
    root = require_mapping(data, "$", report)
    if root.get("atom") != "062":
        report.error("$.atom", "ожидалось строковое значение '062'")
    if str(root.get("version")) != "0.2":
        report.error("$.version", "ожидалась версия '0.2'")
    status = str(root.get("status", ""))
    if status not in ALLOWED_STATUSES:
        report.error("$.status", f"неподдерживаемый статус {status!r}")
    artifacts = require_mapping(root.get("artifacts"), "$.artifacts", report)
    for artifact_id in ("ART-193", "ART-194", "ART-196", "ART-197"):
        if artifact_id not in artifacts:
            report.error(f"$.artifacts.{artifact_id}", "обязательный артефакт отсутствует")
    art193 = require_mapping(artifacts.get("ART-193"), "$.artifacts.ART-193", report)
    art194 = require_mapping(artifacts.get("ART-194"), "$.artifacts.ART-194", report)
    art196 = require_mapping(artifacts.get("ART-196"), "$.artifacts.ART-196", report)
    art197 = require_mapping(artifacts.get("ART-197"), "$.artifacts.ART-197", report)
    validate_art_193(art193, report)
    risk_kinds = validate_art_194(art194, report)
    if "ART-195" in artifacts:
        art195 = require_mapping(artifacts.get("ART-195"), "$.artifacts.ART-195", report)
        validate_art_195(art195, set(risk_kinds), report)
    validate_art_196(art196, risk_kinds, report)
    validate_art_197(art197, status == "complete", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an ATOM-062 risk package JSON")
    parser.add_argument("package", type=Path, help="path to risk-package.json")
    parser.add_argument("--json", action="store_true", help="emit the validation report as JSON")
    args = parser.parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    report = validate_package(data)
    if args.json:
        print(json.dumps({"valid": not report.errors, "errors": report.errors, "warnings": report.warnings}, ensure_ascii=False, indent=2))
    else:
        for item in report.errors:
            print(f"ERROR: {item}")
        for item in report.warnings:
            print(f"WARNING: {item}")
        state = "VALID" if not report.errors else "INVALID"
        print(f"RESULT: {state} ({len(report.errors)} errors, {len(report.warnings)} warnings)")
    return 0 if not report.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
