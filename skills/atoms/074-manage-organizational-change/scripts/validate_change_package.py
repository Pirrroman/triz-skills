#!/usr/bin/env python3
"""Проверка структурных и человеческих ворот локального пакета АТОМ-074."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


FINAL_STATUSES = {"completed", "completed_with_conditions"}
LAUNCHED_STATUSES = {
    "approved_to_launch",
    "in_progress",
    "adoption_at_risk",
    "sustainment_check",
    *FINAL_STATUSES,
}
RETURN_TARGETS = {"069", "070", "071", "072", "073", "076", "evidence_check"}
HUMAN_MODES = {"human_explicit", "authorized_source"}
ADOPTION_LAYERS = {"ability", "usage", "process_adherence"}


def present(value: Any) -> bool:
    return value is not None and value != "" and value != [] and value != {}


def normalized_id(value: Any) -> str:
    text = str(value or "").upper()
    return re.sub(r"[‑–—− ]", "-", text)


def human_evidence_ok(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    return (
        value.get("mode") in HUMAN_MODES
        and present(value.get("confirmed_by"))
        and present(value.get("confirmed_at"))
        and present(value.get("evidence_ref"))
        and present(value.get("scope"))
    )


def confirmed_role(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    return (
        value.get("status") == "confirmed"
        and present(value.get("person_or_unit"))
        and present(value.get("authority_ref"))
        and human_evidence_ok(value.get("confirmation"))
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
        "package_id",
        "mode",
        "change_status",
        "solution",
        "corporate_profile",
        "change_case",
        "impacted_groups",
        "barriers",
        "governance",
        "workstreams",
        "metrics",
        "privacy",
        "routing",
        "sustainment",
        "human_confirmation",
    }
    missing = sorted(required - data.keys())
    if missing:
        errors.append("Нет обязательных полей: " + ", ".join(missing))

    if str(data.get("atom_id")) != "074":
        errors.append("atom_id должен быть строкой '074'")

    package_id = normalized_id(data.get("package_id"))
    if re.fullmatch(r"АРТ-?\d+", package_id):
        errors.append("Локальный пакет 074 нельзя регистрировать как канонический АРТ")

    status = data.get("change_status")
    solution = data.get("solution") if isinstance(data.get("solution"), dict) else {}
    profile = data.get("corporate_profile") if isinstance(data.get("corporate_profile"), dict) else {}
    change_case = data.get("change_case") if isinstance(data.get("change_case"), dict) else {}
    groups = data.get("impacted_groups") if isinstance(data.get("impacted_groups"), list) else []
    barriers = data.get("barriers") if isinstance(data.get("barriers"), list) else []
    governance = data.get("governance") if isinstance(data.get("governance"), dict) else {}
    workstreams = data.get("workstreams") if isinstance(data.get("workstreams"), list) else []
    metrics = data.get("metrics") if isinstance(data.get("metrics"), list) else []
    privacy = data.get("privacy") if isinstance(data.get("privacy"), dict) else {}
    routing = data.get("routing") if isinstance(data.get("routing"), list) else []
    sustainment = data.get("sustainment") if isinstance(data.get("sustainment"), dict) else {}
    final_confirmation = data.get("human_confirmation") if isinstance(data.get("human_confirmation"), dict) else {}

    artifacts = solution.get("source_artifacts") if isinstance(solution.get("source_artifacts"), list) else []
    artifact_ids = {normalized_id(item.get("id")) for item in artifacts if isinstance(item, dict)}
    if "АРТ-074" in artifact_ids:
        warnings.append("АРТ-074 — пакет подготовки внутренних данных; проверить коллизию с АТОМ-074")
    if "АРТ-273" in artifact_ids:
        approved_274 = any(
            isinstance(item, dict)
            and normalized_id(item.get("id")) == "АРТ-274"
            and str(item.get("approval_status") or "").lower()
            not in {"", "draft", "unapproved", "not_approved", "машинный прототип — не утверждено"}
            for item in artifacts
        )
        if not approved_274:
            errors.append("АРТ-273 нельзя использовать без человечески разрешённого АРТ-274")

    if status in LAUNCHED_STATUSES:
        if profile.get("status") != "confirmed" or not human_evidence_ok(profile.get("confirmation")):
            errors.append("Запуск/исполнение требует подтверждённого корпоративного профиля")
        if not confirmed_role(governance.get("primary_sponsor")):
            errors.append("Запуск/исполнение требует подтверждённого спонсора и источника полномочий")
        if not confirmed_role(governance.get("program_owner")):
            errors.append("Запуск/исполнение требует подтвердившего роль владельца программы")
        if not human_evidence_ok(governance.get("launch_approval")):
            errors.append("Нет явного человеческого разрешения на запуск")

    if status == "blocked_sponsorship" and confirmed_role(governance.get("primary_sponsor")):
        warnings.append("Спонсор подтверждён, но статус остаётся blocked_sponsorship; проверить актуальность")

    required_behaviors = change_case.get("required_behaviors") if isinstance(change_case.get("required_behaviors"), list) else []
    if not required_behaviors:
        errors.append("Кейс изменения не содержит требуемого нового поведения")

    group_ids: set[str] = set()
    for item in groups:
        if not isinstance(item, dict):
            errors.append("Элемент impacted_groups должен быть объектом")
            continue
        group_id = str(item.get("id") or "без ИД")
        if group_id in group_ids:
            errors.append(f"Дублируется группа {group_id}")
        group_ids.add(group_id)
        if not present(item.get("required_behaviors")) or not present(item.get("impacts")):
            errors.append(f"Для группы {group_id} не описаны поведение или воздействие")
        if item.get("confirmation_status") in {"confirmed", "confirmed_with_conditions"}:
            if not present(item.get("evidence_refs")) or not human_evidence_ok(item.get("confirmation")):
                errors.append(f"Воздействие для группы {group_id} объявлено подтверждённым без доказательства и человеческого подтверждения")

    for item in barriers:
        if not isinstance(item, dict):
            errors.append("Элемент barriers должен быть объектом")
            continue
        barrier_id = item.get("id", "без ИД")
        if present(item.get("group_id")) and str(item.get("group_id")) not in group_ids:
            errors.append(f"Барьер {barrier_id} ссылается на неизвестную группу")
        if item.get("evidence_status") == "confirmed" and not present(item.get("evidence_refs")):
            errors.append(f"Барьер {barrier_id} объявлен подтверждённым без доказательства")
        if item.get("criticality") == "critical" and item.get("disposition") not in {"resolved", "rejected"}:
            if item.get("owner_status") != "accepted" or not present(item.get("owner")):
                errors.append(f"Критический барьер {barrier_id} не имеет согласившегося владельца")
            if not present(item.get("checkpoint")):
                errors.append(f"Критический барьер {barrier_id} не имеет контрольной точки")

    for item in workstreams:
        if not isinstance(item, dict):
            errors.append("Элемент workstreams должен быть объектом")
            continue
        work_id = item.get("id", "без ИД")
        work_status = item.get("status")
        if work_status in {"confirmed", "binding", "in_progress", "done"}:
            if not present(item.get("owner")) or not human_evidence_ok(item.get("owner_confirmation")):
                errors.append(f"Рабочий поток {work_id} объявлен подтверждённым без согласия владельца")
        if work_status == "binding":
            if not present(item.get("system_of_record_ref")) or not present(item.get("authority_ref")):
                errors.append(f"Обязательство {work_id} не имеет системы фиксации или источника полномочия")
        if work_status == "done" and not present(item.get("evidence_refs")):
            errors.append(f"Рабочий поток {work_id} объявлен выполненным без доказательства")

    if privacy.get("allowed") is not True:
        if status in LAUNCHED_STATUSES:
            errors.append("Запуск/исполнение запрещён, пока privacy.allowed не подтверждён")
    if privacy.get("data_level") == "individual":
        if not present(privacy.get("policy_ref")) or not human_evidence_ok(privacy.get("confirmation")):
            errors.append("Индивидуальные данные требуют явного основания политики и человеческого подтверждения")
        warnings.append("Используются индивидуальные данные; проверить минимизацию, цель и запрет кадрового профилирования")

    for item in metrics:
        if not isinstance(item, dict):
            errors.append("Элемент metrics должен быть объектом")
            continue
        metric_id = item.get("id", "без ИД")
        if item.get("group_id") is not None and str(item.get("group_id")) not in group_ids:
            errors.append(f"Метрика {metric_id} ссылается на неизвестную группу")
        if status in FINAL_STATUSES:
            for field in ("source_ref", "period", "owner", "current_value", "evidence_ref"):
                if not present(item.get(field)):
                    errors.append(f"Финальная метрика {metric_id} не содержит {field}")
        if present(item.get("target")) and not present(item.get("target_source")):
            errors.append(f"Цель метрики {metric_id} не имеет источника")

    if status in FINAL_STATUSES:
        if not groups:
            errors.append("Финальный статус требует хотя бы одну затронутую группу")
        for item in groups:
            if not isinstance(item, dict):
                continue
            allowed_group_statuses = {"confirmed"}
            if status == "completed_with_conditions":
                allowed_group_statuses.add("confirmed_with_conditions")
            if item.get("confirmation_status") not in allowed_group_statuses:
                errors.append(f"Группа {item.get('id', 'без ИД')} не подтверждена для финального статуса")

        if status == "completed":
            for item in barriers:
                if not isinstance(item, dict):
                    continue
                if item.get("criticality") == "critical" and item.get("disposition") not in {"resolved", "rejected"}:
                    errors.append(f"Завершённое изменение содержит незакрытый критический барьер {item.get('id', 'без ИД')}")

        layers = {item.get("layer") for item in metrics if isinstance(item, dict)}
        if not layers.intersection(ADOPTION_LAYERS):
            errors.append("Финальный статус требует метрику способности/использования/соблюдения процесса")
        if "operational_outcome" not in layers:
            errors.append("Финальный статус требует метрику организационного/операционного результата")
        allowed_sustainment = {"confirmed"}
        allowed_confirmation = {"confirmed"}
        if status == "completed_with_conditions":
            allowed_sustainment.add("confirmed_with_conditions")
            allowed_confirmation.add("confirmed_with_conditions")
        if sustainment.get("status") not in allowed_sustainment:
            errors.append("Финальный статус требует подтверждённого закрепления")
        if not present(sustainment.get("observed_period")) or not present(sustainment.get("evidence_refs")):
            errors.append("Нет периода или доказательств закрепления")
        if sustainment.get("operational_owner_accepted") is not True:
            errors.append("Операционный владелец не принял ответственность")
        if not confirmed_role(governance.get("operational_owner")):
            errors.append("Нет подтверждённого операционного владельца")
        if not human_evidence_ok(sustainment.get("owner_confirmation")):
            errors.append("Передача поддержания операционному владельцу не подтверждена")
        if final_confirmation.get("status") not in allowed_confirmation:
            errors.append("Финальный статус не подтверждён человеком")
        if not present(final_confirmation.get("scope")) or not present(final_confirmation.get("evidence_refs")):
            errors.append("Нет области или доказательств финального подтверждения")
        if not human_evidence_ok(final_confirmation.get("sponsor")):
            errors.append("Нет финального подтверждения спонсора")
        if not human_evidence_ok(final_confirmation.get("program_owner")):
            errors.append("Нет финального подтверждения владельца программы")

    if status == "in_progress":
        has_execution = any(
            isinstance(item, dict) and item.get("status") in {"in_progress", "done"}
            for item in workstreams
        )
        if not has_execution:
            errors.append("in_progress требует хотя бы одного фактически начатого или выполненного рабочего потока")

    if status == "adoption_at_risk" and not any(
        isinstance(item, dict)
        and item.get("criticality") == "critical"
        and item.get("disposition") not in {"resolved", "rejected"}
        for item in barriers
    ):
        warnings.append("Статус adoption_at_risk установлен без открытого критического барьера; проверить основание")

    if status == "returned_for_revision":
        has_return = any(
            isinstance(item, dict)
            and item.get("target") in RETURN_TARGETS
            and human_evidence_ok(item.get("human_confirmation"))
            for item in routing
        )
        if not has_return:
            errors.append("returned_for_revision требует подтверждённого маршрута возврата")

    if final_confirmation.get("status") in {"paused", "stopped", "rejected"}:
        if status not in {"paused", "stopped", "returned_for_revision"}:
            warnings.append("Человеческое решение о паузе/остановке не совпадает с change_status")

    if status in FINAL_STATUSES and not any(
        isinstance(item, dict) and item.get("type") == "reinforcement" for item in workstreams
    ):
        warnings.append("Нет отдельного рабочего потока закрепления; проверить, не скрыт ли он в другом потоке")

    return errors, warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("Использование: validate_change_package.py <change-package.json>", file=sys.stderr)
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
