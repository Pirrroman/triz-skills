#!/usr/bin/env python3
"""Validate a machine-readable ATOM-026 Delphi-panel package."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PACKAGE_STATUSES = {
    "qualifying",
    "blocked_not_delphi",
    "designing_spec",
    "pending_human_panel_approval",
    "drafting_round",
    "awaiting_human_distribution",
    "awaiting_round_responses",
    "processing_round",
    "pending_human_feedback_approval",
    "evaluating_stop",
    "pending_human_release",
    "ready_for_synthesis",
    "skipped_not_applicable",
    "blocked",
}
VARIANTS = {"classic_open", "modified"}
ROUND_TYPES = {"open_generation", "rating"}
APPROVAL_STATUSES = {"approved", "pending", "rejected", "not_applicable"}
RESULT_STATUSES = {
    "consensus",
    "partial_or_conditional_consensus",
    "stable_disagreement",
    "unstable",
    "insufficient_responses",
}
REQUIRED_CHECKPOINTS = {"method_and_scope", "panel_and_design", "stopping_and_release"}
NUMERIC_ROUTES = {"030", "031", "032", "033", "034", "035", "038", "039", "079", "081", "082", "083"}
ALLOWED_ROUTES = NUMERIC_ROUTES | {
    "016", "017", "021", "022", "024", "025", "041", "042", "043", "044", "045",
    "049", "050", "051", "054", "055", "056", "058", "059", "062", "078", "080", "084", "088",
}
GUARDRAILS_FALSE = {
    "synthetic_experts_created",
    "synthetic_responses_created",
    "autonomous_expert_communication",
    "consensus_presented_as_truth",
    "population_representativeness_claimed",
    "deep_qualitative_analysis_performed",
    "post_hoc_rule_selection",
    "minority_suppressed",
}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")


def is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def mapping(value: Any, path: str, report: Report) -> dict[str, Any]:
    if not isinstance(value, dict):
        report.error(path, "ожидался объект")
        return {}
    return value


def array(value: Any, path: str, report: Report) -> list[Any]:
    if not isinstance(value, list):
        report.error(path, "ожидался массив")
        return []
    return value


def require_keys(obj: dict[str, Any], path: str, fields: list[str], report: Report) -> None:
    for field in fields:
        if field not in obj:
            report.error(f"{path}.{field}", "обязательное поле отсутствует")


def require_fields(obj: dict[str, Any], path: str, fields: list[str], report: Report) -> None:
    for field in fields:
        if field not in obj or obj[field] in (None, "", []):
            report.error(f"{path}.{field}", "обязательное поле отсутствует или пусто")


def unique_ids(items: list[Any], path: str, key: str, report: Report) -> set[str]:
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        identifier = item.get(key)
        if not is_text(identifier):
            report.error(f"{path}[{index}].{key}", "обязательный идентификатор отсутствует")
        elif str(identifier) in seen:
            report.error(f"{path}[{index}].{key}", f"дублирующийся идентификатор {identifier!r}")
        else:
            seen.add(str(identifier))
    return seen


def validate_assignment(value: Any, ready: bool, report: Report) -> None:
    obj = mapping(value, "$.research_assignment", report)
    if not obj:
        if ready:
            report.error("$.research_assignment", "готовый пакет требует АРТ-001")
        return
    require_fields(
        obj,
        "$.research_assignment",
        ["artifact_id", "id", "version", "research_question", "dependent_decision", "scope", "target_judgement"],
        report,
    )
    if obj.get("artifact_id") != "АРТ-001":
        report.error("$.research_assignment.artifact_id", "ожидалось АРТ-001")
    if ready and obj.get("delphi_needed") is not True:
        report.error("$.research_assignment.delphi_needed", "готовый пакет должен подтверждать применимость Дельфи")


def validate_inputs(value: Any, ready: bool, report: Report) -> set[str]:
    items = array(value, "$.input_artifacts", report)
    types: set[str] = set()
    for index, item_value in enumerate(items):
        path = f"$.input_artifacts[{index}]"
        item = mapping(item_value, path, report)
        require_fields(item, path, ["id", "artifact_type", "version", "status", "reference"], report)
        artifact_type = str(item.get("artifact_type", ""))
        types.add(artifact_type)
        if item.get("use_permitted") is False:
            report.error(f"{path}.use_permitted", "запрещённый вход нельзя использовать")
    unique_ids(items, "$.input_artifacts", "id", report)
    if ready and "АРТ-001" not in types:
        report.error("$.input_artifacts", "для выпуска требуется АРТ-001")
    return types


def validate_art064(value: Any, ready: bool, status: str, report: Report) -> tuple[str, str]:
    obj = mapping(value, "$.art_064", report)
    if not obj:
        if ready or status not in {"qualifying", "blocked_not_delphi", "skipped_not_applicable", "blocked"}:
            report.error("$.art_064", "текущее состояние требует АРТ-064")
        return "", ""
    fields = [
        "artifact_id", "id", "version", "question", "target_result", "variant", "expertise_areas",
        "inclusion_criteria", "exclusion_criteria", "diversity_dimensions", "panel_profile", "panel_gaps",
        "conflict_of_interest_rules", "roles", "communication_rules", "consent_rules", "anonymity_rules",
        "contact_key_stored_separately", "round_plan", "element_provenance", "scale_types",
        "open_response_rules", "group_response_measures", "consensus_rule", "stability_rule", "feedback_rule",
        "element_change_rules", "missing_and_attrition_rules", "stopping_rule", "ethics_constraints",
        "criteria_defined_before_final_review", "approval_status",
    ]
    require_fields(obj, "$.art_064", fields, report)
    if obj.get("artifact_id") != "АРТ-064":
        report.error("$.art_064.artifact_id", "ожидалось АРТ-064")
    if obj.get("variant") not in VARIANTS:
        report.error("$.art_064.variant", f"ожидался один из {sorted(VARIANTS)}")
    for key in (
        "expertise_areas", "inclusion_criteria", "diversity_dimensions", "round_plan", "scale_types",
        "group_response_measures", "ethics_constraints",
    ):
        if not isinstance(obj.get(key), list) or not obj.get(key):
            report.error(f"$.art_064.{key}", "ожидался непустой массив")
    if obj.get("contact_key_stored_separately") is not True:
        report.error("$.art_064.contact_key_stored_separately", "контактный ключ должен храниться отдельно")
    if obj.get("criteria_defined_before_final_review") is not True:
        report.error("$.art_064.criteria_defined_before_final_review", "критерии нужно задать до финального просмотра")
    approval = obj.get("approval_status")
    if approval not in APPROVAL_STATUSES:
        report.error("$.art_064.approval_status", "недопустимый статус утверждения")
    if status not in {"qualifying", "designing_spec", "pending_human_panel_approval", "blocked_not_delphi", "blocked"} and approval != "approved":
        report.error("$.art_064.approval_status", "запуск туров требует утверждённого АРТ-064")

    stopping = mapping(obj.get("stopping_rule"), "$.art_064.stopping_rule", report)
    require_fields(stopping, "$.art_064.stopping_rule", ["method", "criteria", "defined_before_rounds"], report)
    if stopping.get("method") == "consensus_only":
        report.error("$.art_064.stopping_rule.method", "consensus_only запрещён как универсальное правило")
    criteria = array(stopping.get("criteria"), "$.art_064.stopping_rule.criteria", report)
    if ready and not criteria:
        report.error("$.art_064.stopping_rule.criteria", "нужны явные критерии остановки")
    if stopping.get("defined_before_rounds") is not True:
        report.error("$.art_064.stopping_rule.defined_before_rounds", "правило остановки должно быть предварительным")
    if ready and not any(
        str(item) in {"stability", "goal_adequacy", "max_rounds", "marginal_value", "panel_sufficiency"}
        for item in criteria
    ):
        report.error("$.art_064.stopping_rule.criteria", "кроме согласия нужен хотя бы один дополнительный критерий")
    return str(obj.get("id", "")), str(obj.get("version", ""))


def validate_panel(value: Any, ready: bool, report: Report) -> set[str]:
    items = array(value, "$.panel", report)
    for index, item_value in enumerate(items):
        path = f"$.panel[{index}]"
        item = mapping(item_value, path, report)
        require_fields(
            item,
            path,
            ["expert_id", "expertise_profile", "inclusion_basis", "perspective", "conflict_status", "consent_status"],
            report,
        )
        if item.get("identity_in_analytic_data") is not False:
            report.error(f"{path}.identity_in_analytic_data", "в аналитике допустим только псевдонимный ИД")
        if ready and item.get("consent_status") != "confirmed":
            report.error(f"{path}.consent_status", "готовый пакет требует подтверждённого согласия")
    ids = unique_ids(items, "$.panel", "expert_id", report)
    if ready and len(ids) < 2:
        report.error("$.panel", "коллективная панель требует минимум двух реальных участников")
    return ids


def validate_rounds(
    value: Any, ready: bool, art064_id: str, panel_ids: set[str], report: Report
) -> tuple[dict[str, int], set[str], set[str]]:
    rounds = array(value, "$.rounds", report)
    round_numbers: set[int] = set()
    rating_groups: Counter[str] = Counter()
    comparison_signatures: dict[str, tuple[tuple[str, str, str, str], ...]] = {}
    art065_ids: set[str] = set()
    real_export_refs: set[str] = set()
    previous_number = 0
    for index, round_value in enumerate(rounds):
        path = f"$.rounds[{index}]"
        obj = mapping(round_value, path, report)
        require_fields(
            obj,
            path,
            [
                "number", "round_type", "art_065", "human_release_status", "distributed_by",
                "closed_status", "response_source", "real_response_export_ref", "analysis_ref", "feedback",
            ],
            report,
        )
        number = obj.get("number")
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            report.error(f"{path}.number", "ожидалось положительное целое")
            number = 0
        elif number in round_numbers:
            report.error(f"{path}.number", "дублирующийся номер тура")
        elif number <= previous_number:
            report.error(f"{path}.number", "туры должны быть упорядочены по возрастанию")
        round_numbers.add(number)
        previous_number = number

        round_type = obj.get("round_type")
        if round_type not in ROUND_TYPES:
            report.error(f"{path}.round_type", f"ожидался один из {sorted(ROUND_TYPES)}")
        comparison_group = obj.get("comparison_group")
        if round_type == "rating":
            if not is_text(comparison_group):
                report.error(f"{path}.comparison_group", "оценочный тур требует группу сопоставимости")
            else:
                rating_groups[str(comparison_group)] += 1

        art065 = mapping(obj.get("art_065"), f"{path}.art_065", report)
        require_fields(art065, f"{path}.art_065", ["artifact_id", "id", "version", "art_064_ref", "items", "change_log"], report)
        if art065.get("artifact_id") != "АРТ-065":
            report.error(f"{path}.art_065.artifact_id", "ожидалось АРТ-065")
        if art064_id and art065.get("art_064_ref") != art064_id:
            report.error(f"{path}.art_065.art_064_ref", "ссылка должна вести на текущий АРТ-064")
        if is_text(art065.get("id")):
            if str(art065["id"]) in art065_ids:
                report.error(f"{path}.art_065.id", "ИД инструмента тура должен быть уникальным")
            art065_ids.add(str(art065["id"]))
        items = array(art065.get("items"), f"{path}.art_065.items", report)
        if ready and not items:
            report.error(f"{path}.art_065.items", "завершённый тур требует элементы")
        for item_index, item_value in enumerate(items):
            item_path = f"{path}.art_065.items[{item_index}]"
            item = mapping(item_value, item_path, report)
            require_fields(item, item_path, ["item_id", "version", "wording", "scale", "origin_refs", "missing_code"], report)

        if round_type == "rating" and is_text(comparison_group):
            signature = tuple(
                sorted(
                    (
                        str(item.get("item_id", "")),
                        str(item.get("version", "")),
                        str(item.get("wording", "")),
                        str(item.get("scale", "")),
                    )
                    for item in items
                    if isinstance(item, dict)
                )
            )
            group = str(comparison_group)
            if group in comparison_signatures and signature != comparison_signatures[group]:
                report.error(
                    f"{path}.comparison_group",
                    "туры одной группы сопоставимости должны иметь одинаковые ИД/версии/формулировки/шкалы элементов",
                )
            else:
                comparison_signatures[group] = signature

        if obj.get("human_release_status") != "approved":
            report.error(f"{path}.human_release_status", "фактический тур должен быть утверждён человеком")
        if str(obj.get("distributed_by", "")).lower() != "human":
            report.error(f"{path}.distributed_by", "публикацию и коммуникацию выполняет человек")
        if ready and obj.get("closed_status") != "closed":
            report.error(f"{path}.closed_status", "готовый пакет требует закрытых туров")
        if obj.get("response_source") != "real_human_responses":
            report.error(f"{path}.response_source", "допустимы только реальные ответы экспертов")
        if is_text(obj.get("real_response_export_ref")):
            real_export_refs.add(str(obj["real_response_export_ref"]))

        feedback = mapping(obj.get("feedback"), f"{path}.feedback", report)
        require_keys(
            feedback,
            f"{path}.feedback",
            ["based_on_actual_responses", "human_approval_status", "identity_risk_status", "published_by"],
            report,
        )
        if number > 1 and feedback.get("based_on_actual_responses") is not True:
            report.error(f"{path}.feedback.based_on_actual_responses", "повторный тур требует обратную связь из фактических ответов")
        if number > 1 and feedback.get("human_approval_status") != "approved":
            report.error(f"{path}.feedback.human_approval_status", "обратная связь повторного тура требует человеческой проверки")
        if feedback.get("published_by") not in {"human", "not_applicable"}:
            report.error(f"{path}.feedback.published_by", "обратную связь публикует человек")

        respondent_ids = obj.get("respondent_expert_ids", [])
        if respondent_ids is not None:
            for expert_id in array(respondent_ids, f"{path}.respondent_expert_ids", report):
                if str(expert_id) not in panel_ids:
                    report.error(f"{path}.respondent_expert_ids", f"неизвестный псевдоним {expert_id!r}")

    if ready:
        if not rounds:
            report.error("$.rounds", "готовый пакет требует фактические туры")
        if not any(count >= 2 for count in rating_groups.values()):
            report.error("$.rounds", "нужны минимум два сопоставимых оценочных тура")
    return dict(rating_groups), art065_ids, real_export_refs


def validate_art066(
    value: Any, ready: bool, rating_groups: dict[str, int], real_exports: set[str], report: Report
) -> tuple[str, set[str]]:
    obj = mapping(value, "$.art_066", report)
    if not obj:
        if ready:
            report.error("$.art_066", "готовый пакет требует АРТ-066")
        return "", set()
    require_fields(
        obj,
        "$.art_066",
        [
            "artifact_id", "id", "version", "register_ref", "raw_export_refs", "contact_key_stored_separately",
            "response_source", "transformations", "quality_checks", "attrition_by_round", "item_results",
        ],
        report,
    )
    if obj.get("artifact_id") != "АРТ-066":
        report.error("$.art_066.artifact_id", "ожидалось АРТ-066")
    if obj.get("contact_key_stored_separately") is not True:
        report.error("$.art_066.contact_key_stored_separately", "контактный ключ должен храниться отдельно")
    if obj.get("response_source") != "real_human_responses":
        report.error("$.art_066.response_source", "реестр должен происходить из реальных ответов")
    raw_refs = {str(value) for value in array(obj.get("raw_export_refs"), "$.art_066.raw_export_refs", report)}
    if ready and real_exports - raw_refs:
        report.error("$.art_066.raw_export_refs", f"не зарегистрированы выгрузки туров: {sorted(real_exports - raw_refs)}")
    if ready and not obj.get("attrition_by_round"):
        report.error("$.art_066.attrition_by_round", "выбытие должно быть показано по турам")
    result_groups: set[str] = set()
    for index, item_value in enumerate(array(obj.get("item_results"), "$.art_066.item_results", report)):
        path = f"$.art_066.item_results[{index}]"
        item = mapping(item_value, path, report)
        require_fields(
            item,
            path,
            [
                "item_id", "comparison_group", "status", "consensus_status", "stability_status",
                "effective_n_by_round", "source_rounds", "transformation_refs",
            ],
            report,
        )
        group = str(item.get("comparison_group", ""))
        result_groups.add(group)
        if item.get("status") not in RESULT_STATUSES:
            report.error(f"{path}.status", f"недопустимый статус; ожидался один из {sorted(RESULT_STATUSES)}")
        if ready and rating_groups.get(group, 0) < 2:
            report.error(f"{path}.comparison_group", "итоговый элемент требует минимум два сопоставимых оценочных тура")
        if not isinstance(item.get("effective_n_by_round"), dict) or not item.get("effective_n_by_round"):
            report.error(f"{path}.effective_n_by_round", "нужно эффективное число ответов по турам")
    if ready and not result_groups:
        report.error("$.art_066.item_results", "готовый пакет требует результаты элементов")
    return str(obj.get("id", "")), result_groups


def validate_art067(
    value: Any, ready: bool, art064_id: str, art065_ids: set[str], art066_id: str, groups: set[str], report: Report
) -> str:
    obj = mapping(value, "$.art_067", report)
    if not obj:
        if ready:
            report.error("$.art_067", "готовый пакет требует АРТ-067")
        return ""
    fields = [
        "artifact_id", "id", "version", "art_064_ref", "art_065_refs", "art_066_ref", "panel_coverage",
        "invitations_and_participation", "instrument_history", "feedback_history", "result_groups",
        "arguments_by_position", "sensitivity", "limitations", "conflicts_of_interest",
        "unresolved_factual_questions", "epistemic_separation", "release_status",
    ]
    require_fields(obj, "$.art_067", fields, report)
    if obj.get("artifact_id") != "АРТ-067":
        report.error("$.art_067.artifact_id", "ожидалось АРТ-067")
    if art064_id and obj.get("art_064_ref") != art064_id:
        report.error("$.art_067.art_064_ref", "ссылка должна вести на АРТ-064")
    refs = {str(ref) for ref in array(obj.get("art_065_refs"), "$.art_067.art_065_refs", report)}
    if ready and art065_ids - refs:
        report.error("$.art_067.art_065_refs", f"не включены инструменты туров: {sorted(art065_ids - refs)}")
    if art066_id and obj.get("art_066_ref") != art066_id:
        report.error("$.art_067.art_066_ref", "ссылка должна вести на АРТ-066")
    package_groups = {str(item.get("comparison_group")) for item in array(obj.get("result_groups"), "$.art_067.result_groups", report) if isinstance(item, dict)}
    if ready and groups - package_groups:
        report.error("$.art_067.result_groups", f"не отражены группы результатов: {sorted(groups - package_groups)}")
    separation = mapping(obj.get("epistemic_separation"), "$.art_067.epistemic_separation", report)
    for key in ("expert_judgement", "external_fact", "probability", "researcher_interpretation", "recommendation"):
        if key not in separation:
            report.error(f"$.art_067.epistemic_separation.{key}", "нужно явное разделение эпистемических статусов")
    if ready and obj.get("release_status") != "approved":
        report.error("$.art_067.release_status", "готовый пакет требует утверждённого выпуска")
    return str(obj.get("id", ""))


def validate_art018(value: Any, art066_id: str, report: Report) -> bool:
    if value is None:
        return False
    obj = mapping(value, "$.derived_art_018", report)
    require_fields(
        obj,
        "$.derived_art_018",
        [
            "artifact_id", "id", "version", "source_artifact_ref", "role", "dataset_ref",
            "unit_of_observation", "variable_dictionary", "missing_codes", "transformation_ref",
            "rights", "checksum_or_version",
        ],
        report,
    )
    if obj.get("artifact_id") != "АРТ-018":
        report.error("$.derived_art_018.artifact_id", "ожидалось АРТ-018")
    if art066_id and obj.get("source_artifact_ref") != art066_id:
        report.error("$.derived_art_018.source_artifact_ref", "производный набор должен ссылаться на АРТ-066")
    if obj.get("role") != "analytic_sample":
        report.error("$.derived_art_018.role", "ожидалась роль analytic_sample")
    return True


def validate_human_decisions(value: Any, ready: bool, report: Report) -> None:
    items = array(value, "$.human_decisions", report)
    statuses: dict[str, str] = {}
    for index, item_value in enumerate(items):
        path = f"$.human_decisions[{index}]"
        item = mapping(item_value, path, report)
        require_fields(item, path, ["checkpoint", "status", "actor", "decision_ref"], report)
        checkpoint = str(item.get("checkpoint", ""))
        if checkpoint in statuses:
            report.error(f"{path}.checkpoint", "дублирующаяся контрольная точка")
        statuses[checkpoint] = str(item.get("status", ""))
    if ready:
        for checkpoint in REQUIRED_CHECKPOINTS:
            if statuses.get(checkpoint) != "approved":
                report.error("$.human_decisions", f"контрольная точка {checkpoint!r} должна быть approved")


def validate_routing(value: Any, art018_present: bool, ready: bool, art067_id: str, art066_id: str, report: Report) -> None:
    items = array(value, "$.routing", report)
    for index, item_value in enumerate(items):
        path = f"$.routing[{index}]"
        item = mapping(item_value, path, report)
        require_fields(item, path, ["atom", "basis", "input_artifact"], report)
        atom = str(item.get("atom", "")).zfill(3)
        if atom not in ALLOWED_ROUTES:
            report.error(f"{path}.atom", f"неподдерживаемый маршрут {atom!r}")
        input_artifact = str(item.get("input_artifact", ""))
        if atom == "078" and input_artifact not in {"АРТ-066", art066_id}:
            report.error(f"{path}.input_artifact", "078 должен получать АРТ-066/его экземпляр")
        if atom == "080" and input_artifact not in {"АРТ-067", art067_id}:
            report.error(f"{path}.input_artifact", "080 должен получать АРТ-067/его экземпляр")
        if atom in NUMERIC_ROUTES and not art018_present:
            report.error(path, f"маршрут в {atom} требует производный АРТ-018")
    if ready and not items:
        report.warn("$.routing", "готовый пакет не содержит явного следующего маршрута")


def validate_playbook(value: Any, ready: bool, report: Report) -> None:
    obj = mapping(value, "$.playbook_context", report)
    if not obj:
        return
    playbook = obj.get("playbook")
    if playbook in (None, "", "standalone"):
        return
    if playbook == "PB-002":
        if obj.get("node") != "PB2-N022":
            report.error("$.playbook_context.node", "для PB-002 ожидался PB2-N022")
        if obj.get("obligation") != "CONDITIONAL":
            report.error("$.playbook_context.obligation", "узел АТОМА-026 в PB-002 условный")
        if ready and obj.get("next_node") != "PB2-N026":
            report.error("$.playbook_context.next_node", "после ветви DELPHI ожидался PB2-N026/080")
    elif playbook == "PB-003":
        if obj.get("node") != "PB3-N027":
            report.error("$.playbook_context.node", "для PB-003 ожидался PB3-N027")
        if obj.get("obligation") != "CONDITIONAL":
            report.error("$.playbook_context.obligation", "узел АТОМА-026 в PB-003 условный")
        if ready and obj.get("next_node") not in {"PB3-N033", "PB3-N034"}:
            report.error("$.playbook_context.next_node", "ожидался PB3-N033/080 либо PB3-N034/088")
    elif playbook == "PB-001":
        report.error("$.playbook_context.playbook", "в PB-001 v1.14 нет отдельного узла АТОМА-026; сначала пересобрать маршрут через 016")
    else:
        report.warn("$.playbook_context.playbook", "неизвестный плейбук; проверить его контракт вручную")


def validate_guardrails(value: Any, report: Report) -> None:
    obj = mapping(value, "$.guardrails", report)
    require_keys(obj, "$.guardrails", sorted(GUARDRAILS_FALSE), report)
    for field in GUARDRAILS_FALSE:
        if obj.get(field) is not False:
            report.error(f"$.guardrails.{field}", "должно быть false")


def validate(data: Any) -> Report:
    report = Report()
    root = mapping(data, "$", report)
    if not root:
        return report
    require_keys(
        root,
        "$",
        [
            "atom", "atom_version", "package_status", "research_assignment", "input_artifacts", "art_064",
            "panel", "rounds", "art_066", "art_067", "derived_art_018", "human_decisions", "routing",
            "playbook_context", "guardrails", "limitations", "blockers",
        ],
        report,
    )
    if str(root.get("atom")) != "026":
        report.error("$.atom", "ожидалось значение '026'")
    if str(root.get("atom_version")) != "0.3":
        report.error("$.atom_version", "валидатор рассчитан на версию '0.3'")
    status = root.get("package_status")
    if status not in PACKAGE_STATUSES:
        report.error("$.package_status", f"недопустимый статус {status!r}")
        status = "blocked"
    ready = status == "ready_for_synthesis"

    validate_assignment(root.get("research_assignment"), ready, report)
    validate_inputs(root.get("input_artifacts"), ready, report)
    art064_id, _ = validate_art064(root.get("art_064"), ready, str(status), report)
    panel_ids = validate_panel(root.get("panel"), ready, report)
    rating_groups, art065_ids, real_exports = validate_rounds(
        root.get("rounds"), ready, art064_id, panel_ids, report
    )
    art066_id, groups = validate_art066(root.get("art_066"), ready, rating_groups, real_exports, report)
    art067_id = validate_art067(
        root.get("art_067"), ready, art064_id, art065_ids, art066_id, groups, report
    )
    art018_present = validate_art018(root.get("derived_art_018"), art066_id, report)
    validate_human_decisions(root.get("human_decisions"), ready, report)
    validate_routing(root.get("routing"), art018_present, ready, art067_id, art066_id, report)
    validate_playbook(root.get("playbook_context"), ready, report)
    validate_guardrails(root.get("guardrails"), report)

    limitations = array(root.get("limitations"), "$.limitations", report)
    blockers = array(root.get("blockers"), "$.blockers", report)
    if ready and not limitations:
        report.warn("$.limitations", "подтвердить, что ограничения действительно отсутствуют")
    if status in {"blocked_not_delphi", "blocked"} and not any(is_text(item) for item in blockers):
        report.error("$.blockers", "заблокированный пакет требует явной причины")
    if status == "skipped_not_applicable" and not blockers:
        report.warn("$.blockers", "зафиксировать основание пропуска")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="JSON-пакет АТОМА-026")
    parser.add_argument("--json", action="store_true", help="вывести отчёт валидатора как JSON")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    report = validate(data)
    payload = {"valid": not report.errors, "errors": report.errors, "warnings": report.warnings}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for message in report.errors:
            print(f"ERROR {message}")
        for message in report.warnings:
            print(f"WARNING {message}")
        print(f"VALID={str(not report.errors).lower()} ERRORS={len(report.errors)} WARNINGS={len(report.warnings)}")
    return 0 if not report.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
