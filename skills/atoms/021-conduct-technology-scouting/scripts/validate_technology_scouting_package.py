#!/usr/bin/env python3
"""Validate an ATOM-021 technology-scouting JSON package.

The validator checks structure, references, human gates, stopping conditions,
and completion invariants. It cannot establish that a real-world property is
true, that the open market was searched exhaustively, that a source is
authoritative, or that an approver had authority.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any


ROOT_STATUSES = {
    "qualifying",
    "scoping",
    "designing_search",
    "searching",
    "expanding",
    "normalizing",
    "filtering",
    "confirming",
    "comparing",
    "shortlisting",
    "pending_human_approval",
    "blocked_inputs",
    "blocked_access",
    "scope_change_required",
    "not_applicable",
    "partial",
    "blocked",
    "complete",
}
SEARCH_MODES = {"targeted", "exploratory"}
PROFILES = {
    "standalone",
    "pb001_disrupt",
    "pb002_quarterly_trends",
    "pb003_innovation_potential",
}
CRITICALITIES = {"low", "medium", "high"}
SOURCE_CLASSES = {
    "peer_reviewed_primary",
    "scientific_database",
    "patent_record",
    "official_registry_or_certification",
    "developer_technical_documentation",
    "startup_or_technology_catalog",
    "venture_or_deal_database",
    "university_or_accelerator_portfolio",
    "conference_program",
    "industry_catalog",
    "expert_network",
    "company_primary",
    "independent_research",
    "news_or_press",
    "search_result",
    "other_defined",
}
SOURCE_ROLES = {"discovery", "confirmation"}
SUITABILITY = {"suitable", "suitable_with_caveat", "discovery_only", "do_not_use"}
ITERATION_TYPES = {"primary", "expansion", "targeted_confirmation", "gap_closure"}
ENTITY_TYPES = {
    "technology_class",
    "concrete_solution",
    "startup_solution",
    "company_solution",
    "research_output",
    "open_source_project",
    "other_defined",
}
MANDATORY_STATUSES = {"pass", "fail", "unknown", "not_applicable"}
CONFIDENCE = {"low", "medium", "high", "unknown"}
TECHNICAL_FIT = {"fit", "partial_fit", "not_fit", "unknown"}
ORGANIZATIONAL_READINESS = {
    "ready_signal",
    "partial_signal",
    "not_ready_signal",
    "unknown",
    "not_applicable",
}
CANDIDATE_STATUSES = {"longlist", "shortlist", "reserve", "excluded"}
HANDOFF_STATUSES = {"draft", "partial", "blocked", "pending_human_approval", "ready"}
APPROVAL_STATUSES = {"pending", "approved", "approved_with_changes", "rejected", "not_required"}
APPROVED = {"approved", "approved_with_changes"}
ESCALATION_TRIGGERS = {
    "criteria_conflict",
    "mandatory_data_missing",
    "weight_sensitivity",
    "scope_change",
    "identity_conflict",
    "source_conflict",
    "strategic_risk",
    "ethical_risk",
    "legal_risk",
    "other_defined",
}
ESCALATION_STATUSES = {"open", "pending", "resolved", "accepted_risk", "rejected"}
ROUTE_ATOMS = {
    "002",
    "014",
    "016",
    "017",
    "022",
    "023",
    "024",
    "025",
    "041",
    "042",
    "043",
    "044",
    "045",
    "046",
    "047",
    "048",
    "049",
    "050",
    "051",
    "052",
    "053",
    "054",
    "055",
    "056",
    "057",
    "058",
    "059",
    "060",
    "061",
    "062",
    "063",
    "064",
    "065",
    "066",
    "067",
    "068",
    "080",
    "087",
    "external_technical_test",
    "external_legal_review",
    "external_commercial_review",
    "external_procurement_review",
    "other_defined",
}
EXPECTED_OUTPUTS = {"АРТ-004", "АРТ-005", "АРТ-006", "АРТ-007"}
STOPPING_FLAGS = {
    "required_fields_covered",
    "mandatory_channels_covered_or_documented",
    "expansion_iteration_completed",
    "diminishing_returns_observed",
    "shortlist_evidence_sufficient_for_primary_selection",
    "residual_uncertainties_routed",
}


@dataclass(frozen=True)
class Issue:
    severity: str
    path: str
    message: str

    def render(self) -> str:
        return f"{self.severity.upper():7} {self.path}: {self.message}"


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


class Validator:
    def __init__(self, data: Any) -> None:
        self.data = data
        self.issues: list[Issue] = []
        self.complete = isinstance(data, dict) and data.get("status") == "complete"
        self.source_ids: set[str] = set()
        self.source_records: dict[str, dict[str, Any]] = {}
        self.candidate_ids: set[str] = set()
        self.candidate_statuses: dict[str, str] = {}
        self.dedup_keys: dict[str, str] = {}
        self.search_field_ids: set[str] = set()
        self.iteration_types: set[str] = set()
        self.mandatory_criterion_ids: set[str] = set()
        self.comparative_criterion_ids: set[str] = set()
        self.weights_present = False
        self.deferred_source_candidate_refs: list[tuple[str, str]] = []
        self.root_mode: str | None = None
        self.root_profile: str | None = None

    def error(self, path: str, message: str) -> None:
        self.issues.append(Issue("error", path, message))

    def warn(self, path: str, message: str) -> None:
        self.issues.append(Issue("warning", path, message))

    def incomplete(self, path: str, message: str) -> None:
        (self.error if self.complete else self.warn)(path, message)

    def require_dict(self, parent: dict[str, Any], key: str, path: str) -> dict[str, Any]:
        value = parent.get(key)
        if not isinstance(value, dict):
            self.error(f"{path}.{key}", "ожидается объект")
            return {}
        return value

    def require_list(self, parent: dict[str, Any], key: str, path: str) -> list[Any]:
        value = parent.get(key)
        if not isinstance(value, list):
            self.error(f"{path}.{key}", "ожидается массив")
            return []
        return value

    def require_text(self, parent: dict[str, Any], key: str, path: str) -> str:
        value = parent.get(key)
        if not nonempty(value):
            self.incomplete(f"{path}.{key}", "требуется непустой текст")
            return ""
        return value.strip()

    def require_string(self, parent: dict[str, Any], key: str, path: str) -> str:
        value = parent.get(key)
        if not isinstance(value, str):
            self.error(f"{path}.{key}", "ожидается строка")
            return ""
        return value

    def check_enum(self, value: Any, allowed: set[str], path: str) -> None:
        if value not in allowed:
            self.error(path, f"недопустимое значение {value!r}; ожидается одно из {sorted(allowed)}")

    def check_iso_date(self, value: Any, path: str) -> None:
        if not nonempty(value):
            self.incomplete(path, "требуется дата ISO YYYY-MM-DD")
            return
        try:
            date.fromisoformat(value)
        except ValueError:
            self.error(path, "ожидается дата ISO YYYY-MM-DD")

    def check_count(self, value: Any, path: str) -> None:
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            self.error(path, "ожидается неотрицательное целое число либо null")

    def validate(self) -> list[Issue]:
        if not isinstance(self.data, dict):
            return [Issue("error", "$", "корень JSON должен быть объектом")]

        data = self.data
        if data.get("schema_version") != "0.3":
            self.error("$.schema_version", "ожидается схема 0.3")
        if data.get("atom") != "021":
            self.error("$.atom", "ожидается АТОМ 021")
        self.check_enum(data.get("status"), ROOT_STATUSES, "$.status")
        self.check_enum(data.get("search_mode"), SEARCH_MODES, "$.search_mode")
        self.check_enum(data.get("execution_profile"), PROFILES, "$.execution_profile")
        self.root_mode = data.get("search_mode")
        self.root_profile = data.get("execution_profile")

        context = self.require_dict(data, "execution_context", "$")
        art_001 = self.require_dict(data, "art_001", "$")
        art_004 = self.require_dict(data, "art_004", "$")
        art_005 = self.require_dict(data, "art_005", "$")
        art_006 = self.require_dict(data, "art_006", "$")
        art_007 = self.require_dict(data, "art_007", "$")
        gates = self.require_dict(data, "human_gates", "$")

        self.validate_context(context)
        self.validate_art_001(art_001)
        self.validate_art_004(art_004)
        self.validate_art_005(art_005)
        self.validate_art_006(art_006)
        self.validate_art_007(art_007)
        self.validate_human_gates(gates)
        self.validate_deferred_refs()
        return self.issues

    def validate_context(self, context: dict[str, Any]) -> None:
        path = "$.execution_context"
        for key in ("run_id", "owner", "purpose", "supported_decision"):
            self.require_text(context, key, path)
        self.check_iso_date(context.get("research_date"), f"{path}.research_date")
        self.check_iso_date(context.get("date_cutoff"), f"{path}.date_cutoff")
        self.check_enum(context.get("criticality"), CRITICALITIES, f"{path}.criticality")

        inputs = self.require_list(context, "input_artifacts", path)
        seen_art_001 = False
        for idx, item in enumerate(inputs):
            ipath = f"{path}.input_artifacts[{idx}]"
            if not isinstance(item, dict):
                self.error(ipath, "ожидается объект")
                continue
            artifact_id = self.require_text(item, "artifact_id", ipath)
            self.require_text(item, "version", ipath)
            seen_art_001 = seen_art_001 or artifact_id == "АРТ-001"
        if not seen_art_001:
            self.incomplete(f"{path}.input_artifacts", "должна присутствовать версия АРТ-001")

        tools = self.require_list(context, "tool_access", path)
        if self.complete and not tools:
            self.error(f"{path}.tool_access", "complete требует фактически использованную поисковую поверхность")
        for idx, item in enumerate(tools):
            if not nonempty(item):
                self.error(f"{path}.tool_access[{idx}]", "ожидается непустое имя поверхности")

        for key in ("access_limitations", "content_handling_constraints", "limitations"):
            self.require_list(context, key, path)

    def validate_art_001(self, artifact: dict[str, Any]) -> None:
        path = "$.art_001"
        if artifact.get("artifact_id") != "АРТ-001":
            self.error(f"{path}.artifact_id", "ожидается АРТ-001")
        self.require_text(artifact, "version", path)
        if artifact.get("target_atom") != "021":
            self.error(f"{path}.target_atom", "ожидается целевой атом 021")
        for key in (
            "problem_or_required_function",
            "application_scenario",
            "intended_result",
            "supported_decision",
            "sufficiency_criterion",
            "owner",
        ):
            self.require_text(artifact, key, path)

        scope = self.require_dict(artifact, "scope", path)
        for key in ("geography", "horizon"):
            self.require_text(scope, key, f"{path}.scope")
        for key in ("inclusions", "exclusions", "carrier_types"):
            values = self.require_list(scope, key, f"{path}.scope")
            if self.complete and key in {"inclusions", "carrier_types"} and not values:
                self.error(f"{path}.scope.{key}", "complete требует непустой список")

        for key in ("known_items", "constraints", "allowed_sources", "provided_inputs"):
            self.require_list(artifact, key, path)

        expected = self.require_list(artifact, "expected_outputs", path)
        missing = EXPECTED_OUTPUTS - {item for item in expected if isinstance(item, str)}
        if missing:
            self.incomplete(f"{path}.expected_outputs", f"отсутствуют {sorted(missing)}")

    def validate_art_004(self, artifact: dict[str, Any]) -> None:
        path = "$.art_004"
        if artifact.get("artifact_id") != "АРТ-004":
            self.error(f"{path}.artifact_id", "ожидается АРТ-004")
        self.require_text(artifact, "version", path)
        sources = self.require_list(artifact, "sources", path)
        if self.complete and not sources:
            self.error(f"{path}.sources", "complete требует использованные источники")

        for idx, source in enumerate(sources):
            spath = f"{path}.sources[{idx}]"
            if not isinstance(source, dict):
                self.error(spath, "ожидается объект")
                continue
            source_id = self.require_text(source, "source_id", spath)
            if source_id:
                if source_id in self.source_ids:
                    self.error(f"{spath}.source_id", "дублирующий ИД источника")
                self.source_ids.add(source_id)
                self.source_records[source_id] = source
            self.require_text(source, "title_or_description", spath)
            self.require_text(source, "locator_or_identifier", spath)
            self.check_iso_date(source.get("accessed_at"), f"{spath}.accessed_at")
            self.check_enum(source.get("source_class"), SOURCE_CLASSES, f"{spath}.source_class")
            roles = self.require_list(source, "roles", spath)
            if not roles:
                self.incomplete(f"{spath}.roles", "требуется роль discovery/confirmation")
            for ridx, role in enumerate(roles):
                self.check_enum(role, SOURCE_ROLES, f"{spath}.roles[{ridx}]")
            self.check_enum(source.get("suitability"), SUITABILITY, f"{spath}.suitability")
            self.require_list(source, "confirmed_properties", spath)
            self.require_list(source, "caveats", spath)
            for candidate_id in self.require_list(source, "confirmed_candidate_ids", spath):
                if nonempty(candidate_id):
                    self.deferred_source_candidate_refs.append((f"{spath}.confirmed_candidate_ids", candidate_id))
                else:
                    self.error(f"{spath}.confirmed_candidate_ids", "ожидаются непустые ИД")

    def validate_art_005(self, artifact: dict[str, Any]) -> None:
        path = "$.art_005"
        if artifact.get("artifact_id") != "АРТ-005":
            self.error(f"{path}.artifact_id", "ожидается АРТ-005")
        self.require_text(artifact, "version", path)
        searches = self.require_list(artifact, "searches", path)
        if self.complete and not searches:
            self.error(f"{path}.searches", "complete требует журнал фактически выполненного поиска")
        search_ids: set[str] = set()

        for idx, search in enumerate(searches):
            spath = f"{path}.searches[{idx}]"
            if not isinstance(search, dict):
                self.error(spath, "ожидается объект")
                continue
            search_id = self.require_text(search, "search_id", spath)
            if search_id in search_ids:
                self.error(f"{spath}.search_id", "дублирующий ИД поиска")
            search_ids.add(search_id)
            field_id = self.require_text(search, "search_field_id", spath)
            if field_id:
                self.search_field_ids.add(field_id)
            self.check_iso_date(search.get("executed_at"), f"{spath}.executed_at")
            self.require_text(search, "channel_or_database", spath)
            self.require_text(search, "query", spath)
            self.require_list(search, "constraints", spath)
            self.check_count(search.get("result_count"), f"{spath}.result_count")
            self.require_text(search, "selection_rule", spath)
            self.check_count(search.get("included_count"), f"{spath}.included_count")
            result_count = search.get("result_count")
            included_count = search.get("included_count")
            if isinstance(result_count, int) and isinstance(included_count, int) and included_count > result_count:
                self.error(f"{spath}.included_count", "не может превышать result_count")
            iteration = search.get("iteration_type")
            self.check_enum(iteration, ITERATION_TYPES, f"{spath}.iteration_type")
            if isinstance(iteration, str):
                self.iteration_types.add(iteration)
            self.require_list(search, "new_terms_or_links", spath)
            self.require_string(search, "comments", spath)

        if self.complete and "primary" not in self.iteration_types:
            self.error(f"{path}.searches", "complete требует первичную итерацию")
        if self.complete and "expansion" not in self.iteration_types:
            self.error(f"{path}.searches", "complete требует расширяющую итерацию")

    def validate_art_006(self, artifact: dict[str, Any]) -> None:
        path = "$.art_006"
        if artifact.get("artifact_id") != "АРТ-006":
            self.error(f"{path}.artifact_id", "ожидается АРТ-006")
        self.require_text(artifact, "version", path)
        candidates = self.require_list(artifact, "candidates", path)

        for idx, candidate in enumerate(candidates):
            cpath = f"{path}.candidates[{idx}]"
            if not isinstance(candidate, dict):
                self.error(cpath, "ожидается объект")
                continue
            candidate_id = self.require_text(candidate, "candidate_id", cpath)
            if candidate_id:
                if candidate_id in self.candidate_ids:
                    self.error(f"{cpath}.candidate_id", "дублирующий ИД кандидата")
                self.candidate_ids.add(candidate_id)
            entity_type = candidate.get("entity_type")
            self.check_enum(entity_type, ENTITY_TYPES, f"{cpath}.entity_type")
            for key in ("technology_class", "technology_or_solution", "carrier_organization", "required_function_or_scenario"):
                self.require_text(candidate, key, cpath)

            identity = self.require_dict(candidate, "identity", cpath)
            self.require_text(identity, "official_name", f"{cpath}.identity")
            self.require_text(identity, "official_domain_or_registry", f"{cpath}.identity")
            self.require_text(identity, "jurisdiction", f"{cpath}.identity")
            dedup_key = self.require_text(identity, "dedup_key", f"{cpath}.identity")
            if dedup_key:
                if dedup_key in self.dedup_keys:
                    self.error(f"{cpath}.identity.dedup_key", f"дублирует кандидата {self.dedup_keys[dedup_key]}")
                self.dedup_keys[dedup_key] = candidate_id or cpath

            mandatory = self.require_list(candidate, "mandatory_criteria", cpath)
            mandatory_statuses: list[str] = []
            local_ids: set[str] = set()
            for midx, criterion in enumerate(mandatory):
                mpath = f"{cpath}.mandatory_criteria[{midx}]"
                if not isinstance(criterion, dict):
                    self.error(mpath, "ожидается объект")
                    continue
                criterion_id = self.require_text(criterion, "criterion_id", mpath)
                if criterion_id in local_ids:
                    self.error(f"{mpath}.criterion_id", "дублирующий критерий кандидата")
                local_ids.add(criterion_id)
                if criterion_id:
                    self.mandatory_criterion_ids.add(criterion_id)
                self.require_text(criterion, "criterion", mpath)
                status = criterion.get("status")
                self.check_enum(status, MANDATORY_STATUSES, f"{mpath}.status")
                if isinstance(status, str):
                    mandatory_statuses.append(status)
                self.validate_source_refs(criterion.get("evidence_source_ids"), f"{mpath}.evidence_source_ids")
                self.require_string(criterion, "notes", mpath)

            comparative = self.require_list(candidate, "comparative_criteria", cpath)
            local_ids = set()
            for cidx, criterion in enumerate(comparative):
                ppath = f"{cpath}.comparative_criteria[{cidx}]"
                if not isinstance(criterion, dict):
                    self.error(ppath, "ожидается объект")
                    continue
                criterion_id = self.require_text(criterion, "criterion_id", ppath)
                if criterion_id in local_ids:
                    self.error(f"{ppath}.criterion_id", "дублирующий критерий кандидата")
                local_ids.add(criterion_id)
                if criterion_id:
                    self.comparative_criterion_ids.add(criterion_id)
                self.require_text(criterion, "criterion", ppath)
                self.require_text(criterion, "assessment", ppath)
                self.check_enum(criterion.get("confidence"), CONFIDENCE, f"{ppath}.confidence")
                weight = criterion.get("weight")
                if weight is not None:
                    self.weights_present = True
                    if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight < 0:
                        self.error(f"{ppath}.weight", "ожидается неотрицательное число либо null")
                self.validate_source_refs(criterion.get("evidence_source_ids"), f"{ppath}.evidence_source_ids")
                self.require_string(criterion, "notes", ppath)

            confirming_ids = self.validate_source_refs(candidate.get("confirming_source_ids"), f"{cpath}.confirming_source_ids")
            self.check_enum(candidate.get("evidence_confidence"), CONFIDENCE, f"{cpath}.evidence_confidence")
            self.require_list(candidate, "maturity_signals", cpath)
            self.require_text(candidate, "geography_and_availability", cpath)
            technical_fit = candidate.get("technical_fit")
            organizational_readiness = candidate.get("organizational_readiness")
            self.check_enum(technical_fit, TECHNICAL_FIT, f"{cpath}.technical_fit")
            self.check_enum(organizational_readiness, ORGANIZATIONAL_READINESS, f"{cpath}.organizational_readiness")
            if entity_type == "startup_solution" and organizational_readiness == "not_applicable":
                self.error(f"{cpath}.organizational_readiness", "для стартапа организационная готовность оценивается отдельно")

            status = candidate.get("status")
            self.check_enum(status, CANDIDATE_STATUSES, f"{cpath}.status")
            if candidate_id and isinstance(status, str):
                self.candidate_statuses[candidate_id] = status
            exclusion_reason = candidate.get("exclusion_reason")
            if status == "excluded" and not nonempty(exclusion_reason):
                self.error(f"{cpath}.exclusion_reason", "исключённому кандидату требуется причина")
            if status != "excluded" and exclusion_reason not in (None, ""):
                self.warn(f"{cpath}.exclusion_reason", "причина исключения задана кандидату, который не исключён")
            self.require_list(candidate, "data_gaps", cpath)
            self.require_text(candidate, "next_check", cpath)

            if status == "shortlist":
                invalid = [value for value in mandatory_statuses if value not in {"pass", "not_applicable"}]
                if invalid:
                    self.error(f"{cpath}.mandatory_criteria", f"shortlist содержит неподтверждённые обязательные статусы {invalid}; используйте reserve")
                if technical_fit not in {"fit", "partial_fit"}:
                    self.error(f"{cpath}.technical_fit", "shortlist требует подтверждённый fit/partial_fit")
                if not confirming_ids:
                    self.error(f"{cpath}.confirming_source_ids", "shortlist требует подтверждающий источник")
                elif not self.has_usable_confirmation(confirming_ids):
                    self.error(f"{cpath}.confirming_source_ids", "нет пригодного источника с ролью confirmation")

    def validate_art_007(self, artifact: dict[str, Any]) -> None:
        path = "$.art_007"
        if artifact.get("artifact_id") != "АРТ-007":
            self.error(f"{path}.artifact_id", "ожидается АРТ-007")
        self.require_text(artifact, "version", path)
        passport = self.require_dict(artifact, "search_passport", path)
        if passport.get("search_mode") != self.root_mode:
            self.error(f"{path}.search_passport.search_mode", "не совпадает с корневым search_mode")
        if passport.get("execution_profile") != self.root_profile:
            self.error(f"{path}.search_passport.execution_profile", "не совпадает с корневым execution_profile")
        self.require_text(passport, "scope_summary", f"{path}.search_passport")
        self.require_text(passport, "required_function", f"{path}.search_passport")
        fields = self.require_list(passport, "search_fields", f"{path}.search_passport")
        field_set = {value for value in fields if nonempty(value)}
        if self.complete and not field_set:
            self.error(f"{path}.search_passport.search_fields", "complete требует поисковые поля")
        missing_logged_fields = self.search_field_ids - field_set
        if missing_logged_fields:
            self.error(f"{path}.search_passport.search_fields", f"не описаны поля журнала {sorted(missing_logged_fields)}")

        mandatory_ids = {value for value in self.require_list(passport, "mandatory_criteria_ids", f"{path}.search_passport") if nonempty(value)}
        comparative_ids = {value for value in self.require_list(passport, "comparative_criteria_ids", f"{path}.search_passport") if nonempty(value)}
        missing_mandatory = self.mandatory_criterion_ids - mandatory_ids
        missing_comparative = self.comparative_criterion_ids - comparative_ids
        if missing_mandatory:
            self.error(f"{path}.search_passport.mandatory_criteria_ids", f"не описаны критерии {sorted(missing_mandatory)}")
        if missing_comparative:
            self.error(f"{path}.search_passport.comparative_criteria_ids", f"не описаны критерии {sorted(missing_comparative)}")
        for key in ("channels_planned", "channels_completed", "channels_unavailable"):
            self.require_list(passport, key, f"{path}.search_passport")

        self.require_text(artifact, "landscape_overview", path)
        expected_refs = {
            "candidate_registry_ref": "АРТ-006",
            "source_registry_ref": "АРТ-004",
            "search_log_ref": "АРТ-005",
        }
        for key, expected in expected_refs.items():
            if artifact.get(key) != expected:
                self.error(f"{path}.{key}", f"ожидается {expected}")

        shortlist = self.validate_candidate_refs(artifact.get("shortlist_candidate_ids"), f"{path}.shortlist_candidate_ids", "shortlist")
        self.validate_candidate_refs(artifact.get("reserve_candidate_ids"), f"{path}.reserve_candidate_ids", "reserve")
        self.require_text(artifact, "exclusion_summary", path)
        self.require_list(artifact, "limitations", path)
        self.require_list(artifact, "open_questions", path)
        self.require_list(artifact, "recommended_next_checks", path)

        no_shortlist_reason = artifact.get("no_shortlist_reason")
        if not shortlist and not nonempty(no_shortlist_reason):
            self.incomplete(f"{path}.no_shortlist_reason", "пустой короткий список требует объяснения")

        stopping = self.require_dict(artifact, "stopping_rule", path)
        for key in STOPPING_FLAGS:
            value = stopping.get(key)
            if not isinstance(value, bool):
                self.error(f"{path}.stopping_rule.{key}", "ожидается boolean")
            elif self.complete and not value:
                self.error(f"{path}.stopping_rule.{key}", "complete требует true")
        if stopping.get("coverage_claim") != "sufficient_for_current_decision_not_exhaustive":
            self.error(f"{path}.stopping_rule.coverage_claim", "запрещено заявлять исчерпывающую полноту")
        self.require_text(stopping, "rationale", f"{path}.stopping_rule")

        routes = self.require_list(artifact, "routes", path)
        for idx, route in enumerate(routes):
            rpath = f"{path}.routes[{idx}]"
            if not isinstance(route, dict):
                self.error(rpath, "ожидается объект")
                continue
            self.check_enum(route.get("target_atom"), ROUTE_ATOMS, f"{rpath}.target_atom")
            for candidate_id in self.require_list(route, "candidate_ids", rpath):
                if candidate_id not in self.candidate_ids:
                    self.error(f"{rpath}.candidate_ids", f"неизвестный кандидат {candidate_id!r}")
            self.require_text(route, "question", rpath)
            self.require_text(route, "reason", rpath)

        handoff = artifact.get("handoff_status")
        self.check_enum(handoff, HANDOFF_STATUSES, f"{path}.handoff_status")
        if self.complete and handoff != "ready":
            self.error(f"{path}.handoff_status", "complete требует ready")

    def validate_human_gates(self, gates: dict[str, Any]) -> None:
        path = "$.human_gates"
        approvals: dict[str, str | None] = {}
        for key in ("profile_approval", "criteria_approval", "shortlist_approval"):
            decision = self.require_dict(gates, key, path)
            dpath = f"{path}.{key}"
            status = decision.get("status")
            self.check_enum(status, APPROVAL_STATUSES, f"{dpath}.status")
            approvals[key] = status if isinstance(status, str) else None
            if status in APPROVED:
                self.require_text(decision, "decided_by", dpath)
                self.check_iso_date(decision.get("decided_at"), f"{dpath}.decided_at")
            self.require_string(decision, "notes", dpath)

        criteria = gates.get("criteria_approval") if isinstance(gates.get("criteria_approval"), dict) else {}
        weights_approved = criteria.get("weights_approved")
        if not isinstance(weights_approved, bool):
            self.error(f"{path}.criteria_approval.weights_approved", "ожидается boolean")
        if self.weights_present and weights_approved is not True:
            self.error(f"{path}.criteria_approval.weights_approved", "веса присутствуют без человеческого утверждения")

        escalations = self.require_list(gates, "escalations", path)
        escalation_ids: set[str] = set()
        for idx, escalation in enumerate(escalations):
            epath = f"{path}.escalations[{idx}]"
            if not isinstance(escalation, dict):
                self.error(epath, "ожидается объект")
                continue
            issue_id = self.require_text(escalation, "issue_id", epath)
            if issue_id in escalation_ids:
                self.error(f"{epath}.issue_id", "дублирующий ИД эскалации")
            escalation_ids.add(issue_id)
            self.check_enum(escalation.get("trigger"), ESCALATION_TRIGGERS, f"{epath}.trigger")
            self.require_text(escalation, "description", epath)
            self.check_enum(escalation.get("status"), ESCALATION_STATUSES, f"{epath}.status")
            self.require_text(escalation, "decision", epath)

        if self.complete:
            for key, status in approvals.items():
                if status not in APPROVED:
                    self.error(f"{path}.{key}.status", "complete требует approved/approved_with_changes")

    def validate_source_refs(self, value: Any, path: str) -> list[str]:
        if not isinstance(value, list):
            self.error(path, "ожидается массив ИД источников")
            return []
        refs: list[str] = []
        for idx, source_id in enumerate(value):
            if not nonempty(source_id):
                self.error(f"{path}[{idx}]", "ожидается непустой ИД источника")
                continue
            refs.append(source_id)
            if source_id not in self.source_ids:
                self.error(f"{path}[{idx}]", f"неизвестный источник {source_id!r}")
        return refs

    def has_usable_confirmation(self, source_ids: list[str]) -> bool:
        for source_id in source_ids:
            source = self.source_records.get(source_id, {})
            roles = as_list(source.get("roles"))
            if "confirmation" in roles and source.get("suitability") in {"suitable", "suitable_with_caveat"}:
                return True
        return False

    def validate_candidate_refs(self, value: Any, path: str, expected_status: str) -> list[str]:
        if not isinstance(value, list):
            self.error(path, "ожидается массив ИД кандидатов")
            return []
        refs: list[str] = []
        for idx, candidate_id in enumerate(value):
            if candidate_id not in self.candidate_ids:
                self.error(f"{path}[{idx}]", f"неизвестный кандидат {candidate_id!r}")
                continue
            refs.append(candidate_id)
            actual = self.candidate_statuses.get(candidate_id)
            if actual != expected_status:
                self.error(f"{path}[{idx}]", f"статус кандидата {actual!r}, ожидается {expected_status!r}")
        return refs

    def validate_deferred_refs(self) -> None:
        for path, candidate_id in self.deferred_source_candidate_refs:
            if candidate_id not in self.candidate_ids:
                self.error(path, f"неизвестный кандидат {candidate_id!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an ATOM-021 technology-scouting package")
    parser.add_argument("package", type=Path, help="Path to a UTF-8 JSON package")
    args = parser.parse_args()

    try:
        data = json.loads(args.package.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"ERROR   $: файл не найден: {args.package}")
        return 2
    except json.JSONDecodeError as exc:
        print(f"ERROR   $: некорректный JSON: {exc}")
        return 2

    issues = Validator(data).validate()
    for issue in issues:
        print(issue.render())

    errors = sum(issue.severity == "error" for issue in issues)
    warnings = sum(issue.severity == "warning" for issue in issues)
    if errors:
        print(f"INVALID: errors={errors}, warnings={warnings}")
        return 1
    print(f"VALID: errors=0, warnings={warnings}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
