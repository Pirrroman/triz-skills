#!/usr/bin/env python3
"""Validate a machine-readable ATOM-072 package.

The validator focuses on the methodological invariants that are easy to
check deterministically: required artifacts, exact source links, audience
confirmation, epistemic-status preservation, caveat coverage, slide/brief
traceability, optional prototype status and the mandatory human approval gate.

Usage:
    python scripts/validate_artifacts.py path/to/package.json

Exit codes:
    0 - package passed all checks
    1 - validation errors were found
    2 - file/JSON/usage error
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable

ALLOWED_DECISIONS = {
    "можно передавать",
    "можно с условиями",
    "не передавать",
}
STATE_FOR_DECISION = {
    "можно передавать": "approved",
    "можно с условиями": "approved-with-conditions",
    "не передавать": "not-approved",
}
ALLOWED_PREAPPROVAL_STATES = {"draft", "blocked", "awaiting-human-approval"}
PROTOTYPE_STATUS = "машинный прототип — не утверждено"


class ValidationReport:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    @property
    def passed(self) -> bool:
        return not self.errors


def is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def require_mapping(container: dict[str, Any], key: str, report: ValidationReport) -> dict[str, Any]:
    value = container.get(key)
    if not isinstance(value, dict):
        report.error(f"{key}: ожидается объект")
        return {}
    return value


def require_list(container: dict[str, Any], key: str, report: ValidationReport) -> list[Any]:
    value = container.get(key)
    if not isinstance(value, list):
        report.error(f"{key}: ожидается массив")
        return []
    return value


def require_string(container: dict[str, Any], key: str, path: str, report: ValidationReport) -> str:
    value = container.get(key)
    if not is_nonempty_string(value):
        report.error(f"{path}.{key}: требуется непустая строка")
        return ""
    return value.strip()


def find_duplicates(values: Iterable[str]) -> set[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return duplicates


def validate_package(data: Any) -> ValidationReport:
    report = ValidationReport()
    if not isinstance(data, dict):
        report.error("Корень пакета должен быть JSON-объектом")
        return report

    meta = require_mapping(data, "package_meta", report)
    if meta.get("atom_id") != "072":
        report.error("package_meta.atom_id должен быть '072'")
    if meta.get("source_system_version") != "1.14":
        report.error("package_meta.source_system_version должен быть '1.14'")
    state = require_string(meta, "state", "package_meta", report)
    require_string(meta, "date_cutoff", "package_meta", report)

    inputs = require_mapping(data, "inputs", report)
    art257 = require_mapping(inputs, "ART-257", report)
    art254 = require_mapping(inputs, "ART-254", report)
    for expected_id, ref in (("АРТ-257", art257), ("АРТ-254", art254)):
        if ref.get("artifact_id") != expected_id:
            report.error(f"inputs.{expected_id}: artifact_id должен быть '{expected_id}'")
        require_string(ref, "version", f"inputs.{expected_id}", report)
    if art257.get("human_approved") is False:
        report.error("АРТ-257 явно помечен как не утверждённый человеком; АТОМ-072 запускать нельзя")

    human_context = require_mapping(inputs, "human_context", report)
    for key in ("format", "language", "confidentiality", "approver"):
        require_string(human_context, key, "inputs.human_context", report)
    duration = human_context.get("duration_minutes")
    if not isinstance(duration, (int, float)) or isinstance(duration, bool) or duration <= 0:
        report.error("inputs.human_context.duration_minutes должен быть положительным числом")
    if not isinstance(human_context.get("mandatory_topics"), list):
        report.error("inputs.human_context.mandatory_topics должен быть массивом")

    source_claims = require_list(data, "source_claims", report)
    claim_by_id: dict[str, dict[str, Any]] = {}
    for index, raw_claim in enumerate(source_claims):
        path = f"source_claims[{index}]"
        if not isinstance(raw_claim, dict):
            report.error(f"{path}: ожидается объект")
            continue
        claim_id = require_string(raw_claim, "claim_id", path, report)
        require_string(raw_claim, "statement", path, report)
        require_string(raw_claim, "epistemic_status", path, report)
        for key in ("evidence_refs", "counterevidence_refs", "material_caveat_ids"):
            if not isinstance(raw_claim.get(key), list):
                report.error(f"{path}.{key}: ожидается массив")
        if claim_id:
            if claim_id in claim_by_id:
                report.error(f"Повторяющийся claim_id: {claim_id}")
            claim_by_id[claim_id] = raw_claim
    if not claim_by_id:
        report.error("source_claims должен содержать хотя бы один квалифицированный тезис")

    art269 = require_mapping(data, "ART-269", report)
    if art269.get("artifact_id") != "АРТ-269":
        report.error("ART-269.artifact_id должен быть 'АРТ-269'")
    art269_version = require_string(art269, "version", "ART-269", report)
    require_string(art269, "communication_goal", "ART-269", report)
    require_string(art269, "adaptation_rule", "ART-269", report)
    audiences = require_list(art269, "audiences", report)
    audience_by_id: dict[str, dict[str, Any]] = {}
    for index, raw_audience in enumerate(audiences):
        path = f"ART-269.audiences[{index}]"
        if not isinstance(raw_audience, dict):
            report.error(f"{path}: ожидается объект")
            continue
        audience_id = require_string(raw_audience, "audience_id", path, report)
        for key in ("name", "source", "decision_role", "expected_action", "disclosure_rules"):
            require_string(raw_audience, key, path, report)
        if not isinstance(raw_audience.get("confirmed_questions"), list):
            report.error(f"{path}.confirmed_questions: ожидается массив")
        if raw_audience.get("human_confirmed") is not True:
            report.error(f"{path}: аудитория должна быть явно подтверждена человеком")
        if audience_id:
            if audience_id in audience_by_id:
                report.error(f"Повторяющийся audience_id: {audience_id}")
            audience_by_id[audience_id] = raw_audience
    if not audience_by_id:
        report.error("ART-269 должен содержать хотя бы одну подтверждённую аудиторию")

    art270 = require_mapping(data, "ART-270", report)
    if art270.get("artifact_id") != "АРТ-270":
        report.error("ART-270.artifact_id должен быть 'АРТ-270'")
    art270_version = require_string(art270, "version", "ART-270", report)
    rows = require_list(art270, "rows", report)
    row_by_id: dict[str, dict[str, Any]] = {}
    main_rows_by_audience: dict[str, set[str]] = {audience_id: set() for audience_id in audience_by_id}
    caveats_by_row: dict[str, set[str]] = {}
    for index, raw_row in enumerate(rows):
        path = f"ART-270.rows[{index}]"
        if not isinstance(raw_row, dict):
            report.error(f"{path}: ожидается объект")
            continue
        row_id = require_string(raw_row, "row_id", path, report)
        audience_id = require_string(raw_row, "audience_id", path, report)
        claim_id = require_string(raw_row, "source_claim_id", path, report)
        for key in (
            "decision_question",
            "expected_action",
            "source_statement",
            "audience_statement",
            "source_epistemic_status",
            "presentation_epistemic_status",
            "audience_relevance",
            "detail_level",
            "representation_type",
        ):
            require_string(raw_row, key, path, report)
        for key in ("evidence_refs", "counterevidence_refs", "material_caveat_ids"):
            if not isinstance(raw_row.get(key), list):
                report.error(f"{path}.{key}: ожидается массив")
        if audience_id and audience_id not in audience_by_id:
            report.error(f"{path}.audience_id '{audience_id}' отсутствует в ART-269")
        source_claim = claim_by_id.get(claim_id)
        if claim_id and source_claim is None:
            report.error(f"{path}.source_claim_id '{claim_id}' отсутствует в source_claims")
        if raw_row.get("source_epistemic_status") != raw_row.get("presentation_epistemic_status"):
            report.error(f"{path}: эпистемический статус усилен или изменён")
        if source_claim is not None:
            if raw_row.get("source_epistemic_status") != source_claim.get("epistemic_status"):
                report.error(f"{path}: исходный статус не совпадает с source_claims[{claim_id}]")
            source_evidence = set(as_list(source_claim.get("evidence_refs")))
            row_evidence = set(as_list(raw_row.get("evidence_refs")))
            if not source_evidence.issubset(row_evidence):
                missing = sorted(source_evidence - row_evidence)
                report.error(f"{path}: потеряны доказательные ссылки {missing}")
            source_counter = set(as_list(source_claim.get("counterevidence_refs")))
            row_counter = set(as_list(raw_row.get("counterevidence_refs")))
            if not source_counter.issubset(row_counter):
                missing = sorted(source_counter - row_counter)
                report.error(f"{path}: потеряны контрдоказательства {missing}")
            source_caveats = set(as_list(source_claim.get("material_caveat_ids")))
            row_caveats = set(as_list(raw_row.get("material_caveat_ids")))
            if not source_caveats.issubset(row_caveats):
                missing = sorted(source_caveats - row_caveats)
                report.error(f"{path}: потеряны материальные оговорки {missing}")
        included = raw_row.get("included_in_main_variant")
        if not isinstance(included, bool):
            report.error(f"{path}.included_in_main_variant: ожидается boolean")
        elif included and audience_id in main_rows_by_audience:
            main_rows_by_audience[audience_id].add(row_id)
        elif not included and not is_nonempty_string(raw_row.get("exclusion_reason")):
            report.error(f"{path}: исключённый тезис требует основания exclusion_reason")
        if row_id:
            if row_id in row_by_id:
                report.error(f"Повторяющийся row_id: {row_id}")
            row_by_id[row_id] = raw_row
            caveats_by_row[row_id] = set(as_list(raw_row.get("material_caveat_ids")))

    art271 = require_mapping(data, "ART-271", report)
    if art271.get("artifact_id") != "АРТ-271":
        report.error("ART-271.artifact_id должен быть 'АРТ-271'")
    art271_version = require_string(art271, "version", "ART-271", report)
    variants271 = require_list(art271, "variants", report)
    story_by_variant: dict[str, dict[str, Any]] = {}
    slides_by_id: dict[str, dict[str, Any]] = {}
    main_row_coverage_by_audience: dict[str, set[str]] = {audience_id: set() for audience_id in audience_by_id}
    caveat_coverage_by_row: dict[str, set[str]] = {row_id: set() for row_id in row_by_id}

    for v_index, raw_variant in enumerate(variants271):
        v_path = f"ART-271.variants[{v_index}]"
        if not isinstance(raw_variant, dict):
            report.error(f"{v_path}: ожидается объект")
            continue
        variant_id = require_string(raw_variant, "variant_id", v_path, report)
        audience_id = require_string(raw_variant, "audience_id", v_path, report)
        require_string(raw_variant, "expected_decision", v_path, report)
        require_string(raw_variant, "main_request", v_path, report)
        time_budget = raw_variant.get("time_budget_minutes")
        if not isinstance(time_budget, (int, float)) or isinstance(time_budget, bool) or time_budget <= 0:
            report.error(f"{v_path}.time_budget_minutes должен быть положительным числом")
            time_budget = 0
        if audience_id and audience_id not in audience_by_id:
            report.error(f"{v_path}.audience_id '{audience_id}' отсутствует в ART-269")
        if variant_id:
            if variant_id in story_by_variant:
                report.error(f"Повторяющийся variant_id в ART-271: {variant_id}")
            story_by_variant[variant_id] = raw_variant
        slides = raw_variant.get("slides")
        if not isinstance(slides, list) or not slides:
            report.error(f"{v_path}.slides: требуется непустой массив")
            slides = []
        main_time = 0.0
        for s_index, raw_slide in enumerate(slides):
            s_path = f"{v_path}.slides[{s_index}]"
            if not isinstance(raw_slide, dict):
                report.error(f"{s_path}: ожидается объект")
                continue
            slide_id = require_string(raw_slide, "slide_id", s_path, report)
            kind = require_string(raw_slide, "kind", s_path, report)
            for key in ("purpose", "assertion_title", "representation_type", "transition"):
                require_string(raw_slide, key, s_path, report)
            row_ids = raw_slide.get("art270_row_ids")
            if not isinstance(row_ids, list) or not row_ids:
                report.error(f"{s_path}.art270_row_ids: требуется непустой массив")
                row_ids = []
            slide_caveats = set(as_list(raw_slide.get("material_caveat_ids")))
            if not isinstance(raw_slide.get("supporting_evidence_refs"), list):
                report.error(f"{s_path}.supporting_evidence_refs: ожидается массив")
            if not isinstance(raw_slide.get("material_caveat_ids"), list):
                report.error(f"{s_path}.material_caveat_ids: ожидается массив")
            estimated = raw_slide.get("estimated_minutes")
            if not isinstance(estimated, (int, float)) or isinstance(estimated, bool) or estimated <= 0:
                report.error(f"{s_path}.estimated_minutes должен быть положительным числом")
            elif kind == "основной":
                main_time += float(estimated)
            for row_id in row_ids:
                if row_id not in row_by_id:
                    report.error(f"{s_path}: ссылка на отсутствующую строку ART-270 '{row_id}'")
                    continue
                row = row_by_id[row_id]
                if row.get("audience_id") != audience_id:
                    report.error(f"{s_path}: строка {row_id} относится к другой аудитории")
                if kind == "основной":
                    main_row_coverage_by_audience.setdefault(audience_id, set()).add(row_id)
                    caveat_coverage_by_row.setdefault(row_id, set()).update(slide_caveats)
                missing_caveats = caveats_by_row.get(row_id, set()) - slide_caveats
                if kind == "основной" and missing_caveats:
                    report.error(f"{s_path}: на основном слайде потеряны оговорки строки {row_id}: {sorted(missing_caveats)}")
            if slide_id:
                if slide_id in slides_by_id:
                    report.error(f"Повторяющийся slide_id: {slide_id}")
                slides_by_id[slide_id] = raw_slide
        if isinstance(time_budget, (int, float)) and main_time > float(time_budget) + 1e-9:
            report.error(f"{v_path}: суммарное время основных слайдов {main_time:g} мин превышает бюджет {time_budget:g} мин")

    for audience_id, required_rows in main_rows_by_audience.items():
        covered = main_row_coverage_by_audience.get(audience_id, set())
        missing = sorted(required_rows - covered)
        if missing:
            report.error(f"ART-271: основные строки ART-270 аудитории {audience_id} не представлены на основных слайдах: {missing}")

    art272 = require_mapping(data, "ART-272", report)
    if art272.get("artifact_id") != "АРТ-272":
        report.error("ART-272.artifact_id должен быть 'АРТ-272'")
    art272_version = require_string(art272, "version", "ART-272", report)
    variants272 = require_list(art272, "variants", report)
    brief_by_variant: dict[str, dict[str, Any]] = {}
    for v_index, raw_variant in enumerate(variants272):
        v_path = f"ART-272.variants[{v_index}]"
        if not isinstance(raw_variant, dict):
            report.error(f"{v_path}: ожидается объект")
            continue
        variant_id = require_string(raw_variant, "variant_id", v_path, report)
        audience_id = require_string(raw_variant, "audience_id", v_path, report)
        require_string(raw_variant, "file_format", v_path, report)
        require_string(raw_variant, "human_approver", v_path, report)
        if variant_id:
            if variant_id in brief_by_variant:
                report.error(f"Повторяющийся variant_id в ART-272: {variant_id}")
            brief_by_variant[variant_id] = raw_variant
        story = story_by_variant.get(variant_id)
        if story is None:
            report.error(f"{v_path}: вариант '{variant_id}' отсутствует в ART-271")
        elif story.get("audience_id") != audience_id:
            report.error(f"{v_path}: audience_id не совпадает с ART-271")
        specs = raw_variant.get("slide_specs")
        if not isinstance(specs, list) or not specs:
            report.error(f"{v_path}.slide_specs: требуется непустой массив")
            specs = []
        spec_ids: list[str] = []
        for s_index, raw_spec in enumerate(specs):
            s_path = f"{v_path}.slide_specs[{s_index}]"
            if not isinstance(raw_spec, dict):
                report.error(f"{s_path}: ожидается объект")
                continue
            slide_id = require_string(raw_spec, "slide_id", s_path, report)
            spec_ids.append(slide_id)
            for key in ("purpose", "assertion_title", "visual_specification", "readiness_criterion"):
                require_string(raw_spec, key, s_path, report)
            for key in ("required_content", "art270_row_ids", "source_refs", "labels_units_periods_sources", "material_caveat_ids"):
                if not isinstance(raw_spec.get(key), list):
                    report.error(f"{s_path}.{key}: ожидается массив")
            story_slide = slides_by_id.get(slide_id)
            if story_slide is None:
                report.error(f"{s_path}: slide_id '{slide_id}' отсутствует в ART-271")
                continue
            if raw_spec.get("assertion_title") != story_slide.get("assertion_title"):
                report.error(f"{s_path}: заголовок не совпадает с ART-271")
            story_rows = set(as_list(story_slide.get("art270_row_ids")))
            spec_rows = set(as_list(raw_spec.get("art270_row_ids")))
            if story_rows != spec_rows:
                report.error(f"{s_path}: ссылки на ART-270 не совпадают с ART-271")
            missing_caveats = set(as_list(story_slide.get("material_caveat_ids"))) - set(as_list(raw_spec.get("material_caveat_ids")))
            if missing_caveats:
                report.error(f"{s_path}: потеряны оговорки из ART-271: {sorted(missing_caveats)}")
        duplicate_specs = find_duplicates([sid for sid in spec_ids if sid])
        if duplicate_specs:
            report.error(f"{v_path}: повторяющиеся slide_id в техническом задании: {sorted(duplicate_specs)}")
        if story is not None:
            story_ids = {s.get("slide_id") for s in as_list(story.get("slides")) if isinstance(s, dict)}
            actual_ids = set(spec_ids)
            if story_ids != actual_ids:
                report.error(f"{v_path}: набор слайдов ART-272 не совпадает с ART-271; отсутствуют {sorted(story_ids-actual_ids)}, лишние {sorted(actual_ids-story_ids)}")

    if set(story_by_variant) != set(brief_by_variant):
        report.error(
            "Набор вариантов ART-271 и ART-272 должен совпадать; "
            f"только в ART-271: {sorted(set(story_by_variant)-set(brief_by_variant))}, "
            f"только в ART-272: {sorted(set(brief_by_variant)-set(story_by_variant))}"
        )

    art273 = data.get("ART-273")
    if art273 is not None:
        if not isinstance(art273, dict):
            report.error("ART-273 должен быть объектом или null")
        else:
            if art273.get("artifact_id") != "АРТ-273":
                report.error("ART-273.artifact_id должен быть 'АРТ-273'")
            if art273.get("status") != PROTOTYPE_STATUS:
                report.error(f"ART-273.status должен быть '{PROTOTYPE_STATUS}'")
            if art273.get("source_art272_version") != art272_version:
                report.error("ART-273.source_art272_version не совпадает с ART-272.version")
            prototype_slide_ids = art273.get("slide_ids")
            if not isinstance(prototype_slide_ids, list) or not prototype_slide_ids:
                report.error("ART-273.slide_ids должен быть непустым массивом")
            elif set(prototype_slide_ids) != set(slides_by_id):
                report.error("ART-273.slide_ids должен соответствовать полному набору слайдов ART-271/272")
            machine_qa = art273.get("machine_qa")
            if not isinstance(machine_qa, dict):
                report.error("ART-273.machine_qa должен быть объектом")
            else:
                for key in ("overflow", "cropping", "readability", "sources_units_caveats", "sensitive_content"):
                    require_string(machine_qa, key, "ART-273.machine_qa", report)

    approval = data.get("human_approval")
    art274 = data.get("ART-274")
    if approval is None:
        if art274 is not None:
            report.error("ART-274 запрещён без human_approval")
        if state and state not in ALLOWED_PREAPPROVAL_STATES:
            report.error(f"Без human_approval state должен быть одним из {sorted(ALLOWED_PREAPPROVAL_STATES)}")
    elif not isinstance(approval, dict):
        report.error("human_approval должен быть объектом или null")
    else:
        decision = require_string(approval, "decision", "human_approval", report)
        approved_by = require_string(approval, "approved_by", "human_approval", report)
        require_string(approval, "decision_date", "human_approval", report)
        require_string(approval, "basis", "human_approval", report)
        if decision not in ALLOWED_DECISIONS:
            report.error(f"human_approval.decision должен быть одним из {sorted(ALLOWED_DECISIONS)}")
        if not isinstance(approval.get("distribution_restrictions"), list):
            report.error("human_approval.distribution_restrictions должен быть массивом")
        if decision == "можно с условиями" and not as_list(approval.get("conditions")):
            report.error("Условное разрешение требует непустого human_approval.conditions")
        if art274 is None:
            report.error("После human_approval требуется ART-274")
        elif not isinstance(art274, dict):
            report.error("ART-274 должен быть объектом или null")
        else:
            if art274.get("artifact_id") != "АРТ-274":
                report.error("ART-274.artifact_id должен быть 'АРТ-274'")
            if art274.get("transfer_decision") != decision:
                report.error("ART-274.transfer_decision не совпадает с human_approval.decision")
            if art274.get("approved_by") != approved_by:
                report.error("ART-274.approved_by не совпадает с human_approval.approved_by")
            version_checks = (
                ("art269_version", art269_version),
                ("art270_version", art270_version),
                ("art271_version", art271_version),
                ("art272_version", art272_version),
                ("source_art257_version", art257.get("version")),
                ("source_art254_version", art254.get("version")),
            )
            for field, expected in version_checks:
                if art274.get(field) != expected:
                    report.error(f"ART-274.{field} должен совпадать с утверждённой версией '{expected}'")
            if not is_nonempty_string(art274.get("presentation_owner")):
                report.error("ART-274.presentation_owner обязателен")
            approved_audiences = set(as_list(art274.get("audience_ids")))
            if not approved_audiences:
                report.error("ART-274.audience_ids должен быть непустым массивом")
            elif not approved_audiences.issubset(set(audience_by_id)):
                report.error(f"ART-274 содержит неизвестные аудитории: {sorted(approved_audiences-set(audience_by_id))}")
            approved_caveats = set(as_list(art274.get("mandatory_caveat_ids")))
            all_material_caveats = set().union(*(set(as_list(c.get("material_caveat_ids"))) for c in claim_by_id.values()))
            if not all_material_caveats.issubset(approved_caveats):
                report.error(f"ART-274 потерял материальные оговорки: {sorted(all_material_caveats-approved_caveats)}")
            if decision == "можно с условиями" and not as_list(art274.get("conditions")):
                report.error("ART-274.conditions обязателен при условном разрешении")
            expected_state = STATE_FOR_DECISION.get(decision)
            if state == "handed-off":
                if decision == "не передавать":
                    report.error("Пакет со статусом 'не передавать' не может быть handed-off")
                if not is_nonempty_string(art274.get("next_channel")):
                    report.error("Для state='handed-off' нужен ART-274.next_channel")
            elif expected_state and state != expected_state:
                report.error(f"package_meta.state должен быть '{expected_state}' для решения '{decision}'")

    # Source version links are optional in the schema, but mismatch is always a defect.
    for artifact_name, artifact, checks in (
        ("ART-271", art271, (("source_art269_version", art269_version), ("source_art270_version", art270_version))),
        ("ART-272", art272, (("source_art269_version", art269_version), ("source_art270_version", art270_version), ("source_art271_version", art271_version))),
    ):
        for field, expected in checks:
            actual = artifact.get(field)
            if actual is not None and actual != expected:
                report.error(f"{artifact_name}.{field}='{actual}' не совпадает с '{expected}'")

    if art273 is None:
        report.warn("ART-273 отсутствует: это допустимо, если генератор презентаций не использовался")
    if approval is None:
        report.warn("Человеческое разрешение не зафиксировано: пакет не является ART-274")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверка пакета артефактов АТОМ-072")
    parser.add_argument("package", type=Path, help="Путь к JSON-пакету")
    parser.add_argument("--quiet", action="store_true", help="Печатать только ошибки")
    args = parser.parse_args()

    try:
        with args.package.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        print(f"Файл не найден: {args.package}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"Некорректный JSON: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Ошибка чтения: {exc}", file=sys.stderr)
        return 2

    report = validate_package(data)
    for message in report.errors:
        print(f"ERROR: {message}")
    if not args.quiet:
        for message in report.warnings:
            print(f"WARN: {message}")
        if report.passed:
            print(f"PASS: {args.package}")
        else:
            print(f"FAIL: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")

    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
