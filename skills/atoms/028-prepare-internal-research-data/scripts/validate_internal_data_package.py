#!/usr/bin/env python3
"""Validate a machine-readable ATOM-028 internal-data package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


PACKAGE_STATUSES = {
    "qualifying",
    "pending_access_authorization",
    "awaiting_data",
    "registering_sources",
    "pending_semantic_confirmation",
    "preparing",
    "validating",
    "pending_human_release",
    "ready_for_analysis",
    "blocked_insufficient_data",
    "blocked",
}
REQUEST_STATUSES = {
    "proposed",
    "authorized",
    "provided",
    "partial",
    "denied",
    "not_exists",
    "needs_approval",
}
READINESS_STATUSES = {"ready", "limited", "blocked"}
SOURCE_READINESS = {"ready", "limited", "blocked", "pending_semantics"}
ROUTES = {
    "016", "017", "018", "019", "020", "021", "022", "023", "024", "025", "026",
    "029", "030", "031", "032", "033", "034", "035", "036", "037", "038", "039", "040",
    "078", "079", "080", "081", "082", "083", "084",
}
FORBIDDEN_KEYS = {
    "correlations",
    "clusters",
    "segments",
    "business_anomalies",
    "forecasts",
    "causal_effects",
    "business_recommendations",
    "optimization_recommendations",
    "overall_quality_score",
    "universal_quality_score",
}


class Validator:
    def __init__(self, package: Any) -> None:
        self.package = package
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def warn(self, path: str, message: str) -> None:
        self.warnings.append(f"{path}: {message}")

    def require_mapping(self, value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            self.error(path, "ожидался объект")
            return {}
        return value

    def require_list(self, value: Any, path: str) -> list[Any]:
        if not isinstance(value, list):
            self.error(path, "ожидался массив")
            return []
        return value

    def require_fields(self, obj: dict[str, Any], path: str, fields: list[str]) -> None:
        for field in fields:
            if field not in obj or obj[field] in (None, "", []):
                self.error(f"{path}.{field}", "обязательное поле отсутствует или пусто")

    def require_keys(self, obj: dict[str, Any], path: str, fields: list[str]) -> None:
        for field in fields:
            if field not in obj:
                self.error(f"{path}.{field}", "обязательное поле отсутствует")

    def unique_ids(self, items: list[Any], path: str) -> set[str]:
        ids: set[str] = set()
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            identifier = item.get("id")
            if not identifier:
                self.error(f"{path}[{index}].id", "обязательный идентификатор отсутствует")
            elif identifier in ids:
                self.error(f"{path}[{index}].id", f"дублирующийся идентификатор {identifier!r}")
            else:
                ids.add(str(identifier))
        return ids

    def scan_forbidden_keys(self, value: Any, path: str = "$") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{path}.{key}"
                if key in FORBIDDEN_KEYS:
                    self.error(child_path, "содержательный анализ или универсальный балл не входит в АТОМ-028")
                self.scan_forbidden_keys(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                self.scan_forbidden_keys(child, f"{path}[{index}]")

    def validate(self) -> None:
        root = self.require_mapping(self.package, "$")
        if not root:
            return

        self.require_keys(
            root,
            "$",
            [
                "atom",
                "atom_version",
                "package_status",
                "research_assignment",
                "access",
                "data_requests",
                "sources",
                "raw_snapshots",
                "transformations",
                "joins",
                "datasets",
                "human_decisions",
                "readiness_by_question",
                "routing",
                "artifacts",
                "substantive_analysis_performed",
                "limitations",
            ],
        )

        if str(root.get("atom")) != "028":
            self.error("$.atom", "ожидалось значение '028'")
        if str(root.get("atom_version")) != "0.3":
            self.error("$.atom_version", "валидатор рассчитан на версию '0.3'")

        status = root.get("package_status")
        if status not in PACKAGE_STATUSES:
            self.error("$.package_status", f"недопустимый статус {status!r}")
        ready = status == "ready_for_analysis"

        if root.get("substantive_analysis_performed") is not False:
            self.error("$.substantive_analysis_performed", "должно быть false: содержательный анализ выполняется следующим атомом")

        self.scan_forbidden_keys(root)
        question_ids = self.validate_assignment(root.get("research_assignment"))
        self.validate_access(root.get("access"), ready)

        requests = self.require_list(root.get("data_requests"), "$.data_requests")
        request_ids = self.validate_requests(requests, question_ids)
        sources = self.require_list(root.get("sources"), "$.sources")
        source_ids = self.validate_sources(sources, ready)
        snapshots = self.require_list(root.get("raw_snapshots"), "$.raw_snapshots")
        snapshot_ids = self.validate_snapshots(snapshots, source_ids, ready)
        transformations = self.require_list(root.get("transformations"), "$.transformations")
        self.validate_transformations(transformations)
        joins = self.require_list(root.get("joins"), "$.joins")
        ambiguous_linkage = self.validate_joins(joins)
        datasets = self.require_list(root.get("datasets"), "$.datasets")
        dataset_ids = self.validate_datasets(datasets, snapshot_ids, ready)
        decisions = self.require_list(root.get("human_decisions"), "$.human_decisions")
        self.validate_human_decisions(decisions, ready, ambiguous_linkage)
        readiness = self.require_list(root.get("readiness_by_question"), "$.readiness_by_question")
        self.validate_readiness(readiness, question_ids, dataset_ids, ready)
        routing = self.require_list(root.get("routing"), "$.routing")
        self.validate_routing(routing, question_ids, dataset_ids, ready)
        self.validate_artifacts(root.get("artifacts"), datasets, ready)

        if ready:
            if not requests:
                self.error("$.data_requests", "готовый пакет должен содержать АРТ-072")
            if not sources:
                self.error("$.sources", "готовый пакет должен содержать хотя бы один квалифицированный источник")
            if not snapshots:
                self.error("$.raw_snapshots", "готовый пакет должен ссылаться на неизменяемый снимок или воспроизводимое извлечение")
            if not datasets:
                self.error("$.datasets", "готовый пакет должен содержать хотя бы один подготовленный АРТ-018")
            if not root.get("limitations"):
                self.warn("$.limitations", "для готового пакета обычно ожидаются явные ограничения; подтвердить, что список действительно пуст")

        self.check_request_readiness_consistency(requests, readiness, request_ids)

    def validate_assignment(self, value: Any) -> set[str]:
        obj = self.require_mapping(value, "$.research_assignment")
        self.require_fields(obj, "$.research_assignment", ["id", "version", "purpose", "decision", "questions"])
        questions = self.require_list(obj.get("questions"), "$.research_assignment.questions")
        if not questions:
            self.error("$.research_assignment.questions", "нужен хотя бы один исследовательский вопрос")
        for index, question in enumerate(questions):
            q = self.require_mapping(question, f"$.research_assignment.questions[{index}]")
            self.require_fields(q, f"$.research_assignment.questions[{index}]", ["id", "text"])
        return self.unique_ids(questions, "$.research_assignment.questions")

    def validate_access(self, value: Any, ready: bool) -> None:
        obj = self.require_mapping(value, "$.access")
        self.require_fields(obj, "$.access", ["authorized", "owner", "allowed_purpose", "sensitivity_mode", "minimization_applied"])
        if ready and obj.get("authorized") is not True:
            self.error("$.access.authorized", "готовый пакет требует явной человеческой авторизации")
        if ready and obj.get("minimization_applied") is not True:
            self.error("$.access.minimization_applied", "готовый пакет должен фиксировать минимизацию данных")

    def validate_requests(self, items: list[Any], question_ids: set[str]) -> set[str]:
        for index, item in enumerate(items):
            path = f"$.data_requests[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(
                obj,
                path,
                [
                    "id", "question_ids", "uncertainty", "required_evidence", "minimal_fields",
                    "grain", "period", "purpose", "priority", "sensitivity", "acceptable_alternative",
                    "status", "consequence_if_unavailable", "next_step",
                ],
            )
            refs = self.require_list(obj.get("question_ids"), f"{path}.question_ids")
            for ref in refs:
                if str(ref) not in question_ids:
                    self.error(f"{path}.question_ids", f"неизвестный вопрос {ref!r}")
            if obj.get("status") not in REQUEST_STATUSES:
                self.error(f"{path}.status", f"недопустимый статус {obj.get('status')!r}")
            fields = self.require_list(obj.get("minimal_fields"), f"{path}.minimal_fields")
            if not fields:
                self.error(f"{path}.minimal_fields", "запрос должен быть минимально конкретизирован")
        return self.unique_ids(items, "$.data_requests")

    def validate_sources(self, items: list[Any], ready: bool) -> set[str]:
        required = [
            "id", "version", "system", "owner", "source_of_truth_status", "operational_purpose",
            "record_generation_process", "record_trigger", "unit_of_observation", "grain",
            "population_coverage", "temporal_semantics", "schema_version", "keys",
            "extraction", "access_constraints", "semantic_status", "quality_profile", "readiness_status",
        ]
        for index, item in enumerate(items):
            path = f"$.sources[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, required)
            if obj.get("readiness_status") not in SOURCE_READINESS:
                self.error(f"{path}.readiness_status", "недопустимый статус пригодности источника")
            if ready and obj.get("readiness_status") == "ready" and obj.get("semantic_status") != "confirmed":
                self.error(f"{path}.semantic_status", "источник со статусом ready требует подтверждённой семантики")
            if ready and obj.get("readiness_status") == "ready" and obj.get("source_of_truth_status") == "unknown":
                self.error(f"{path}.source_of_truth_status", "для ready-источника неизвестность должна быть разрешена или сохранена как конфликт")
        return self.unique_ids(items, "$.sources")

    def validate_snapshots(self, items: list[Any], source_ids: set[str], ready: bool) -> set[str]:
        for index, item in enumerate(items):
            path = f"$.raw_snapshots[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["id", "source_id", "ref", "extracted_at", "immutable", "control_counts"])
            if str(obj.get("source_id")) not in source_ids:
                self.error(f"{path}.source_id", "ссылка на неизвестный источник")
            if obj.get("immutable") is not True and not obj.get("reproducible_extraction"):
                self.error(path, "нужен неизменяемый снимок либо воспроизводимое извлечение")
            if not obj.get("checksum") and not obj.get("source_version"):
                self.warn(path, "нет контрольной суммы или версии источника")
            if ready and not obj.get("control_counts"):
                self.error(f"{path}.control_counts", "для готового пакета нужны контрольные числа снимка")
        return self.unique_ids(items, "$.raw_snapshots")

    def validate_transformations(self, items: list[Any]) -> None:
        for index, item in enumerate(items):
            path = f"$.transformations[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["id", "input_ids", "output_id", "rule_or_code_ref", "control_counts"])
            if obj.get("manual_cell_edits") is True:
                self.error(f"{path}.manual_cell_edits", "ручные исправления без воспроизводимого правила запрещены")
            if obj.get("imputation_applied") is True and not obj.get("approved_deterministic_rule"):
                self.error(path, "импутация требует утверждённого детерминированного предметного правила")

    def validate_joins(self, items: list[Any]) -> bool:
        ambiguous = False
        for index, item in enumerate(items):
            path = f"$.joins[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(
                obj,
                path,
                ["id", "left_id", "right_id", "keys", "cardinality", "control_counts", "entity_resolution", "ambiguous_handling"],
            )
            if obj.get("cardinality") not in {"1:1", "1:N", "N:1", "N:M"}:
                self.error(f"{path}.cardinality", "ожидалось 1:1, 1:N, N:1 или N:M")
            if obj.get("ambiguous_handling") in {"forced", "force_match", "forced_match"}:
                self.error(f"{path}.ambiguous_handling", "неоднозначные сущности нельзя принудительно связывать")
            if obj.get("ambiguous_count", 0):
                ambiguous = True
        return ambiguous

    def validate_datasets(self, items: list[Any], snapshot_ids: set[str], ready: bool) -> set[str]:
        required = [
            "id", "version", "role", "ref", "raw_snapshot_refs", "unit_of_observation", "grain",
            "population_coverage", "temporal_semantics", "variable_dictionary", "missing_semantics",
            "lineage", "permissions", "quality_profile", "next_routes",
        ]
        prepared_count = 0
        for index, item in enumerate(items):
            path = f"$.datasets[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, required)
            if obj.get("role") == "prepared_dataset":
                prepared_count += 1
            elif obj.get("role") not in {"raw_snapshot", "analytic_sample"}:
                self.error(f"{path}.role", "ожидалась роль raw_snapshot, prepared_dataset или analytic_sample")
            refs = self.require_list(obj.get("raw_snapshot_refs"), f"{path}.raw_snapshot_refs")
            for ref in refs:
                if str(ref) not in snapshot_ids:
                    self.error(f"{path}.raw_snapshot_refs", f"неизвестный снимок {ref!r}")
            routes = self.require_list(obj.get("next_routes"), f"{path}.next_routes")
            for route in routes:
                if str(route).zfill(3) not in ROUTES:
                    self.error(f"{path}.next_routes", f"неизвестный маршрут {route!r}")
            if not isinstance(obj.get("variable_dictionary"), list) or not obj.get("variable_dictionary"):
                self.error(f"{path}.variable_dictionary", "нужен непустой словарь переменных")
            if not obj.get("checksum") and not obj.get("dataset_version_ref"):
                self.warn(path, "нет контрольной суммы или внешней версии набора")
        if ready and prepared_count == 0:
            self.error("$.datasets", "готовый пакет должен содержать роль prepared_dataset")
        return self.unique_ids(items, "$.datasets")

    def validate_human_decisions(self, items: list[Any], ready: bool, ambiguous_linkage: bool) -> None:
        approved: set[str] = set()
        for index, item in enumerate(items):
            path = f"$.human_decisions[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["checkpoint", "actor", "status", "decision", "rationale"])
            if obj.get("status") == "approved":
                approved.add(str(obj.get("checkpoint")))
        if ready:
            for checkpoint in ("access", "semantics", "release"):
                if checkpoint not in approved:
                    self.error("$.human_decisions", f"нет утверждённой контрольной точки {checkpoint!r}")
            if ambiguous_linkage and "sensitive_linkage" not in approved:
                self.error("$.human_decisions", "неоднозначное связывание требует утверждения sensitive_linkage")

    def validate_readiness(
        self, items: list[Any], question_ids: set[str], dataset_ids: set[str], ready: bool
    ) -> None:
        seen: set[str] = set()
        actionable = 0
        for index, item in enumerate(items):
            path = f"$.readiness_by_question[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["question_id", "status", "dataset_ids", "limitations", "prohibited_claims"])
            question_id = str(obj.get("question_id"))
            if question_id not in question_ids:
                self.error(f"{path}.question_id", "неизвестный исследовательский вопрос")
            if question_id in seen:
                self.error(f"{path}.question_id", "дублирующая запись готовности")
            seen.add(question_id)
            if obj.get("status") not in READINESS_STATUSES:
                self.error(f"{path}.status", "ожидался ready, limited или blocked")
            refs = self.require_list(obj.get("dataset_ids"), f"{path}.dataset_ids")
            for ref in refs:
                if str(ref) not in dataset_ids:
                    self.error(f"{path}.dataset_ids", f"неизвестный набор {ref!r}")
            if obj.get("status") in {"ready", "limited"}:
                actionable += 1
                if not refs:
                    self.error(f"{path}.dataset_ids", "ready/limited вопрос должен ссылаться на подготовленный набор")
        missing = question_ids - seen
        if ready and missing:
            self.error("$.readiness_by_question", f"нет статуса для вопросов: {sorted(missing)}")
        if ready and actionable == 0:
            self.error("$.readiness_by_question", "ready_for_analysis требует хотя бы одного ready/limited вопроса")

    def validate_routing(
        self, items: list[Any], question_ids: set[str], dataset_ids: set[str], ready: bool
    ) -> None:
        for index, item in enumerate(items):
            path = f"$.routing[{index}]"
            obj = self.require_mapping(item, path)
            self.require_fields(obj, path, ["question_id", "dataset_ids", "target_atom", "reason", "limitations"])
            if str(obj.get("question_id")) not in question_ids:
                self.error(f"{path}.question_id", "неизвестный исследовательский вопрос")
            target = str(obj.get("target_atom")).zfill(3)
            if target not in ROUTES:
                self.error(f"{path}.target_atom", f"недопустимый маршрут {target!r}")
            refs = self.require_list(obj.get("dataset_ids"), f"{path}.dataset_ids")
            for ref in refs:
                if str(ref) not in dataset_ids:
                    self.error(f"{path}.dataset_ids", f"неизвестный набор {ref!r}")
        if ready and not items:
            self.error("$.routing", "готовый пакет должен указать хотя бы один следующий маршрут")

    def validate_artifacts(self, value: Any, datasets: list[Any], ready: bool) -> None:
        obj = self.require_mapping(value, "$.artifacts")
        for name in ("ART-072", "ART-073", "ART-018", "ART-074"):
            if name not in obj:
                self.error(f"$.artifacts.{name}", "обязательная артефактная оболочка отсутствует")
            elif ready and name != "ART-018" and (not isinstance(obj[name], dict) or not obj[name]):
                self.error(f"$.artifacts.{name}", "готовый пакет требует непустую артефактную оболочку")
        art018 = obj.get("ART-018")
        if not isinstance(art018, list):
            self.error("$.artifacts.ART-018", "ожидался массив ссылок/описаний наборов")
        elif ready and len(art018) != len(datasets):
            self.error("$.artifacts.ART-018", "число оболочек АРТ-018 не совпадает с числом datasets")

    def check_request_readiness_consistency(
        self, requests: list[Any], readiness: list[Any], request_ids: set[str]
    ) -> None:
        del request_ids  # reserved for future cross-reference expansion
        blocked_questions = {
            str(item.get("question_id"))
            for item in readiness
            if isinstance(item, dict) and item.get("status") == "blocked"
        }
        for index, request in enumerate(requests):
            if not isinstance(request, dict):
                continue
            if request.get("priority") != "critical":
                continue
            if request.get("status") in {"provided", "partial"}:
                continue
            linked = {str(q) for q in request.get("question_ids", [])}
            if not linked or not linked.issubset(blocked_questions):
                self.warn(
                    f"$.data_requests[{index}]",
                    "критичный неполученный запрос должен блокировать/ограничивать связанные вопросы",
                )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate an ATOM-028 internal-data package")
    parser.add_argument("package", type=Path, help="Path to internal-data-package.json")
    parser.add_argument("--report-json", type=Path, help="Optional path for a JSON validation report")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        package = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR: file not found: {args.package}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2

    validator = Validator(package)
    validator.validate()
    report = {
        "valid": not validator.errors,
        "errors": validator.errors,
        "warnings": validator.warnings,
    }

    if args.report_json:
        args.report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for message in validator.errors:
        print(f"ERROR: {message}")
    for message in validator.warnings:
        print(f"WARNING: {message}")

    if validator.errors:
        print(f"FAILED: {len(validator.errors)} error(s), {len(validator.warnings)} warning(s)")
        return 1

    print(f"PASS: 0 errors, {len(validator.warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
