#!/usr/bin/env python3
"""Проверить машиночитаемый пакет АТОМ-079 без внешних зависимостей."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


EXPECTED_SCHEMA_VERSION = "0.1"
EXPECTED_ATOM = "079"
EXPECTED_CARD_VERSION = "0.3"

ALLOWED_STATUSES = {
    "qualifying",
    "pending_semantic_confirmation",
    "specifying",
    "profiling",
    "exploring",
    "pending_human_validation",
    "complete",
    "complete_no_notable_findings",
    "blocked",
}
FINAL_STATUSES = {"complete", "complete_no_notable_findings"}
ALLOWED_MODES = {"descriptive", "exploratory", "combined"}
ALLOWED_ORIGINS = {"pre_registered", "exploratory"}
ALLOWED_HUMAN_STATUSES = {"pending", "confirmed", "not_required", "rejected"}
ALLOWED_ROUTES = {
    "020", "028", "030", "031", "034", "038", "039", "078",
    "080", "081", "082", "083", "084", "no_further_analysis",
}
PROFILE_TYPES = {
    "variable_profile", "distribution", "missingness", "category_frequency",
    "numeric_summary", "group_slice", "bivariate_view", "extreme_value",
    "time_coverage",
}
OBSERVATION_TYPES = {
    "descriptive_observation", "unusual_case", "contradiction",
    "data_quality_question", "association_hypothesis",
    "group_difference_hypothesis", "time_hypothesis", "other_hypothesis",
}
HYPOTHESIS_TYPES = {
    "association_hypothesis", "group_difference_hypothesis",
    "time_hypothesis", "other_hypothesis",
}
QUALITY_KEYS = (
    "input_version_aligned",
    "unit_and_dependencies_checked",
    "variable_roles_checked",
    "denominators_checked",
    "weights_checked",
    "missing_codes_checked",
    "outliers_not_auto_deleted",
    "slice_comparability_checked",
    "charts_traceable",
    "exploration_scope_logged",
    "observations_hypotheses_separated",
    "inference_boundary_checked",
    "reproducibility_checked",
)
FORBIDDEN_METRIC = re.compile(
    r"(?:p[_ -]?value|корреляц|regression|регресси|forecast|прогноз|"
    r"seasonality|сезонност|autocorrel|автокоррел)", re.IGNORECASE
)
FORBIDDEN_OBSERVATION_CLAIM = re.compile(
    r"(?:доказыва|причин(?:а|ой|ность)|статистически\s+значим|"
    r"подтвержд[ае]нн?ый\s+эффект|гарантирует|прогнозирует)", re.IGNORECASE
)


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def require_object(report: Report, value: Any, path: str) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        report.error(f"{path}: ожидался объект")
        return None
    return value


def require_keys(report: Report, obj: dict[str, Any], path: str, keys: tuple[str, ...] | list[str]) -> None:
    for key in keys:
        if key not in obj:
            report.error(f"{path}.{key}: обязательное поле отсутствует")


def require_text(report: Report, obj: dict[str, Any], path: str, key: str, final: bool = False) -> None:
    if key not in obj:
        return
    if not nonempty_text(obj[key]):
        (report.error if final else report.warn)(f"{path}.{key}: требуется непустой текст")


def validate_question(report: Report, value: Any, final: bool) -> str | None:
    obj = require_object(report, value, "question")
    if obj is None:
        return None
    keys = ("research_question", "intended_user", "intended_use", "mode", "allowed_inference")
    require_keys(report, obj, "question", keys)
    for key in keys:
        require_text(report, obj, "question", key, final)
    mode = obj.get("mode")
    if mode not in ALLOWED_MODES:
        report.error(f"question.mode: допустимы {sorted(ALLOWED_MODES)}")
        return None
    inference = str(obj.get("allowed_inference", ""))
    if re.search(r"причин|causal|прогноз|forecast|статистически\s+значим", inference, re.IGNORECASE):
        report.error("question.allowed_inference: АТОМ-079 допускает только описательные и разведочные выводы")
    return mode


def validate_input_contract(report: Report, value: Any, final: bool) -> None:
    obj = require_object(report, value, "input_contract")
    if obj is None:
        return
    keys = (
        "art_001_ref", "art_018", "art_063_ref", "art_074_ref",
        "confidentiality_rules", "minimum_group_size",
    )
    require_keys(report, obj, "input_contract", keys)
    require_text(report, obj, "input_contract", "art_001_ref", final)
    require_text(report, obj, "input_contract", "confidentiality_rules", final)
    min_group = obj.get("minimum_group_size")
    if not isinstance(min_group, int) or isinstance(min_group, bool) or min_group < 1:
        report.error("input_contract.minimum_group_size: ожидалось целое число >= 1")
    datasets = obj.get("art_018")
    if not isinstance(datasets, list):
        report.error("input_contract.art_018: ожидался список")
        return
    if final and not datasets:
        report.error("input_contract.art_018: для завершения требуется минимум один АРТ-018")
    required = (
        "artifact_id", "version", "checksum_or_snapshot_id", "data_reference",
        "unit_of_observation", "population", "coverage", "period",
        "dictionary_status", "missing_codes_status", "authorization_status",
        "allowed_purpose", "dependency_structure",
    )
    for index, dataset in enumerate(datasets):
        path = f"input_contract.art_018[{index}]"
        if not isinstance(dataset, dict):
            report.error(f"{path}: ожидался объект")
            continue
        require_keys(report, dataset, path, required)
        if dataset.get("artifact_id") != "ART-018":
            report.error(f"{path}.artifact_id: ожидалось ART-018")
        for key in required[1:-1]:
            require_text(report, dataset, path, key, final)
        if not isinstance(dataset.get("dependency_structure"), list):
            report.error(f"{path}.dependency_structure: ожидался список")
        if final:
            for key in ("dictionary_status", "missing_codes_status", "authorization_status"):
                if dataset.get(key) != "confirmed":
                    report.error(f"{path}.{key}: для завершения требуется confirmed")


def validate_art_081(report: Report, value: Any, final: bool, mode: str | None) -> None:
    obj = require_object(report, value, "art_081")
    if obj is None:
        return
    keys = (
        "artifact_id", "analysis_id", "approval_status", "data_versions",
        "unit_of_analysis", "population", "coverage", "period", "mode",
        "variable_roles", "denominators", "weights", "planned_profiles",
        "planned_slices", "missing_rules", "outlier_rules", "sensitive_groups",
        "visualization_plan", "exploration_scope", "stop_rule",
        "prohibited_claims", "subsequent_routes",
    )
    require_keys(report, obj, "art_081", keys)
    if obj.get("artifact_id") != "ART-081":
        report.error("art_081.artifact_id: ожидалось ART-081")
    if obj.get("mode") != mode and mode is not None:
        report.error("art_081.mode: должен совпадать с question.mode")
    for key in ("analysis_id", "unit_of_analysis", "population", "coverage", "period", "missing_rules", "sensitive_groups", "stop_rule"):
        require_text(report, obj, "art_081", key, final)
    for key in ("data_versions", "variable_roles", "denominators", "planned_profiles", "planned_slices", "visualization_plan", "prohibited_claims", "subsequent_routes"):
        if key in obj and not isinstance(obj[key], list):
            report.error(f"art_081.{key}: ожидался список")
    if final:
        for key in ("data_versions", "variable_roles", "denominators", "planned_profiles", "visualization_plan", "prohibited_claims"):
            if not nonempty_list(obj.get(key)):
                report.error(f"art_081.{key}: для завершения нужен непустой список")
    weights = obj.get("weights")
    if not isinstance(weights, dict) or weights.get("status") not in {"not_applicable", "confirmed", "pending"}:
        report.error("art_081.weights: нужен объект со status not_applicable|confirmed|pending")
    outliers = obj.get("outlier_rules")
    if not isinstance(outliers, dict):
        report.error("art_081.outlier_rules: ожидался объект")
    elif outliers.get("automatic_deletion") is not False:
        report.error("art_081.outlier_rules.automatic_deletion: должно быть false")
    scope = obj.get("exploration_scope")
    if mode in {"exploratory", "combined"}:
        if not isinstance(scope, dict):
            report.error("art_081.exploration_scope: для разведки ожидался объект")
        else:
            require_keys(report, scope, "art_081.exploration_scope", ("priority_variables", "allowed_pairs", "max_slice_depth", "view_budget", "log_reference"))
            if final and not nonempty_text(scope.get("log_reference")):
                report.error("art_081.exploration_scope.log_reference: для завершения нужен журнал разведки")
    if final and obj.get("approval_status") != "confirmed":
        report.error("art_081.approval_status: для завершения требуется confirmed")


def validate_art_082(report: Report, value: Any, final: bool) -> None:
    obj = require_object(report, value, "art_082")
    if obj is None:
        return
    require_keys(report, obj, "art_082", ("artifact_id", "records", "visualizations"))
    if obj.get("artifact_id") != "ART-082":
        report.error("art_082.artifact_id: ожидалось ART-082")
    records = obj.get("records")
    if not isinstance(records, list):
        report.error("art_082.records: ожидался список")
        records = []
    if final and not records:
        report.error("art_082.records: для завершения нужен минимум один профиль/срез")
    keys = (
        "record_id", "record_type", "variables", "group_filter", "n",
        "denominator", "missing_count", "weight_status", "metric", "value",
        "unit", "data_version", "code_reference", "warnings",
    )
    for index, record in enumerate(records):
        path = f"art_082.records[{index}]"
        if not isinstance(record, dict):
            report.error(f"{path}: ожидался объект")
            continue
        require_keys(report, record, path, keys)
        if record.get("record_type") not in PROFILE_TYPES:
            report.error(f"{path}.record_type: неизвестный тип")
        if not isinstance(record.get("variables"), list) or not record.get("variables"):
            report.error(f"{path}.variables: нужен непустой список")
        n = record.get("n")
        missing = record.get("missing_count")
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            report.error(f"{path}.n: ожидалось целое число >= 0")
        if not isinstance(missing, int) or isinstance(missing, bool) or missing < 0:
            report.error(f"{path}.missing_count: ожидалось целое число >= 0")
        if isinstance(n, int) and isinstance(missing, int) and missing > n:
            report.error(f"{path}.missing_count: не может превышать n")
        for key in ("record_id", "denominator", "weight_status", "metric", "data_version", "code_reference"):
            require_text(report, record, path, key, final)
        if not isinstance(record.get("warnings"), list):
            report.error(f"{path}.warnings: ожидался список")
        if FORBIDDEN_METRIC.search(str(record.get("metric", ""))):
            report.error(f"{path}.metric: показатель принадлежит специализированному атому, а не 079")
    visualizations = obj.get("visualizations")
    if not isinstance(visualizations, list):
        report.error("art_082.visualizations: ожидался список")
        visualizations = []
    for index, chart in enumerate(visualizations):
        path = f"art_082.visualizations[{index}]"
        if not isinstance(chart, dict):
            report.error(f"{path}: ожидался объект")
            continue
        required = ("visualization_id", "art_082_refs", "data_reference", "code_reference", "filters", "denominator", "scale_transform", "minimum_group_warning")
        require_keys(report, chart, path, required)
        if not isinstance(chart.get("art_082_refs"), list) or not chart.get("art_082_refs"):
            report.error(f"{path}.art_082_refs: нужен непустой список")
        for key in ("visualization_id", "data_reference", "code_reference", "denominator"):
            require_text(report, chart, path, key, final)


def validate_art_083(report: Report, value: Any, final: bool) -> None:
    obj = require_object(report, value, "art_083")
    if obj is None:
        return
    require_keys(report, obj, "art_083", ("artifact_id", "records"))
    if obj.get("artifact_id") != "ART-083":
        report.error("art_083.artifact_id: ожидалось ART-083")
    records = obj.get("records")
    if not isinstance(records, list):
        report.error("art_083.records: ожидался список")
        return
    keys = (
        "record_id", "origin", "record_type", "statement", "art_082_refs",
        "art_018_refs", "supporting_views", "alternative_explanations",
        "possible_data_artifact", "scope", "cannot_claim", "priority",
        "additional_information", "next_route", "status", "human_review_status",
    )
    for index, record in enumerate(records):
        path = f"art_083.records[{index}]"
        if not isinstance(record, dict):
            report.error(f"{path}: ожидался объект")
            continue
        require_keys(report, record, path, keys)
        if record.get("origin") not in ALLOWED_ORIGINS:
            report.error(f"{path}.origin: допустимы {sorted(ALLOWED_ORIGINS)}")
        kind = record.get("record_type")
        if kind not in OBSERVATION_TYPES:
            report.error(f"{path}.record_type: неизвестный тип")
        for key in ("record_id", "statement", "scope", "cannot_claim", "priority", "status", "human_review_status"):
            require_text(report, record, path, key, final)
        for key in ("art_082_refs", "art_018_refs", "supporting_views", "alternative_explanations"):
            if not isinstance(record.get(key), list):
                report.error(f"{path}.{key}: ожидался список")
        if final and not nonempty_list(record.get("art_082_refs")):
            report.error(f"{path}.art_082_refs: для завершения нужна ссылка на АРТ-082")
        if final and not nonempty_list(record.get("art_018_refs")):
            report.error(f"{path}.art_018_refs: для завершения нужна ссылка на АРТ-018")
        if kind == "descriptive_observation" and FORBIDDEN_OBSERVATION_CLAIM.search(str(record.get("statement", ""))):
            report.error(f"{path}.statement: описательное наблюдение содержит подтверждающее/причинное утверждение")
        if kind in HYPOTHESIS_TYPES:
            if not nonempty_list(record.get("alternative_explanations")):
                report.error(f"{path}.alternative_explanations: гипотезе нужны альтернативные объяснения")
            if record.get("next_route") not in ALLOWED_ROUTES:
                report.error(f"{path}.next_route: неизвестный маршрут")


def validate_art_084(report: Report, value: Any, final: bool) -> None:
    obj = require_object(report, value, "art_084")
    if obj is None:
        return
    keys = (
        "artifact_id", "question_summary", "data_and_scope", "variable_coverage",
        "key_art_082_refs", "missingness_and_extremes", "key_art_083_refs",
        "sensitivity", "small_or_incomparable_groups", "not_analyzed",
        "inference_limits", "routes", "code_environment", "release_status",
    )
    require_keys(report, obj, "art_084", keys)
    if obj.get("artifact_id") != "ART-084":
        report.error("art_084.artifact_id: ожидалось ART-084")
    for key in ("question_summary", "data_and_scope", "variable_coverage", "missingness_and_extremes", "sensitivity", "small_or_incomparable_groups", "not_analyzed", "inference_limits", "code_environment"):
        require_text(report, obj, "art_084", key, final)
    for key in ("key_art_082_refs", "key_art_083_refs", "routes"):
        if not isinstance(obj.get(key), list):
            report.error(f"art_084.{key}: ожидался список")
    if final and not nonempty_list(obj.get("key_art_082_refs")):
        report.error("art_084.key_art_082_refs: для завершения нужна минимум одна ссылка")
    for index, route in enumerate(obj.get("routes", []) if isinstance(obj.get("routes"), list) else []):
        path = f"art_084.routes[{index}]"
        if not isinstance(route, dict):
            report.error(f"{path}: ожидался объект")
            continue
        require_keys(report, route, path, ("finding_ref", "target_atom", "rationale", "expected_artifact"))
        if route.get("target_atom") not in ALLOWED_ROUTES:
            report.error(f"{path}.target_atom: неизвестный маршрут")
    if final and obj.get("release_status") != "confirmed":
        report.error("art_084.release_status: для завершения требуется confirmed")


def validate_quality(report: Report, value: Any, final: bool) -> None:
    obj = require_object(report, value, "quality_checks")
    if obj is None:
        return
    require_keys(report, obj, "quality_checks", QUALITY_KEYS)
    for key in QUALITY_KEYS:
        if key in obj and not isinstance(obj[key], bool):
            report.error(f"quality_checks.{key}: ожидалось логическое значение")
        if final and obj.get(key) is not True:
            report.error(f"quality_checks.{key}: для завершения требуется true")


def validate_human_checkpoints(report: Report, value: Any, final: bool) -> None:
    obj = require_object(report, value, "human_checkpoints")
    if obj is None:
        return
    keys = ("semantics", "high_impact_interpretation", "release")
    require_keys(report, obj, "human_checkpoints", keys)
    for key in keys:
        item = obj.get(key)
        path = f"human_checkpoints.{key}"
        if not isinstance(item, dict):
            report.error(f"{path}: ожидался объект")
            continue
        require_keys(report, item, path, ("status", "reviewer", "decision", "recorded_at"))
        if item.get("status") not in ALLOWED_HUMAN_STATUSES:
            report.error(f"{path}.status: допустимы {sorted(ALLOWED_HUMAN_STATUSES)}")
        if final and item.get("status") not in {"confirmed", "not_required"}:
            report.error(f"{path}.status: для завершения требуется confirmed или not_required")
        if final and item.get("status") in {"confirmed", "not_required"}:
            require_text(report, item, path, "decision", True)
            require_text(report, item, path, "recorded_at", True)
        if final and item.get("status") == "confirmed":
            require_text(report, item, path, "reviewer", True)


def validate_package(data: Any) -> Report:
    report = Report()
    if not isinstance(data, dict):
        report.error("$: ожидался JSON-объект")
        return report
    required = (
        "schema_version", "atom", "card_version", "status", "question",
        "input_contract", "art_081", "art_082", "art_083", "art_084",
        "quality_checks", "human_checkpoints",
    )
    require_keys(report, data, "$", required)
    if data.get("schema_version") != EXPECTED_SCHEMA_VERSION:
        report.error(f"schema_version: ожидалось {EXPECTED_SCHEMA_VERSION}")
    if data.get("atom") != EXPECTED_ATOM:
        report.error(f"atom: ожидалось {EXPECTED_ATOM}")
    if data.get("card_version") != EXPECTED_CARD_VERSION:
        report.error(f"card_version: ожидалось {EXPECTED_CARD_VERSION}")
    status = data.get("status")
    if status not in ALLOWED_STATUSES:
        report.error(f"status: допустимы {sorted(ALLOWED_STATUSES)}")
    final = status in FINAL_STATUSES
    mode = validate_question(report, data.get("question"), final)
    validate_input_contract(report, data.get("input_contract"), final)
    validate_art_081(report, data.get("art_081"), final, mode)
    validate_art_082(report, data.get("art_082"), final)
    validate_art_083(report, data.get("art_083"), final)
    validate_art_084(report, data.get("art_084"), final)
    validate_quality(report, data.get("quality_checks"), final)
    validate_human_checkpoints(report, data.get("human_checkpoints"), final)
    return report


def template() -> dict[str, Any]:
    checkpoint = {"status": "pending", "reviewer": "", "decision": "", "recorded_at": ""}
    return {
        "schema_version": EXPECTED_SCHEMA_VERSION,
        "atom": EXPECTED_ATOM,
        "card_version": EXPECTED_CARD_VERSION,
        "status": "qualifying",
        "question": {
            "research_question": "",
            "intended_user": "",
            "intended_use": "",
            "mode": "descriptive",
            "allowed_inference": "Только описательные и разведочные выводы в границах данных",
        },
        "input_contract": {
            "art_001_ref": "ART-001/",
            "art_018": [],
            "art_063_ref": None,
            "art_074_ref": None,
            "confidentiality_rules": "",
            "minimum_group_size": 5,
        },
        "art_081": {
            "artifact_id": "ART-081",
            "analysis_id": "",
            "approval_status": "pending",
            "data_versions": [],
            "unit_of_analysis": "",
            "population": "",
            "coverage": "",
            "period": "",
            "mode": "descriptive",
            "variable_roles": [],
            "denominators": [],
            "weights": {"status": "not_applicable", "column": None, "origin": None},
            "planned_profiles": [],
            "planned_slices": [],
            "missing_rules": "",
            "outlier_rules": {"automatic_deletion": False, "rules": [], "statuses": ["check", "confirmed_real", "source_error", "unresolved"]},
            "sensitive_groups": "",
            "visualization_plan": [],
            "exploration_scope": {"priority_variables": [], "allowed_pairs": [], "max_slice_depth": 1, "view_budget": 0, "log_reference": ""},
            "stop_rule": "",
            "prohibited_claims": ["causality", "statistical_significance", "correlation_conclusion", "forecast"],
            "subsequent_routes": [],
        },
        "art_082": {"artifact_id": "ART-082", "records": [], "visualizations": []},
        "art_083": {"artifact_id": "ART-083", "records": []},
        "art_084": {
            "artifact_id": "ART-084",
            "question_summary": "",
            "data_and_scope": "",
            "variable_coverage": "",
            "key_art_082_refs": [],
            "missingness_and_extremes": "",
            "key_art_083_refs": [],
            "sensitivity": "",
            "small_or_incomparable_groups": "",
            "not_analyzed": "",
            "inference_limits": "",
            "routes": [],
            "code_environment": "",
            "release_status": "pending",
        },
        "quality_checks": {key: False for key in QUALITY_KEYS},
        "human_checkpoints": {
            "semantics": dict(checkpoint),
            "high_impact_interpretation": dict(checkpoint),
            "release": dict(checkpoint),
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМ-079")
    parser.add_argument("package", nargs="?", help="Путь к JSON-пакету")
    parser.add_argument("--write-template", metavar="PATH", help="Создать стартовый JSON-шаблон")
    parser.add_argument("--strict", action="store_true", help="Считать предупреждения ошибками")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.write_template:
        target = Path(args.write_template)
        target.write_text(json.dumps(template(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Создан шаблон: {target}")
        if not args.package:
            return 0
    if not args.package:
        print("Ошибка: укажите JSON-пакет или --write-template PATH", file=sys.stderr)
        return 2
    path = Path(args.package)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"Ошибка: файл не найден: {path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"Ошибка JSON: {exc}", file=sys.stderr)
        return 2
    report = validate_package(data)
    for message in report.errors:
        print(f"ERROR: {message}")
    for message in report.warnings:
        print(f"WARNING: {message}")
    print(f"Итог: ошибок {len(report.errors)}, предупреждений {len(report.warnings)}")
    if report.errors or (args.strict and report.warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
