#!/usr/bin/env python3
"""Проверить машинный пакет АТОМ-067.

Валидатор проверяет структуру АРТ-215–219, разделение доказательств и
предпочтений, человеческие ворота, жёсткие ограничения и минимальный
контракт чувствительности. Он не подтверждает полноту критериев и не
принимает решение за человека.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATES = {
    "qualifying",
    "draft_pending_human_contract",
    "evidence_matrix",
    "draft_pending_human_preferences",
    "calculation",
    "sensitivity",
    "draft_pending_human_decision",
    "complete",
    "blocked",
    "routed",
}
LATE_STATES = {"calculation", "sensitivity", "draft_pending_human_decision", "complete"}
METHODS = {
    "weighted_additive_value",
    "ahp",
    "topsis",
    "outranking",
    "multiattribute_utility",
    "custom",
}
DIRECTIONS = {"benefit", "cost", "target", "ordinal"}
SCALE_TYPES = {"ratio", "interval", "ordinal", "nominal", "qualitative", "probabilistic"}
EVIDENCE_STATUSES = {"known", "interval", "qualitative", "unknown"}
EVIDENCE_TYPES = {"observed", "calculated", "modeled", "expert", "estimated", "unknown"}
GATE_STATUSES = {"pass", "fail", "not_evaluated", "not_applicable"}
CLASSIFICATIONS = {
    "stable_winner",
    "stable_set",
    "fragile",
    "indistinguishable",
    "partial_order",
    "unclassified",
}
DECISION_STATUSES = {"pending", "approved", "deferred", "rejected", "return_for_evidence", "return_for_redesign"}
ROUTES = {
    "016", "041", "042", "043", "044", "045", "046", "047", "048",
    "049", "050", "051", "052", "053", "054", "055", "056", "057",
    "058", "059", "060", "061", "062", "063", "064", "065", "066",
    "068", "069", "070", "080", "085",
}
FORBIDDEN_EVIDENCE_KEYS = {"weight", "score", "utility", "value_function", "preference", "final_rank"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def nonempty(value: Any) -> bool:
    if value is None or value is False:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return True


def number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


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
        if not nonempty(obj.get(field)):
            report.error(f"{path}.{field}", "обязательное непустое поле")


def validate_art_215(data: dict[str, Any], state: str, report: Report) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], set[str]]:
    path = "art_215"
    require_fields(
        data,
        ["id", "spec_version", "decision_question", "decision_context", "decision_date", "method", "method_rationale"],
        path,
        report,
    )
    if data.get("method") not in METHODS:
        report.error(f"{path}.method", f"допустимы {sorted(METHODS)}")

    owner = require_object(data, "decision_owner", path, report)
    require_fields(owner, ["role", "authority"], f"{path}.decision_owner", report)

    alternatives = require_list(data, "alternatives", path, report)
    if len(alternatives) < 2 and state not in {"qualifying", "blocked", "routed"}:
        report.error(f"{path}.alternatives", "для 067 нужны как минимум две альтернативы")
    alt_by_id: dict[str, dict[str, Any]] = {}
    for index, alt in enumerate(alternatives):
        alt_path = f"{path}.alternatives[{index}]"
        if not isinstance(alt, dict):
            report.error(alt_path, "ожидается объект")
            continue
        require_fields(alt, ["id", "version", "label"], alt_path, report)
        alt_id = str(alt.get("id", "")).strip()
        if alt_id in alt_by_id:
            report.error(f"{alt_path}.id", "дублирующий ИД альтернативы")
        elif alt_id:
            alt_by_id[alt_id] = alt

    criteria = require_list(data, "criteria", path, report)
    if not criteria and state not in {"qualifying", "blocked", "routed"}:
        report.error(f"{path}.criteria", "нужен хотя бы один критерий")
    criterion_by_id: dict[str, dict[str, Any]] = {}
    duplicate_groups: dict[str, list[str]] = {}
    for index, criterion in enumerate(criteria):
        criterion_path = f"{path}.criteria[{index}]"
        if not isinstance(criterion, dict):
            report.error(criterion_path, "ожидается объект")
            continue
        require_fields(criterion, ["id", "label", "direction", "scale_type"], criterion_path, report)
        criterion_id = str(criterion.get("id", "")).strip()
        if criterion_id in criterion_by_id:
            report.error(f"{criterion_path}.id", "дублирующий ИД критерия")
        elif criterion_id:
            criterion_by_id[criterion_id] = criterion
        if criterion.get("direction") not in DIRECTIONS:
            report.error(f"{criterion_path}.direction", f"допустимы {sorted(DIRECTIONS)}")
        if criterion.get("scale_type") not in SCALE_TYPES:
            report.error(f"{criterion_path}.scale_type", f"допустимы {sorted(SCALE_TYPES)}")
        if "compensatory" not in criterion or not isinstance(criterion.get("compensatory"), bool):
            report.error(f"{criterion_path}.compensatory", "ожидается логическое значение")
        group = criterion.get("duplicate_group")
        if nonempty(group):
            duplicate_groups.setdefault(str(group), []).append(criterion_id)
    for group, ids in duplicate_groups.items():
        weighted = [cid for cid in ids if criterion_by_id.get(cid, {}).get("compensatory") is True]
        if len(weighted) > 1 and not nonempty(data.get("double_count_rationale")):
            report.error(
                f"{path}.criteria",
                f"критерии {weighted} помечены одной duplicate_group={group} и требуют устранения двойного счёта или double_count_rationale",
            )

    gates = require_list(data, "hard_gates", path, report)
    gate_criterion_ids: set[str] = set()
    for index, gate in enumerate(gates):
        gate_path = f"{path}.hard_gates[{index}]"
        if not isinstance(gate, dict):
            report.error(gate_path, "ожидается объект")
            continue
        require_fields(gate, ["id", "criterion_id", "operator", "threshold"], gate_path, report)
        criterion_id = str(gate.get("criterion_id", "")).strip()
        if criterion_id not in criterion_by_id:
            report.error(f"{gate_path}.criterion_id", "нет соответствующего критерия")
        else:
            gate_criterion_ids.add(criterion_id)
        if gate.get("operator") not in {">=", ">", "<=", "<", "=="}:
            report.error(f"{gate_path}.operator", "допустимы >=, >, <=, <, ==")
        if state in LATE_STATES and (not nonempty(gate.get("approved_by")) or not nonempty(gate.get("approved_at"))):
            report.error(gate_path, "до расчёта жёсткие ворота требуют человеческого утверждения")

    for field in ["compensation_policy", "uncertainty_policy", "pareto_plan", "sensitivity_plan"]:
        if state not in {"qualifying", "blocked", "routed"} and not nonempty(data.get(field)):
            report.error(f"{path}.{field}", "обязательное непустое поле")

    approvals = require_object(data, "human_approvals", path, report)
    for field in ["scope", "hard_gates", "compensation_policy", "method_acceptance"]:
        if field not in approvals:
            report.error(f"{path}.human_approvals.{field}", "нет поля человеческого ворота")
        elif state in LATE_STATES and not nonempty(approvals.get(field)):
            report.error(f"{path}.human_approvals.{field}", "до расчёта требуется фактическое утверждение")
        elif not nonempty(approvals.get(field)):
            report.warn(f"{path}.human_approvals.{field}", "ожидается человеческое утверждение")

    return alt_by_id, criterion_by_id, gate_criterion_ids


def validate_art_216(
    data: dict[str, Any],
    state: str,
    alternatives: dict[str, dict[str, Any]],
    criteria: dict[str, dict[str, Any]],
    gate_criteria: set[str],
    report: Report,
) -> tuple[dict[tuple[str, str], dict[str, Any]], set[str], set[str]]:
    path = "art_216"
    require_fields(data, ["id"], path, report)
    rows = require_list(data, "rows", path, report)
    by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    failed_alternatives: set[str] = set()
    unevaluated_gate_alternatives: set[str] = set()

    for index, row in enumerate(rows):
        row_path = f"{path}.rows[{index}]"
        if not isinstance(row, dict):
            report.error(row_path, "ожидается объект")
            continue
        require_fields(row, ["alternative_id", "criterion_id", "status", "evidence_type", "hard_gate_status"], row_path, report)
        alt_id = str(row.get("alternative_id", "")).strip()
        criterion_id = str(row.get("criterion_id", "")).strip()
        pair = (alt_id, criterion_id)
        if pair in by_pair:
            report.error(row_path, "дублирующая пара альтернатива × критерий")
        else:
            by_pair[pair] = row
        if alt_id not in alternatives:
            report.error(f"{row_path}.alternative_id", "нет соответствующей альтернативы АРТ-215")
        if criterion_id not in criteria:
            report.error(f"{row_path}.criterion_id", "нет соответствующего критерия АРТ-215")
        status = row.get("status")
        if status not in EVIDENCE_STATUSES:
            report.error(f"{row_path}.status", f"допустимы {sorted(EVIDENCE_STATUSES)}")
        if row.get("evidence_type") not in EVIDENCE_TYPES:
            report.error(f"{row_path}.evidence_type", f"допустимы {sorted(EVIDENCE_TYPES)}")
        gate_status = row.get("hard_gate_status")
        if gate_status not in GATE_STATUSES:
            report.error(f"{row_path}.hard_gate_status", f"допустимы {sorted(GATE_STATUSES)}")
        if criterion_id not in gate_criteria and gate_status not in {"not_applicable", None}:
            report.warn(f"{row_path}.hard_gate_status", "критерий не объявлен жёстким воротом")
        if gate_status == "fail":
            failed_alternatives.add(alt_id)
        if criterion_id in gate_criteria and gate_status == "not_evaluated":
            unevaluated_gate_alternatives.add(alt_id)

        if status == "known":
            if not number(row.get("raw_value")) and criteria.get(criterion_id, {}).get("scale_type") not in {"nominal", "qualitative"}:
                report.error(f"{row_path}.raw_value", "для known на численной шкале требуется конечное число")
            refs = row.get("source_refs")
            if not isinstance(refs, list) or not refs:
                report.error(f"{row_path}.source_refs", "для известного значения нужна ссылка на источник")
        elif status == "interval":
            uncertainty = require_object(row, "uncertainty", row_path, report)
            if not number(uncertainty.get("lower")) or not number(uncertainty.get("upper")):
                report.error(f"{row_path}.uncertainty", "для interval нужны численные lower и upper")
            elif float(uncertainty["lower"]) > float(uncertainty["upper"]):
                report.error(f"{row_path}.uncertainty", "lower не может быть больше upper")
        elif status == "unknown":
            if row.get("raw_value") is not None:
                report.error(f"{row_path}.raw_value", "unknown не должен содержать подставленное значение")
            if not nonempty(row.get("missing_reason")):
                report.error(f"{row_path}.missing_reason", "для unknown нужна причина пропуска")

        if not isinstance(row.get("comparable"), bool):
            report.error(f"{row_path}.comparable", "ожидается логическое значение")
        forbidden = FORBIDDEN_EVIDENCE_KEYS.intersection(row.keys())
        if forbidden:
            report.error(row_path, f"АРТ-216 не должен содержать нормативные поля {sorted(forbidden)}")

    if state in LATE_STATES:
        for alt_id in alternatives:
            for criterion_id in criteria:
                if (alt_id, criterion_id) not in by_pair:
                    report.error(f"{path}.rows", f"нет пары {alt_id} × {criterion_id}")
    return by_pair, failed_alternatives, unevaluated_gate_alternatives


def validate_art_217(
    data: dict[str, Any],
    state: str,
    criteria: dict[str, dict[str, Any]],
    method: str,
    report: Report,
) -> dict[str, dict[str, Any]]:
    path = "art_217"
    require_fields(data, ["id", "preference_version"], path, report)
    owner = require_object(data, "owner", path, report)
    if state in LATE_STATES:
        require_fields(owner, ["role", "authority"], f"{path}.owner", report)
    prefs = require_list(data, "criteria_preferences", path, report)
    pref_by_criterion: dict[str, dict[str, Any]] = {}
    for index, pref in enumerate(prefs):
        pref_path = f"{path}.criteria_preferences[{index}]"
        if not isinstance(pref, dict):
            report.error(pref_path, "ожидается объект")
            continue
        require_fields(pref, ["criterion_id", "elicitation_basis"], pref_path, report)
        criterion_id = str(pref.get("criterion_id", "")).strip()
        if criterion_id not in criteria:
            report.error(f"{pref_path}.criterion_id", "нет соответствующего критерия АРТ-215")
        if criterion_id in pref_by_criterion:
            report.error(f"{pref_path}.criterion_id", "дублирующее предпочтение по критерию")
        elif criterion_id:
            pref_by_criterion[criterion_id] = pref
        if "compensatory" not in pref or not isinstance(pref.get("compensatory"), bool):
            report.error(f"{pref_path}.compensatory", "ожидается логическое значение")
        if pref.get("compensatory") is True:
            if not number(pref.get("weight")) or float(pref["weight"]) < 0:
                report.error(f"{pref_path}.weight", "нужен неотрицательный численный вес")
            value_function = require_object(pref, "value_function", pref_path, report)
            if value_function.get("type") == "linear":
                if not number(value_function.get("lower")) or not number(value_function.get("upper")):
                    report.error(f"{pref_path}.value_function", "для linear нужны численные lower и upper")
                elif float(value_function["lower"]) == float(value_function["upper"]):
                    report.error(f"{pref_path}.value_function", "lower и upper не могут совпадать")
            elif not nonempty(value_function.get("type")):
                report.error(f"{pref_path}.value_function.type", "нужен тип функции")
            weight_range = pref.get("weight_range")
            if not isinstance(weight_range, list) or len(weight_range) != 2 or not all(number(x) for x in weight_range):
                report.error(f"{pref_path}.weight_range", "нужен диапазон [lower, upper]")
            elif float(weight_range[0]) > float(weight_range[1]):
                report.error(f"{pref_path}.weight_range", "нижняя граница больше верхней")
            elif number(pref.get("weight")) and not float(weight_range[0]) <= float(pref["weight"]) <= float(weight_range[1]):
                report.error(f"{pref_path}.weight_range", "базовый вес вне утверждённого диапазона")

    if state in LATE_STATES:
        for criterion_id, criterion in criteria.items():
            if criterion.get("compensatory") is True and criterion_id not in pref_by_criterion:
                report.error(f"{path}.criteria_preferences", f"нет предпочтения для компенсируемого критерия {criterion_id}")

    if method == "weighted_additive_value":
        weights = [float(p["weight"]) for p in pref_by_criterion.values() if p.get("compensatory") is True and number(p.get("weight"))]
        if weights and not math.isclose(sum(weights), 1.0, rel_tol=1e-7, abs_tol=1e-7):
            report.error(f"{path}.criteria_preferences", f"для аддитивной модели сумма весов должна быть 1, получено {sum(weights):.12g}")

    if state in {"calculation", "sensitivity", "draft_pending_human_decision", "complete"}:
        if not nonempty(data.get("approved_by")) or not nonempty(data.get("approved_at")):
            report.error(path, "для расчёта требуется фактическое человеческое утверждение АРТ-217")
    elif not nonempty(data.get("approved_by")):
        report.warn(f"{path}.approved_by", "ожидается человеческое утверждение")
    return pref_by_criterion


def validate_art_218(
    data: dict[str, Any],
    state: str,
    alternatives: dict[str, dict[str, Any]],
    failed: set[str],
    unevaluated: set[str],
    report: Report,
) -> None:
    path = "art_218"
    require_fields(data, ["id"], path, report)
    baseline = data.get("baseline")
    if state in {"sensitivity", "draft_pending_human_decision", "complete"} and not isinstance(baseline, dict):
        report.error(f"{path}.baseline", "ожидается объект базового расчёта")
        baseline = {}
    if isinstance(baseline, dict):
        ranking = baseline.get("ranking", [])
        if ranking and not isinstance(ranking, list):
            report.error(f"{path}.baseline.ranking", "ожидается список")
        elif isinstance(ranking, list):
            ranked_ids = []
            for item in ranking:
                alt_id = item.get("alternative_id") if isinstance(item, dict) else item
                if alt_id:
                    ranked_ids.append(str(alt_id))
            for alt_id in ranked_ids:
                if alt_id not in alternatives:
                    report.error(f"{path}.baseline.ranking", f"неизвестная альтернатива {alt_id}")
                if alt_id in failed:
                    report.error(f"{path}.baseline.ranking", f"вариант {alt_id} провалил жёсткий критерий")
                if alt_id in unevaluated:
                    report.error(f"{path}.baseline.ranking", f"вариант {alt_id} имеет неоценённое жёсткое условие")

    scenarios = data.get("sensitivity_scenarios")
    if state in {"draft_pending_human_decision", "complete"} and (not isinstance(scenarios, list) or not scenarios):
        report.error(f"{path}.sensitivity_scenarios", "базовый рейтинг без чувствительности неполон")
    classification = data.get("classification")
    if classification not in CLASSIFICATIONS:
        report.error(f"{path}.classification", f"допустимы {sorted(CLASSIFICATIONS)}")
    if state == "complete" and classification == "unclassified":
        report.error(f"{path}.classification", "для complete нужна честная классификация результата")
    if state == "complete" and not nonempty(data.get("robustness_scope")):
        report.error(f"{path}.robustness_scope", "нужно описать утверждённую область вывода об устойчивости")


def validate_art_219(data: dict[str, Any], state: str, report: Report) -> None:
    path = "art_219"
    require_fields(data, ["id"], path, report)
    if data.get("not_independent_evidence") is not True:
        report.error(f"{path}.not_independent_evidence", "должно быть true")
    if data.get("not_final_recommendation") is not True:
        report.error(f"{path}.not_final_recommendation", "должно быть true")
    routes = data.get("routes")
    if not isinstance(routes, list):
        report.error(f"{path}.routes", "ожидается список")
    else:
        for index, route in enumerate(routes):
            atom = route.get("atom") if isinstance(route, dict) else route
            if str(atom) not in ROUTES:
                report.error(f"{path}.routes[{index}]", f"неизвестный маршрут {atom}")
    decision = require_object(data, "human_decision", path, report)
    status = decision.get("status")
    if status not in DECISION_STATUSES:
        report.error(f"{path}.human_decision.status", f"допустимы {sorted(DECISION_STATUSES)}")
    if state == "complete":
        if status == "pending":
            report.error(f"{path}.human_decision.status", "complete невозможен при pending")
        require_fields(decision, ["approved_by", "recorded_at", "rationale"], f"{path}.human_decision", report)
        require_fields(data, ["summary", "preference_result"], path, report)


def validate(package: dict[str, Any]) -> Report:
    report = Report()
    if package.get("atom_id") != "067":
        report.error("atom_id", "ожидается '067'")
    state = package.get("state")
    if state not in ALLOWED_STATES:
        report.error("state", f"допустимы {sorted(ALLOWED_STATES)}")
        state = "qualifying"
    require_fields(package, ["decision_id", "model_version"], "$", report)

    art_215 = require_object(package, "art_215", "$", report)
    alternatives, criteria, gate_criteria = validate_art_215(art_215, state, report)
    art_216 = require_object(package, "art_216", "$", report)
    _, failed, unevaluated = validate_art_216(art_216, state, alternatives, criteria, gate_criteria, report)
    art_217 = require_object(package, "art_217", "$", report)
    validate_art_217(art_217, state, criteria, str(art_215.get("method", "")), report)
    art_218 = require_object(package, "art_218", "$", report)
    validate_art_218(art_218, state, alternatives, failed, unevaluated, report)
    art_219 = require_object(package, "art_219", "$", report)
    validate_art_219(art_219, state, report)

    if alternatives and len(failed) == len(alternatives):
        report.warn("art_216", "все альтернативы провалили жёсткие ворота; маршрутизировать в 041–057 или на человеческий пересмотр")
    admissible = set(alternatives) - failed - unevaluated
    if len(admissible) < 2 and state in LATE_STATES:
        report.warn("art_218", "после ворот осталось менее двух полностью допустимых вариантов; взвешенное ранжирование может быть не нужно")
    return report


def main() -> int:
    if len(sys.argv) != 2:
        print("Использование: validate_mcda_package.py <mcda-package.json>", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        package = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2
    if not isinstance(package, dict):
        print("Корень JSON должен быть объектом", file=sys.stderr)
        return 2

    report = validate(package)
    for message in report.errors:
        print(f"ERROR: {message}")
    for message in report.warnings:
        print(f"WARNING: {message}")
    print(f"Ошибок: {len(report.errors)}; предупреждений: {len(report.warnings)}")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
