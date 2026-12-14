#!/usr/bin/env python3
"""Проверить машинный пакет АТОМ-065 на структурные и смысловые инварианты."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


POST_LAUNCH = {
    "field_execution",
    "processing",
    "draft_pending_human_gates",
    "complete",
}
EVENT_TYPES = {
    "исполнение",
    "отклонение",
    "адаптация",
    "инцидент",
    "поддержка",
    "ручной обход",
    "остановка",
    "откат",
    "решение",
}
GATE_STATUSES = {"выполнено", "условно", "не выполнено", "недостаточно данных"}
DECISIONS = {"следующий масштаб", "изменить и продолжить", "повторить", "остановить"}
CAUSAL_OR_SCALE_PHRASES = (
    "пилот вызвал",
    "пилот доказал эффект",
    "доказана причинность",
    "готово к полному масштабу",
    "обязательно масштабировать",
)


def nonempty(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return value is not None


def iso_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def require_fields(obj: Any, fields: list[str], path: str, errors: list[str]) -> None:
    if not isinstance(obj, dict):
        errors.append(f"{path}: ожидался объект")
        return
    for field in fields:
        if field not in obj or not nonempty(obj[field]):
            errors.append(f"{path}.{field}: обязательное поле не заполнено")


def validate(data: Any) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return ["Корень пакета должен быть объектом JSON"], warnings

    if data.get("atom") != "065":
        errors.append("atom: ожидалось значение '065'")
    if data.get("atom_version") != "0.2":
        warnings.append("atom_version: методика рассчитана на версию '0.2'")

    status = data.get("status")
    if not nonempty(status):
        errors.append("status: обязательное поле не заполнено")

    art206 = data.get("art_206")
    require_fields(
        art206,
        [
            "pilot_id",
            "pilot_version",
            "solution_version",
            "decision_question",
            "environment",
            "scope",
            "period",
            "goals",
            "measures",
            "roles",
            "gates",
            "stop_conditions",
            "rollback_plan",
            "human_approvals",
        ],
        "art_206",
        errors,
    )
    if not isinstance(art206, dict):
        return errors, warnings

    environment = art206.get("environment")
    if not isinstance(environment, dict):
        errors.append("art_206.environment: ожидался объект")
    else:
        if environment.get("real") is not True:
            errors.append("art_206.environment.real: пилот требует реальной среды")
        if not nonempty(environment.get("critical_mechanisms")):
            warnings.append("art_206.environment.critical_mechanisms: критичные механизмы не перечислены")
        if status in POST_LAUNCH and not nonempty(environment.get("sites")):
            errors.append("art_206.environment.sites: после запуска нужна фактическая площадка")

    gates = art206.get("gates") if isinstance(art206.get("gates"), list) else []
    gate_ids: set[str] = set()
    for index, gate in enumerate(gates):
        path = f"art_206.gates[{index}]"
        require_fields(gate, ["id", "criterion", "decision_if_failed", "defined_at"], path, errors)
        if not isinstance(gate, dict):
            continue
        gate_id = gate.get("id")
        if isinstance(gate_id, str):
            if gate_id in gate_ids:
                errors.append(f"{path}.id: дублирующийся ИД '{gate_id}'")
            gate_ids.add(gate_id)
        if gate.get("stop_critical") not in (True, False, None):
            errors.append(f"{path}.stop_critical: ожидалось логическое значение")
        criterion = str(gate.get("criterion", ""))
        has_numeric_threshold = nonempty(gate.get("threshold")) or bool(
            re.search(r"\d+(?:[.,]\d+)?\s*%", criterion)
        )
        if has_numeric_threshold and not nonempty(gate.get("threshold_basis")):
            errors.append(
                f"{path}.threshold_basis: числовой порог требует проверяемого основания или человеческого решения"
            )
        if iso_time(gate.get("defined_at")) is None:
            warnings.append(f"{path}.defined_at: время не распознано как ISO-8601")

    approvals = art206.get("human_approvals")
    if not isinstance(approvals, list):
        errors.append("art_206.human_approvals: ожидался список")
    elif status in POST_LAUNCH and not any(isinstance(x, dict) and x.get("kind") == "launch" for x in approvals):
        errors.append("art_206.human_approvals: после запуска требуется человеческое подтверждение launch")

    art207 = data.get("art_207")
    events = art207.get("events", []) if isinstance(art207, dict) else []
    if status in POST_LAUNCH and not events:
        errors.append("art_207.events: после запуска требуется фактический журнал")
    if events and not isinstance(events, list):
        errors.append("art_207.events: ожидался список")
        events = []

    launch_time: datetime | None = None
    event_ids: set[str] = set()
    for index, event in enumerate(events):
        path = f"art_207.events[{index}]"
        require_fields(
            event,
            ["id", "timestamp", "type", "actual_state", "solution_version", "primary_evidence"],
            path,
            errors,
        )
        if not isinstance(event, dict):
            continue
        event_id = event.get("id")
        if isinstance(event_id, str):
            if event_id in event_ids:
                errors.append(f"{path}.id: дублирующийся ИД '{event_id}'")
            event_ids.add(event_id)
        event_type = event.get("type")
        if event_type not in EVENT_TYPES:
            errors.append(f"{path}.type: неизвестный тип события '{event_type}'")
        timestamp = iso_time(event.get("timestamp"))
        if timestamp is None:
            errors.append(f"{path}.timestamp: время не распознано как ISO-8601")
        if event.get("launch") is True and timestamp is not None:
            launch_time = timestamp if launch_time is None else min(launch_time, timestamp)
        if event_type == "адаптация" and event.get("substantial") is True:
            new_version = event.get("new_solution_version")
            if not nonempty(new_version) or new_version == event.get("solution_version"):
                errors.append(f"{path}: существенная адаптация требует новой версии решения")

    if status in POST_LAUNCH and launch_time is None:
        errors.append("art_207.events: не найдено фактическое событие запуска с launch=true")
    if launch_time is not None:
        for index, gate in enumerate(gates):
            if not isinstance(gate, dict):
                continue
            defined_at = iso_time(gate.get("defined_at"))
            if defined_at is not None and defined_at > launch_time:
                errors.append(f"art_206.gates[{index}]: ворота определены после фактического запуска")

    art018 = data.get("art_018")
    if art018 is not None:
        require_fields(art018, ["dataset_version", "source_snapshot", "measurement_schema"], "art_018", errors)

    art208 = data.get("art_208")
    gate_results = art208.get("gate_results", []) if isinstance(art208, dict) else []
    if status == "complete" and not gate_results:
        errors.append("art_208.gate_results: завершённый пилот требует результаты ворот")
    result_by_gate: dict[str, dict[str, Any]] = {}
    for index, result in enumerate(gate_results if isinstance(gate_results, list) else []):
        path = f"art_208.gate_results[{index}]"
        require_fields(result, ["gate_id", "status", "evidence", "human_decision"], path, errors)
        if not isinstance(result, dict):
            continue
        gate_id = result.get("gate_id")
        if gate_id not in gate_ids:
            errors.append(f"{path}.gate_id: нет такого ворота в АРТ-206")
        if result.get("status") not in GATE_STATUSES:
            errors.append(f"{path}.status: неизвестный статус '{result.get('status')}'")
        if isinstance(gate_id, str):
            result_by_gate[gate_id] = result

    if status == "complete":
        for gate_id in gate_ids - set(result_by_gate):
            errors.append(f"art_208.gate_results: отсутствует результат ворот '{gate_id}'")

    art209 = data.get("art_209")
    if status == "complete":
        require_fields(
            art209,
            [
                "solution_outcomes",
                "implementation_outcomes",
                "human_decision",
                "routes",
                "conclusion",
            ],
            "art_209",
            errors,
        )
    decision = art209.get("human_decision") if isinstance(art209, dict) else None
    if decision is not None and decision not in DECISIONS:
        errors.append(f"art_209.human_decision: неизвестное решение '{decision}'")

    critical_failures: list[str] = []
    for gate in gates:
        if not isinstance(gate, dict) or gate.get("stop_critical") is not True:
            continue
        result = result_by_gate.get(gate.get("id"))
        if result and result.get("status") != "выполнено":
            critical_failures.append(str(gate.get("id")))
    if decision == "следующий масштаб" and critical_failures:
        errors.append(
            "art_209.human_decision: нельзя выбрать следующий масштаб при незакрытых критичных воротах "
            + ", ".join(critical_failures)
        )

    conclusion = art209.get("conclusion", "") if isinstance(art209, dict) else ""
    if isinstance(conclusion, str):
        lowered = conclusion.lower()
        for phrase in CAUSAL_OR_SCALE_PHRASES:
            if phrase in lowered:
                warnings.append(
                    f"art_209.conclusion: фраза '{phrase}' требует отдельного основания 063/067–069"
                )

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМ-065")
    parser.add_argument("package", type=Path, help="Путь к pilot-package.json")
    args = parser.parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ОШИБКА: файл не найден: {args.package}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"ОШИБКА: некорректный JSON: {exc}", file=sys.stderr)
        return 2

    errors, warnings = validate(data)
    result = {"valid": not errors, "errors": errors, "warnings": warnings}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
