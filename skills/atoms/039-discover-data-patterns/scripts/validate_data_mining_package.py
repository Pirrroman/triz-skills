#!/usr/bin/env python3
"""Validate a machine-readable ATOM-039 package without external dependencies."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ALLOWED_STATUSES = {
    "qualifying",
    "profiling",
    "searching",
    "draft_pending_human_validation",
    "complete",
    "complete_no_stable_findings",
    "blocked",
}
ALLOWED_OUTCOMES = {"findings_found", "no_stable_findings", "blocked", "pending"}
ALLOWED_MODES = {
    "clustering",
    "association_rules",
    "anomaly_detection",
    "supervised_prediction",
}
ALLOWED_FINDING_STATUSES = {"stable", "candidate", "unstable", "rejected", "invalid"}
FINAL_STATUSES = {"complete", "complete_no_stable_findings"}
EXPECTED_SCHEMA_VERSION = "0.2"


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def is_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_nonempty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return True


def require_keys(report: Report, obj: Any, path: str, keys: list[str]) -> bool:
    if not isinstance(obj, dict):
        report.error(f"{path}: ожидался объект")
        return False
    for key in keys:
        if key not in obj:
            report.error(f"{path}.{key}: обязательное поле отсутствует")
    return True


def require_text(report: Report, obj: dict[str, Any], path: str, key: str) -> None:
    if key in obj and not is_nonempty_text(obj[key]):
        report.error(f"{path}.{key}: ожидался непустой текст")


def require_bool(report: Report, obj: dict[str, Any], path: str, key: str) -> None:
    if key in obj and not isinstance(obj[key], bool):
        report.error(f"{path}.{key}: ожидалось логическое значение")


def validate_question(report: Report, question: Any) -> str | None:
    keys = [
        "research_question",
        "intended_user",
        "intended_use",
        "allowed_inference",
        "mode",
    ]
    if not require_keys(report, question, "question", keys):
        return None
    for key in keys:
        require_text(report, question, "question", key)
    mode = question.get("mode")
    if mode not in ALLOWED_MODES:
        report.error(f"question.mode: допустимы {sorted(ALLOWED_MODES)}")
        return None
    allowed = str(question.get("allowed_inference", "")).lower()
    if any(word in allowed for word in ("causal", "причин", "production", "эксплуатац")):
        report.error("question.allowed_inference: АТОМ-039 не подтверждает причинность и эксплуатационную готовность")
    return mode


def validate_data_contract(report: Report, data: Any, final: bool) -> None:
    keys = [
        "source_id",
        "source_version",
        "owner",
        "authorization_status",
        "allowed_purpose",
        "semantics_status",
        "unit_of_observation",
        "population",
        "time_boundary",
        "cutoff_at",
        "identity_keys",
        "dependency_structure",
        "sensitive_data_handling",
        "raw_snapshot_immutable",
    ]
    if not require_keys(report, data, "data_contract", keys):
        return
    for key in (
        "source_id",
        "source_version",
        "owner",
        "authorization_status",
        "allowed_purpose",
        "semantics_status",
        "unit_of_observation",
        "population",
        "time_boundary",
        "cutoff_at",
        "sensitive_data_handling",
    ):
        require_text(report, data, "data_contract", key)
    if not isinstance(data.get("identity_keys"), list):
        report.error("data_contract.identity_keys: ожидался список")
    if not isinstance(data.get("dependency_structure"), list):
        report.error("data_contract.dependency_structure: ожидался список")
    require_bool(report, data, "data_contract", "raw_snapshot_immutable")
    if final:
        if data.get("authorization_status") != "confirmed":
            report.error("data_contract.authorization_status: для завершения требуется confirmed")
        if data.get("semantics_status") != "confirmed":
            report.error("data_contract.semantics_status: для завершения требуется confirmed")
        if data.get("raw_snapshot_immutable") is not True:
            report.error("data_contract.raw_snapshot_immutable: исходный снимок должен быть неизменяемым")


def validate_art_018(report: Report, art: Any, final: bool) -> None:
    keys = [
        "artifact_id",
        "raw_snapshot_version",
        "analytical_sample_version",
        "data_reference",
        "lineage",
        "sampling_strategy",
        "inclusion_rules",
        "exclusion_rules",
        "split_design",
        "random_seeds",
    ]
    if not require_keys(report, art, "art_018", keys):
        return
    if art.get("artifact_id") != "ART-018":
        report.error("art_018.artifact_id: ожидалось ART-018")
    for key in (
        "raw_snapshot_version",
        "analytical_sample_version",
        "data_reference",
        "sampling_strategy",
        "split_design",
    ):
        require_text(report, art, "art_018", key)
    for key in ("lineage", "inclusion_rules", "exclusion_rules", "random_seeds"):
        if key in art and not isinstance(art[key], list):
            report.error(f"art_018.{key}: ожидался список")
    if final and not is_nonempty_list(art.get("lineage")):
        report.error("art_018.lineage: для завершения нужна непустая цепочка происхождения")


def validate_quality(report: Report, quality: Any, final: bool, mode: str | None) -> None:
    checks = [
        "schema_checked",
        "missingness_checked",
        "duplicates_checked",
        "dependencies_checked",
        "coverage_checked",
        "time_drift_checked",
        "leakage_checked",
    ]
    if not require_keys(report, quality, "quality_profile", checks + ["critical_defects"]):
        return
    for key in checks:
        require_bool(report, quality, "quality_profile", key)
    if not isinstance(quality.get("critical_defects"), list):
        report.error("quality_profile.critical_defects: ожидался список")
    if final:
        required_true = checks[:-2]
        if mode == "supervised_prediction":
            required_true.append("leakage_checked")
        for key in required_true:
            if quality.get(key) is not True:
                report.error(f"quality_profile.{key}: для завершения требуется true")
        if quality.get("time_drift_checked") is not True:
            report.warn("quality_profile.time_drift_checked: false; убедитесь, что временная проверка неприменима или ограничение описано")


def validate_search_protocol(report: Report, protocol: Any, final: bool) -> None:
    keys = [
        "baseline",
        "method_families",
        "selection_metrics",
        "parameter_space",
        "compute_budget",
        "stop_rule",
        "code_reference",
        "environment",
    ]
    if not require_keys(report, protocol, "search_protocol", keys):
        return
    for key in ("baseline", "parameter_space", "compute_budget", "stop_rule", "code_reference", "environment"):
        require_text(report, protocol, "search_protocol", key)
    for key in ("method_families", "selection_metrics"):
        if key in protocol and not isinstance(protocol[key], list):
            report.error(f"search_protocol.{key}: ожидался список")
    if final and not is_nonempty_list(protocol.get("method_families")):
        report.error("search_protocol.method_families: требуется хотя бы одно семейство методов")
    if final and not is_nonempty_list(protocol.get("selection_metrics")):
        report.error("search_protocol.selection_metrics: требуется хотя бы один критерий сравнения")


def validate_validation_isolation(report: Report, isolation: Any, final: bool) -> None:
    path = "mode_contract.validation_isolation"
    keys = [
        "data_dependent_steps_inside_validation",
        "validation_or_test_refit",
        "selection_scope",
        "final_evaluation_design",
        "final_evaluation_used_for_selection",
        "final_evaluation_reused_for_tuning",
    ]
    if not require_keys(report, isolation, path, keys):
        return
    for key in (
        "data_dependent_steps_inside_validation",
        "validation_or_test_refit",
        "final_evaluation_used_for_selection",
        "final_evaluation_reused_for_tuning",
    ):
        require_bool(report, isolation, path, key)
    for key in ("selection_scope", "final_evaluation_design"):
        require_text(report, isolation, path, key)

    unsafe = {
        "data_dependent_steps_inside_validation": True,
        "validation_or_test_refit": False,
        "final_evaluation_used_for_selection": False,
        "final_evaluation_reused_for_tuning": False,
    }
    for key, expected in unsafe.items():
        if isolation.get(key) != expected:
            message = (
                f"{path}.{key}: оценочная изоляция нарушена; "
                "финальная оценка не является независимым подтверждением"
            )
            if final:
                report.error(message)
            else:
                report.warn(message)


def validate_mode_contract(report: Report, mode_contract: Any, mode: str | None, final: bool) -> None:
    if not isinstance(mode_contract, dict):
        report.error("mode_contract: ожидался объект")
        return
    requirements = {
        "clustering": ["feature_space", "distance_or_similarity", "scaling", "validation_design"],
        "association_rules": ["item_or_event_definition", "base_rate_definition", "thresholds", "validation_design"],
        "anomaly_detection": ["normality_definition", "score_or_rule", "threshold", "expert_review_plan"],
        "supervised_prediction": [
            "target",
            "prediction_moment",
            "forbidden_leakage_fields",
            "validation_design",
            "validation_isolation",
        ],
    }
    for key in requirements.get(mode, []):
        if key not in mode_contract:
            report.error(f"mode_contract.{key}: обязательное поле для режима {mode}")
        elif key != "forbidden_leakage_fields" and not has_value(mode_contract[key]):
            report.error(f"mode_contract.{key}: обязательное поле не должно быть пустым")
    if mode == "supervised_prediction" and "forbidden_leakage_fields" in mode_contract:
        if not isinstance(mode_contract["forbidden_leakage_fields"], list):
            report.error("mode_contract.forbidden_leakage_fields: ожидался список")
    if mode == "supervised_prediction" and "validation_isolation" in mode_contract:
        validate_validation_isolation(report, mode_contract["validation_isolation"], final)


def require_finding_value(report: Report, obj: dict[str, Any], path: str, key: str, message: str) -> None:
    if key not in obj or not has_value(obj[key]):
        report.error(f"{path}.{key}: {message}")


def validate_finding(report: Report, finding: Any, index: int, mode: str | None, final: bool) -> None:
    path = f"findings[{index}]"
    keys = [
        "finding_id",
        "mode",
        "finding_type",
        "description",
        "status",
        "data_support",
        "algorithm",
        "parameters",
        "metrics",
        "validation",
        "selection_bias_status",
        "novelty_status",
        "expert_status",
        "interpretation",
        "causal_claim",
        "production_ready",
        "limitations",
        "routes",
    ]
    if not require_keys(report, finding, path, keys):
        return
    for key in (
        "finding_id",
        "mode",
        "finding_type",
        "description",
        "status",
        "algorithm",
        "selection_bias_status",
        "novelty_status",
        "expert_status",
        "interpretation",
    ):
        require_text(report, finding, path, key)
    if finding.get("mode") != mode:
        report.error(f"{path}.mode: должен совпадать с question.mode")
    if finding.get("status") not in ALLOWED_FINDING_STATUSES:
        report.error(f"{path}.status: допустимы {sorted(ALLOWED_FINDING_STATUSES)}")
    for key in ("data_support", "parameters", "metrics", "validation"):
        if not isinstance(finding.get(key), dict):
            report.error(f"{path}.{key}: ожидался объект")
    for key in ("limitations", "routes"):
        if not isinstance(finding.get(key), list):
            report.error(f"{path}.{key}: ожидался список")
    if finding.get("causal_claim") is not False:
        report.error(f"{path}.causal_claim: АТОМ-039 требует false")
    if finding.get("production_ready") is not False:
        report.error(f"{path}.production_ready: исследовательский результат требует false")

    metrics = finding.get("metrics") if isinstance(finding.get("metrics"), dict) else {}
    validation = finding.get("validation") if isinstance(finding.get("validation"), dict) else {}
    if mode == "clustering":
        for key in ("sampling_stability", "scaling_sensitivity", "alternative_specification"):
            require_finding_value(report, validation, f"{path}.validation", key, "обязательная проверка кластеров")
    elif mode == "association_rules":
        for key in ("support", "confidence"):
            require_finding_value(report, metrics, f"{path}.metrics", key, "обязательная метрика правила")
        if not any(has_value(metrics.get(key)) for key in ("lift", "documented_analog")):
            report.error(f"{path}.metrics.lift: требуется lift или documented_analog")
        require_finding_value(
            report,
            validation,
            f"{path}.validation",
            "holdout_or_time_check",
            "нужна воспроизводимость правила",
        )
    elif mode == "anomaly_detection":
        for key in ("threshold", "flag_rate"):
            require_finding_value(report, metrics, f"{path}.metrics", key, "обязательная метрика аномалий")
        require_finding_value(
            report,
            validation,
            f"{path}.validation",
            "expert_review",
            "нужна предметная проверка аномалий",
        )
    elif mode == "supervised_prediction":
        for key in ("baseline", "out_of_sample"):
            require_finding_value(report, metrics, f"{path}.metrics", key, "обязательная вневыборочная оценка")
        for key in ("leakage_audit", "split_validation"):
            require_finding_value(
                report,
                validation,
                f"{path}.validation",
                key,
                "обязательная проверка обучения с учителем",
            )

    if final and finding.get("status") == "stable":
        if finding.get("selection_bias_status") not in {"accounted_for", "not_applicable"}:
            report.error(f"{path}.selection_bias_status: устойчивая находка требует accounted_for или not_applicable")
        if finding.get("expert_status") not in {"confirmed", "reviewed", "accepted"}:
            report.error(f"{path}.expert_status: завершённая устойчивая находка требует предметной проверки")


def validate_human(report: Report, human: Any, final: bool) -> None:
    keys = [
        "semantics_confirmed",
        "rights_confirmed",
        "critical_transformations_confirmed",
        "interpretations_reviewed",
        "reviewer",
        "decisions",
    ]
    if not require_keys(report, human, "human_validation", keys):
        return
    for key in (
        "semantics_confirmed",
        "rights_confirmed",
        "critical_transformations_confirmed",
        "interpretations_reviewed",
    ):
        require_bool(report, human, "human_validation", key)
    require_text(report, human, "human_validation", "reviewer")
    if not isinstance(human.get("decisions"), list):
        report.error("human_validation.decisions: ожидался список")
    if final:
        for key in (
            "semantics_confirmed",
            "rights_confirmed",
            "critical_transformations_confirmed",
            "interpretations_reviewed",
        ):
            if human.get(key) is not True:
                report.error(f"human_validation.{key}: для завершения требуется true")


def validate_package(data: Any) -> Report:
    report = Report()
    top_keys = [
        "schema_version",
        "atom",
        "analysis_id",
        "status",
        "outcome",
        "question",
        "data_contract",
        "art_018",
        "quality_profile",
        "search_protocol",
        "mode_contract",
        "findings",
        "negative_or_invalid_results",
        "human_validation",
        "limitations",
        "routes",
        "art_048",
        "art_049",
    ]
    if not require_keys(report, data, "$", top_keys):
        return report

    if data.get("schema_version") != EXPECTED_SCHEMA_VERSION:
        report.error(f"schema_version: ожидалась версия {EXPECTED_SCHEMA_VERSION}")
    if data.get("atom") != "039":
        report.error("atom: ожидалось 039")
    require_text(report, data, "$", "analysis_id")

    status = data.get("status")
    outcome = data.get("outcome")
    if status not in ALLOWED_STATUSES:
        report.error(f"status: допустимы {sorted(ALLOWED_STATUSES)}")
    if outcome not in ALLOWED_OUTCOMES:
        report.error(f"outcome: допустимы {sorted(ALLOWED_OUTCOMES)}")
    final = status in FINAL_STATUSES
    if status == "complete" and outcome != "findings_found":
        report.error("outcome: для complete ожидалось findings_found")
    if status == "complete_no_stable_findings" and outcome != "no_stable_findings":
        report.error("outcome: для complete_no_stable_findings ожидалось no_stable_findings")
    if status == "blocked" and outcome != "blocked":
        report.error("outcome: для blocked ожидалось blocked")

    mode = validate_question(report, data.get("question"))
    validate_data_contract(report, data.get("data_contract"), final)
    validate_art_018(report, data.get("art_018"), final)
    validate_quality(report, data.get("quality_profile"), final, mode)
    validate_search_protocol(report, data.get("search_protocol"), final)
    validate_mode_contract(report, data.get("mode_contract"), mode, final)

    findings = data.get("findings")
    if not isinstance(findings, list):
        report.error("findings: ожидался список")
        findings = []
    for index, finding in enumerate(findings):
        validate_finding(report, finding, index, mode, final)
    stable_count = sum(
        1 for finding in findings if isinstance(finding, dict) and finding.get("status") == "stable"
    )
    if status == "complete" and stable_count == 0:
        report.error("findings: для complete нужна хотя бы одна устойчивая находка")
    if status == "complete_no_stable_findings" and stable_count:
        report.error("findings: complete_no_stable_findings несовместим с устойчивыми находками")

    negative = data.get("negative_or_invalid_results")
    if not isinstance(negative, list):
        report.error("negative_or_invalid_results: ожидался список")
    elif final and not negative:
        report.warn("negative_or_invalid_results: список пуст; убедитесь, что отрицательные и невалидные запуски действительно отсутствуют")

    validate_human(report, data.get("human_validation"), final)
    for key in ("limitations", "routes"):
        if not isinstance(data.get(key), list):
            report.error(f"{key}: ожидался список")
    if final and not is_nonempty_list(data.get("limitations")):
        report.error("limitations: завершённый пакет должен содержать ограничения")

    for key, expected in (("art_048", "ART-048"), ("art_049", "ART-049")):
        obj = data.get(key)
        if not require_keys(report, obj, key, ["artifact_id"]):
            continue
        if obj.get("artifact_id") != expected:
            report.error(f"{key}.artifact_id: ожидалось {expected}")

    if status == "blocked" and not is_nonempty_list(data.get("blockers")):
        report.warn("blockers: для blocked рекомендуется непустой список блокирующих условий")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМА-039")
    parser.add_argument("package", type=Path, help="Путь к JSON-пакету")
    args = parser.parse_args()

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: файл не найден: {args.package}", file=sys.stderr)
        return 2
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"ERROR: не удалось прочитать JSON: {exc}", file=sys.stderr)
        return 2

    report = validate_package(data)
    for message in report.warnings:
        print(f"WARNING: {message}")
    for message in report.errors:
        print(f"ERROR: {message}")

    if report.errors:
        print(f"INVALID: {len(report.errors)} error(s), {len(report.warnings)} warning(s)")
        return 1
    print(f"VALID: 0 error(s), {len(report.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
