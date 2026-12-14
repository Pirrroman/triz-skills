#!/usr/bin/env python3
"""Проверка структурных и человеческих ворот локального пакета АТОМ-073."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


FINAL_STATUSES = {"completed", "completed_with_conditions"}
RETURN_DISPOSITIONS = {
    "evidence_check",
    "return_069",
    "return_070",
    "return_071",
    "return_072",
    "route_074",
    "route_076",
    "escalated",
}
HUMAN_MODES = {"human_explicit", "authorized_source"}


def normalized_id(value: Any) -> str:
    text = str(value or "").upper()
    return re.sub(r"[‑–—− ]", "-", text)


def present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def human_evidence_ok(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    return (
        value.get("mode") in HUMAN_MODES
        and present(value.get("confirmed_by"))
        and present(value.get("confirmed_at"))
        and present(value.get("evidence_ref"))
    )


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Файл не найден: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Некорректный JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Верхний уровень пакета должен быть JSON-объектом")
    return data


def validate(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    required = {
        "schema_version",
        "atom_id",
        "handover_id",
        "handover_status",
        "solution",
        "corporate_profile",
        "session",
        "understanding_checks",
        "questions",
        "actions",
        "human_confirmation",
        "organizational_acceptance",
    }
    missing = sorted(required - data.keys())
    if missing:
        errors.append("Нет обязательных полей: " + ", ".join(missing))

    if str(data.get("atom_id")) != "073":
        errors.append("atom_id должен быть строкой '073'")

    handover_id = normalized_id(data.get("handover_id"))
    if re.fullmatch(r"АРТ-?\d+", handover_id):
        errors.append("Локальный пакет 073 нельзя регистрировать как универсальный АРТ")

    status = data.get("handover_status")
    solution = data.get("solution") if isinstance(data.get("solution"), dict) else {}
    artifacts = solution.get("source_artifacts") if isinstance(solution.get("source_artifacts"), list) else []
    artifact_ids = {normalized_id(item.get("id")) for item in artifacts if isinstance(item, dict)}

    if "АРТ-273" in artifact_ids:
        approved_274 = False
        for item in artifacts:
            if not isinstance(item, dict) or normalized_id(item.get("id")) != "АРТ-274":
                continue
            approval = str(item.get("approval_status") or "").lower()
            approved_274 = approval not in {"", "draft", "unapproved", "not_approved", "машинный прототип — не утверждено"}
        if not approved_274:
            errors.append("АРТ-273 нельзя передавать без человечески разрешённого АРТ-274")

    if "АРТ-073" in artifact_ids:
        warnings.append("АРТ-073 — реестр внутренних источников данных; проверить, что это не коллизия с АТОМ-073")

    profile = data.get("corporate_profile") if isinstance(data.get("corporate_profile"), dict) else {}
    session = data.get("session") if isinstance(data.get("session"), dict) else {}
    checks = data.get("understanding_checks") if isinstance(data.get("understanding_checks"), list) else []
    questions = data.get("questions") if isinstance(data.get("questions"), list) else []
    actions = data.get("actions") if isinstance(data.get("actions"), list) else []
    final_confirmation = data.get("human_confirmation") if isinstance(data.get("human_confirmation"), dict) else {}

    if status in FINAL_STATUSES:
        if profile.get("status") != "confirmed" or not human_evidence_ok(profile.get("confirmation")):
            errors.append("Финальный статус требует подтверждённого корпоративного профиля и доказательства подтверждения")
        if session.get("status") != "held" or not present(session.get("evidence_ref")):
            errors.append("Финальный статус требует фактически проведённой сессии и ссылки на её доказательство")

        critical_checks = [item for item in checks if isinstance(item, dict) and item.get("critical") is True]
        if not critical_checks:
            errors.append("Нет ни одной критической проверки понимания")
        for item in critical_checks:
            check_id = item.get("id", "без ИД")
            if item.get("result") != "confirmed":
                errors.append(f"Критическая тема {check_id} не подтверждена")
            if not present(item.get("receiver")) or not present(item.get("restatement")):
                errors.append(f"Для критической темы {check_id} нет получателя или обратного пересказа")
            if not human_evidence_ok(item.get("human_confirmation")):
                errors.append(f"Для критической темы {check_id} нет явного человеческого подтверждения")

        if final_confirmation.get("status") not in {"confirmed", "confirmed_with_conditions"}:
            errors.append("Финальный статус не подтверждён людьми")
        if not human_evidence_ok(final_confirmation.get("receiver")):
            errors.append("Нет явного подтверждения принимающей стороны")
        if not human_evidence_ok(final_confirmation.get("facilitator")):
            errors.append("Нет явного подтверждения человеческого фасилитатора")
        if not present(final_confirmation.get("scope")):
            errors.append("Не указана область подтверждённого понимания")
        if not present(final_confirmation.get("evidence_refs")):
            errors.append("Нет ссылок на доказательства финального подтверждения")

    for item in questions:
        if not isinstance(item, dict):
            errors.append("Элемент questions должен быть объектом")
            continue
        question_id = item.get("id", "без ИД")
        materiality = item.get("materiality")
        disposition = item.get("disposition")
        if materiality in {"critical", "material"}:
            if not present(disposition):
                errors.append(f"Существенный вопрос {question_id} не имеет судьбы")
            if item.get("owner_status") in {"proposed", "not_assigned"} and not present(item.get("checkpoint")):
                errors.append(f"У вопроса {question_id} нет принятого владельца и контрольной точки")
            if disposition in RETURN_DISPOSITIONS and not human_evidence_ok(item.get("route_confirmation")):
                errors.append(f"Маршрут существенного вопроса {question_id} не подтверждён человеком")
        if disposition == "deferred_with_owner":
            if item.get("owner_status") != "accepted" or not present(item.get("owner")) or not present(item.get("checkpoint")):
                errors.append(f"Отложенный вопрос {question_id} требует согласившегося владельца и контрольной точки")

    for item in actions:
        if not isinstance(item, dict):
            errors.append("Элемент actions должен быть объектом")
            continue
        action_id = item.get("id", "без ИД")
        action_status = item.get("status")
        if action_status in {"confirmed", "binding"}:
            if not present(item.get("owner")) or not human_evidence_ok(item.get("owner_confirmation")):
                errors.append(f"Действие {action_id} объявлено подтверждённым без согласия владельца")
        if action_status == "binding":
            if not present(item.get("system_of_record_ref")) or not present(item.get("authority_ref")):
                errors.append(f"Обязательство {action_id} не имеет системы фиксации или источника полномочия")

    acceptance = data.get("organizational_acceptance") if isinstance(data.get("organizational_acceptance"), dict) else {}
    if acceptance.get("status") != "not_recorded":
        if not human_evidence_ok(acceptance.get("confirmation")):
            errors.append("Организационное принятие указано без явного человеческого подтверждения")
        if not present(acceptance.get("authority_ref")):
            errors.append("Организационное принятие указано без источника полномочия")

    change_requests = data.get("change_requests") if isinstance(data.get("change_requests"), list) else []
    if status == "returned_for_revision":
        has_return_question = any(
            isinstance(item, dict) and item.get("disposition") in RETURN_DISPOSITIONS
            for item in questions
        )
        if not change_requests and not has_return_question:
            errors.append("returned_for_revision требует вопроса возврата или change_requests")

    if status == "ready_for_session" and session.get("status") == "held":
        warnings.append("Сессия уже проведена, но статус всё ещё ready_for_session")
    if status == "session_held_unverified" and session.get("status") != "held":
        errors.append("session_held_unverified требует session.status=held")
    if status in FINAL_STATUSES and acceptance.get("status") == "not_recorded":
        warnings.append("Передача завершена, но организационное принятие решения не фиксировалось; это допустимо и не должно выводиться автоматически")

    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("Использование: validate_handover.py <handover.json>", file=sys.stderr)
        return 2
    try:
        data = load_json(Path(sys.argv[1]))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    errors, warnings = validate(data)
    for message in errors:
        print(f"ERROR: {message}")
    for message in warnings:
        print(f"WARNING: {message}")
    if errors:
        print(f"FAILED: ошибок {len(errors)}, предупреждений {len(warnings)}")
        return 1
    print(f"OK: ошибок 0, предупреждений {len(warnings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
