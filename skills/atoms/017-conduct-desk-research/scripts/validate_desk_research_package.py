#!/usr/bin/env python3
"""Validate an ATOM-017 desk-research JSON package.

The validator checks structure, cross-references, traceability, and completion
invariants. It cannot verify that a real-world claim is true, that a search was
complete, that a source is authoritative, or that an approver had authority.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT_STATUSES = {
    "qualifying",
    "scoping",
    "designing_search",
    "searching",
    "screening",
    "appraising",
    "extracting",
    "synthesizing",
    "pending_human_approval",
    "blocked_inputs",
    "blocked_access",
    "research_gap",
    "scope_change_required",
    "not_applicable",
    "partial",
    "blocked",
    "complete",
}
DEPTH_MODES = {"overview", "structured", "strict_systematic"}
PROFILES = {
    "standalone",
    "pb001_disrupt",
    "pb002_quarterly_trends",
    "pb003_innovation_potential",
}
CRITICALITIES = {"low", "medium", "high"}
SUBQUESTION_STATUSES = {
    "answered",
    "answered_with_caveat",
    "contested",
    "insufficient_evidence",
    "out_of_scope",
}
HANDOFF_STATUSES = {"draft", "partial", "blocked", "pending_human_approval", "ready"}
CLAIM_TYPES = {"fact", "source_estimate", "source_position", "interpretation", "assumption"}
EVIDENCE_STATUSES = {
    "supported_multi_source",
    "supported_single_source",
    "contested",
    "insufficient",
    "not_applicable",
}
EVIDENCE_RELATIONS = {"supports", "contradicts", "context_only"}
CONFLICT_TYPES = {
    "definition",
    "unit",
    "period",
    "geography",
    "sample",
    "method",
    "origin_dependency",
    "substantive",
    "other_defined",
}
RESOLUTION_STATUSES = {
    "resolved",
    "partially_resolved",
    "unresolved",
    "not_resolvable_with_available_evidence",
}
SOURCE_CLASSES = {
    "peer_reviewed_primary",
    "systematic_review",
    "official_statistics",
    "official_or_legal",
    "company_primary",
    "industry_report",
    "grey_literature",
    "news_or_press",
    "internal_document",
    "open_dataset",
    "other_defined",
}
ORIGIN_LEVELS = {"primary", "secondary", "tertiary", "unknown"}
SUITABILITY = {"suitable", "suitable_with_caveat", "do_not_use"}
ACCESS_STATUSES = {
    "full_text",
    "abstract_only",
    "metadata_only",
    "restricted_authorized",
    "restricted_unavailable",
    "broken_or_unverified",
}
STOPPING_STATUSES = {
    "continue",
    "sufficient_for_mode",
    "protocol_complete",
    "blocked_access",
    "insufficient_secondary_evidence",
}
APPROVAL_STATUSES = {"pending", "approved", "approved_with_changes", "rejected", "not_required"}
APPROVED = {"approved", "approved_with_changes"}
ROUTE_ATOMS = {
    "014",
    "016",
    "018",
    "019",
    "020",
    "021",
    "022",
    "023",
    "024",
    "025",
    "026",
    "027",
    "028",
    "029",
    "030",
    "031",
    "032",
    "033",
    "034",
    "035",
    "036",
    "037",
    "038",
    "039",
    "040",
    "053",
    "078",
    "079",
    "080",
    "081",
    "082",
    "083",
    "084",
    "087",
    "other_defined",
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
        self.depth_mode = data.get("depth_mode") if isinstance(data, dict) else None
        self.criticality: str | None = None
        self.ids: dict[str, str] = {}
        self.source_ids: set[str] = set()
        self.source_records: dict[str, dict[str, Any]] = {}
        self.claim_ids: set[str] = set()
        self.claim_records: dict[str, dict[str, Any]] = {}
        self.contradiction_ids: set[str] = set()
        self.search_ids: set[str] = set()
        self.subquestion_ids: set[str] = set()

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

    def add_id(self, value: Any, path: str) -> str:
        if not nonempty(value):
            self.error(path, "требуется устойчивый ИД")
            return ""
        value = value.strip()
        if value in self.ids:
            self.error(path, f"дублирует ИД из {self.ids[value]}")
        else:
            self.ids[value] = path
        return value

    def check_enum(self, value: Any, allowed: set[str], path: str) -> None:
        if value not in allowed:
            self.error(path, f"недопустимое значение {value!r}; ожидается одно из {sorted(allowed)}")

    def check_count(self, value: Any, path: str) -> None:
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            self.error(path, "ожидается неотрицательное целое число либо null")

    def validate(self) -> list[Issue]:
        if not isinstance(self.data, dict):
            return [Issue("error", "$", "корень JSON должен быть объектом")]
        self.validate_root()
        return self.issues

    def validate_root(self) -> None:
        d = self.data
        if d.get("schema_version") != "0.4":
            self.error("$.schema_version", "ожидается схема 0.4")
        if d.get("atom") != "017":
            self.error("$.atom", "ожидается АТОМ 017")
        self.check_enum(d.get("status"), ROOT_STATUSES, "$.status")
        self.check_enum(d.get("depth_mode"), DEPTH_MODES, "$.depth_mode")
        self.check_enum(d.get("execution_profile"), PROFILES, "$.execution_profile")

        context = self.require_dict(d, "execution_context", "$")
        art_001 = self.require_dict(d, "art_001", "$")
        art_002 = self.require_dict(d, "art_002", "$")
        art_003 = self.require_dict(d, "art_003", "$")
        art_004 = self.require_dict(d, "art_004", "$")
        art_005 = self.require_dict(d, "art_005", "$")
        gates = self.require_dict(d, "human_gates", "$")

        self.validate_context(context)
        self.validate_art_001(art_001)
        self.validate_art_004(art_004)
        self.validate_art_003(art_003)
        self.validate_art_005(art_005)
        self.validate_art_002(art_002)
        self.validate_gates(gates)
        self.validate_cross_references(art_002, art_003, art_004, art_005)

    def validate_context(self, ctx: dict[str, Any]) -> None:
        path = "$.execution_context"
        for key in ("run_id", "research_date", "owner", "purpose", "supported_decision", "date_cutoff"):
            self.require_text(ctx, key, path)
        self.check_enum(ctx.get("criticality"), CRITICALITIES, f"{path}.criticality")
        self.criticality = ctx.get("criticality") if ctx.get("criticality") in CRITICALITIES else None
        for key in ("input_artifacts", "tool_access", "access_limitations", "content_handling_constraints", "limitations"):
            self.require_list(ctx, key, path)
        if self.data.get("execution_profile") == "pb002_quarterly_trends":
            if ctx.get("delta_policy") and not ctx.get("previous_package_ref"):
                self.incomplete(f"{path}.previous_package_ref", "для delta-политики нужна ссылка на предыдущий пакет")

    def validate_art_001(self, art: dict[str, Any]) -> None:
        path = "$.art_001"
        if art.get("artifact_id") != "АРТ-001":
            self.error(f"{path}.artifact_id", "ожидается АРТ-001")
        for key in (
            "version",
            "task_id",
            "research_question",
            "required_result",
            "purpose",
            "supported_decision",
            "expected_output",
            "sufficiency_criterion",
            "owner",
        ):
            self.require_text(art, key, path)
        if art.get("target_atom") != "017":
            self.error(f"{path}.target_atom", "задание должно быть адресовано атому 017")
        scope = self.require_dict(art, "scope", path)
        for key in ("included", "excluded"):
            self.require_list(scope, key, f"{path}.scope")
        for key in ("known_facts", "source_positions", "hypotheses", "ideas", "unknowns", "provided_inputs", "allowed_source_classes", "constraints"):
            self.require_list(art, key, path)

    def validate_art_004(self, art: dict[str, Any]) -> None:
        path = "$.art_004"
        if art.get("artifact_id") != "АРТ-004":
            self.error(f"{path}.artifact_id", "ожидается АРТ-004")
        self.require_text(art, "version", path)
        sources = self.require_list(art, "sources", path)
        if self.complete and not sources:
            self.error(f"{path}.sources", "complete требует хотя бы один реально использованный источник")
        for index, source in enumerate(sources):
            sp = f"{path}.sources[{index}]"
            if not isinstance(source, dict):
                self.error(sp, "ожидается объект источника")
                continue
            sid = self.add_id(source.get("source_id"), f"{sp}.source_id")
            if sid:
                self.source_ids.add(sid)
                self.source_records[sid] = source
            for key in ("title", "authors_or_owner", "publisher", "suitability_rationale"):
                self.require_text(source, key, sp)
            self.check_enum(source.get("source_class"), SOURCE_CLASSES, f"{sp}.source_class")
            self.check_enum(source.get("origin_level"), ORIGIN_LEVELS, f"{sp}.origin_level")
            self.check_enum(source.get("suitability"), SUITABILITY, f"{sp}.suitability")
            self.check_enum(source.get("access_status"), ACCESS_STATUSES, f"{sp}.access_status")
            if not nonempty(source.get("url_or_persistent_id")) and not nonempty(source.get("locator")):
                self.incomplete(sp, "нужна внешняя ссылка/устойчивый ИД либо внутренний локатор")
            if not as_list(source.get("search_entry_refs")) and source.get("discovery_method") != "provided_input":
                self.incomplete(sp, "нужна ссылка на запись поиска либо discovery_method=provided_input")
            for key in ("caveats",):
                if key in source:
                    self.require_list(source, key, sp)

    def validate_art_003(self, art: dict[str, Any]) -> None:
        path = "$.art_003"
        if art.get("artifact_id") != "АРТ-003":
            self.error(f"{path}.artifact_id", "ожидается АРТ-003")
        self.require_text(art, "version", path)
        self.require_text(art, "art_002_ref", path)
        claims = self.require_list(art, "claims", path)
        contradictions = self.require_list(art, "contradictions", path)
        if self.complete and not claims:
            self.error(f"{path}.claims", "complete требует матрицу утверждений")

        for index, claim in enumerate(claims):
            cp = f"{path}.claims[{index}]"
            if not isinstance(claim, dict):
                self.error(cp, "ожидается объект утверждения")
                continue
            cid = self.add_id(claim.get("claim_id"), f"{cp}.claim_id")
            if cid:
                self.claim_ids.add(cid)
                self.claim_records[cid] = claim
            self.require_text(claim, "statement", cp)
            self.require_text(claim, "subquestion_ref", cp)
            self.check_enum(claim.get("claim_type"), CLAIM_TYPES, f"{cp}.claim_type")
            self.check_enum(claim.get("evidence_status"), EVIDENCE_STATUSES, f"{cp}.evidence_status")
            if not isinstance(claim.get("key_claim"), bool):
                self.error(f"{cp}.key_claim", "ожидается boolean")
            evidence_links = self.require_list(claim, "evidence_links", cp)
            derived = self.require_list(claim, "derived_from_claim_refs", cp)
            self.require_list(claim, "caveats", cp)
            self.require_list(claim, "contradiction_refs", cp)
            if claim.get("claim_type") in {"fact", "source_estimate", "source_position"} and claim.get("key_claim") and not evidence_links:
                self.incomplete(f"{cp}.evidence_links", "ключевой факт/оценка/позиция требует доказательной ссылки")
            if claim.get("claim_type") == "interpretation" and not evidence_links and not derived:
                self.incomplete(cp, "интерпретация должна ссылаться на свидетельства или производные утверждения")
            if claim.get("claim_type") == "assumption" and not as_list(claim.get("caveats")):
                self.incomplete(f"{cp}.caveats", "допущение требует явной оговорки")
            for link_index, link in enumerate(evidence_links):
                lp = f"{cp}.evidence_links[{link_index}]"
                if not isinstance(link, dict):
                    self.error(lp, "ожидается объект доказательной связи")
                    continue
                self.require_text(link, "source_ref", lp)
                self.check_enum(link.get("relation"), EVIDENCE_RELATIONS, f"{lp}.relation")
                if link.get("relation") in {"supports", "contradicts"}:
                    self.require_text(link, "locator", lp)

        for index, conflict in enumerate(contradictions):
            xp = f"{path}.contradictions[{index}]"
            if not isinstance(conflict, dict):
                self.error(xp, "ожидается объект противоречия")
                continue
            xid = self.add_id(conflict.get("contradiction_id"), f"{xp}.contradiction_id")
            if xid:
                self.contradiction_ids.add(xid)
            self.require_list(conflict, "claim_refs", xp)
            self.require_list(conflict, "source_refs", xp)
            self.check_enum(conflict.get("conflict_type"), CONFLICT_TYPES, f"{xp}.conflict_type")
            self.check_enum(conflict.get("resolution_status"), RESOLUTION_STATUSES, f"{xp}.resolution_status")
            for key in ("analysis", "resolution_or_alternatives", "decision_impact"):
                self.require_text(conflict, key, xp)

    def validate_art_005(self, art: dict[str, Any]) -> None:
        path = "$.art_005"
        if art.get("artifact_id") != "АРТ-005":
            self.error(f"{path}.artifact_id", "ожидается АРТ-005")
        self.require_text(art, "version", path)
        protocol = self.require_dict(art, "protocol", path)
        entries = self.require_list(art, "entries", path)
        self.require_dict(art, "coverage_summary", path)
        stopping = self.require_dict(art, "stopping_decision", path)

        for key in ("research_question", "sufficiency_rule", "contradiction_policy", "deduplication_policy"):
            self.require_text(protocol, key, f"{path}.protocol")
        for key in ("subquestions", "source_classes", "search_terms", "languages", "inclusion_criteria", "exclusion_criteria", "protocol_changes"):
            self.require_list(protocol, key, f"{path}.protocol")
        if not isinstance(protocol.get("fixed_before_search"), bool):
            self.error(f"{path}.protocol.fixed_before_search", "ожидается boolean")

        if self.depth_mode == "strict_systematic":
            if protocol.get("fixed_before_search") is not True:
                self.error(f"{path}.protocol.fixed_before_search", "strict_systematic требует предварительно зафиксированный протокол")
            for key in ("databases_and_platforms", "full_search_strategies", "screening_procedure", "extraction_procedure", "completion_rule", "reporting_guidelines"):
                value = protocol.get(key)
                if isinstance(value, list):
                    if not value:
                        self.incomplete(f"{path}.protocol.{key}", "strict_systematic требует непустое значение")
                elif not nonempty(value):
                    self.incomplete(f"{path}.protocol.{key}", "strict_systematic требует непустое значение")
            guidelines = " ".join(str(x) for x in as_list(protocol.get("reporting_guidelines"))).lower()
            if "prisma 2020" not in guidelines or "prisma-s" not in guidelines:
                self.warn(f"{path}.protocol.reporting_guidelines", "проверьте применимость PRISMA 2020 и PRISMA-S и явно зафиксируйте решение")

        if self.complete and not entries:
            self.error(f"{path}.entries", "complete требует хотя бы одну запись фактического поиска")
        for index, entry in enumerate(entries):
            ep = f"{path}.entries[{index}]"
            if not isinstance(entry, dict):
                self.error(ep, "ожидается объект записи поиска")
                continue
            eid = self.add_id(entry.get("search_id"), f"{ep}.search_id")
            if eid:
                self.search_ids.add(eid)
            for key in ("searched_at", "database_or_source", "query", "operator_or_tool"):
                self.require_text(entry, key, ep)
            for key in ("subquestion_refs", "filters", "included_source_refs", "exclusion_reasons", "limitations"):
                self.require_list(entry, key, ep)
            for key in ("result_count", "screened_count", "excluded_count"):
                self.check_count(entry.get(key), f"{ep}.{key}")

        self.check_enum(stopping.get("status"), STOPPING_STATUSES, f"{path}.stopping_decision.status")
        self.require_text(stopping, "rationale", f"{path}.stopping_decision")
        self.require_list(stopping, "subquestion_statuses", f"{path}.stopping_decision")
        self.require_list(stopping, "critical_classes_checked", f"{path}.stopping_decision")
        self.require_list(stopping, "unavailable_classes", f"{path}.stopping_decision")
        if self.complete:
            expected = "protocol_complete" if self.depth_mode == "strict_systematic" else "sufficient_for_mode"
            if stopping.get("status") != expected:
                self.error(f"{path}.stopping_decision.status", f"complete в режиме {self.depth_mode} требует {expected}")

    def validate_art_002(self, art: dict[str, Any]) -> None:
        path = "$.art_002"
        if art.get("artifact_id") != "АРТ-002":
            self.error(f"{path}.artifact_id", "ожидается АРТ-002")
        for key in ("version", "research_id", "art_001_ref", "research_question", "scope_summary", "brief_answer", "overall_synthesis"):
            self.require_text(art, key, path)
        self.check_enum(art.get("handoff_status"), HANDOFF_STATUSES, f"{path}.handoff_status")
        subquestions = self.require_list(art, "subquestion_syntheses", path)
        self.require_list(art, "key_claim_refs", path)
        self.require_list(art, "contradiction_refs", path)
        self.require_list(art, "limitations", path)
        self.require_list(art, "open_questions", path)
        routes = self.require_list(art, "routing_requests", path)
        refs = self.require_dict(art, "artifact_refs", path)
        for key in ("evidence_matrix", "source_registry", "search_log"):
            self.require_text(refs, key, f"{path}.artifact_refs")
        if self.complete and art.get("handoff_status") != "ready":
            self.error(f"{path}.handoff_status", "complete требует ready")
        if self.complete and not subquestions:
            self.error(f"{path}.subquestion_syntheses", "complete требует синтез по подвопросам")

        for index, subq in enumerate(subquestions):
            sp = f"{path}.subquestion_syntheses[{index}]"
            if not isinstance(subq, dict):
                self.error(sp, "ожидается объект подвопроса")
                continue
            sid = self.add_id(subq.get("subquestion_id"), f"{sp}.subquestion_id")
            if sid:
                self.subquestion_ids.add(sid)
            self.require_text(subq, "question", sp)
            self.check_enum(subq.get("status"), SUBQUESTION_STATUSES, f"{sp}.status")
            self.require_text(subq, "answer", sp)
            self.require_list(subq, "claim_refs", sp)
            self.require_list(subq, "contradiction_refs", sp)
            self.require_list(subq, "limitations", sp)
            self.require_text(subq, "decision_relevance", sp)
            if subq.get("status") in {"contested", "insufficient_evidence"} and not nonempty(subq.get("next_evidence_need")):
                self.incomplete(f"{sp}.next_evidence_need", "пробел требует следующего класса свидетельства")

        for index, route in enumerate(routes):
            rp = f"{path}.routing_requests[{index}]"
            if not isinstance(route, dict):
                self.error(rp, "ожидается объект маршрутизации")
                continue
            self.add_id(route.get("request_id"), f"{rp}.request_id")
            for key in ("question", "required_evidence_class", "rationale", "impact_if_unresolved"):
                self.require_text(route, key, rp)
            if route.get("route_via") != "016":
                self.error(f"{rp}.route_via", "соседний атом запускать только через 016")
            self.check_enum(str(route.get("candidate_atom")), ROUTE_ATOMS, f"{rp}.candidate_atom")

    def validate_gates(self, gates: dict[str, Any]) -> None:
        path = "$.human_gates"
        for key in ("scope", "weak_evidence_acceptance", "source_conflict", "final_acceptance"):
            gate = gates.get(key)
            gp = f"{path}.{key}"
            if not isinstance(gate, dict):
                self.error(gp, "ожидается объект человеческого решения")
                continue
            status = gate.get("status")
            self.check_enum(status, APPROVAL_STATUSES, f"{gp}.status")
            if status in APPROVED:
                for field in ("approver", "role", "date", "scope", "rationale"):
                    self.require_text(gate, field, gp)
        if self.complete and self.criticality == "high":
            final = gates.get("final_acceptance", {})
            if not isinstance(final, dict) or final.get("status") not in APPROVED:
                self.error(f"{path}.final_acceptance.status", "high criticality + complete требует человеческую финальную приёмку")
        if self.data.get("status") == "scope_change_required":
            scope = gates.get("scope", {})
            if not isinstance(scope, dict) or scope.get("status") not in {"pending", *APPROVED}:
                self.error(f"{path}.scope.status", "scope_change_required требует явную точку утверждения")

    def validate_cross_references(
        self,
        art_002: dict[str, Any],
        art_003: dict[str, Any],
        art_004: dict[str, Any],
        art_005: dict[str, Any],
    ) -> None:
        for cid, claim in self.claim_records.items():
            cp = f"$.art_003.claims[{cid}]"
            sq = claim.get("subquestion_ref")
            if nonempty(sq) and sq not in self.subquestion_ids:
                self.error(f"{cp}.subquestion_ref", f"неизвестный подвопрос {sq!r}")
            for link in as_list(claim.get("evidence_links")):
                if not isinstance(link, dict):
                    continue
                source_ref = link.get("source_ref")
                if nonempty(source_ref) and source_ref not in self.source_ids:
                    self.error(f"{cp}.evidence_links", f"неизвестный источник {source_ref!r}")
                    continue
                if source_ref in self.source_records:
                    source = self.source_records[source_ref]
                    if source.get("suitability") == "do_not_use" and link.get("relation") in {"supports", "contradicts"}:
                        self.error(f"{cp}.evidence_links", f"источник {source_ref} с do_not_use нельзя использовать как доказательство")
            for ref in as_list(claim.get("derived_from_claim_refs")):
                if ref not in self.claim_ids:
                    self.error(f"{cp}.derived_from_claim_refs", f"неизвестное производное утверждение {ref!r}")
            for ref in as_list(claim.get("contradiction_refs")):
                if ref not in self.contradiction_ids:
                    self.error(f"{cp}.contradiction_refs", f"неизвестное противоречие {ref!r}")
            if claim.get("evidence_status") == "supported_multi_source":
                supporting = []
                for link in as_list(claim.get("evidence_links")):
                    if isinstance(link, dict) and link.get("relation") == "supports" and link.get("source_ref") in self.source_records:
                        source = self.source_records[link["source_ref"]]
                        origin = source.get("primary_origin_ref") or link["source_ref"]
                        supporting.append(origin)
                if len(set(supporting)) < 2:
                    self.incomplete(f"{cp}.evidence_status", "supported_multi_source требует минимум два независимых первичных происхождения")

        contradictions = as_list(art_003.get("contradictions"))
        for index, conflict in enumerate(contradictions):
            if not isinstance(conflict, dict):
                continue
            xp = f"$.art_003.contradictions[{index}]"
            for ref in as_list(conflict.get("claim_refs")):
                if ref not in self.claim_ids:
                    self.error(f"{xp}.claim_refs", f"неизвестное утверждение {ref!r}")
            for ref in as_list(conflict.get("source_refs")):
                if ref not in self.source_ids:
                    self.error(f"{xp}.source_refs", f"неизвестный источник {ref!r}")

        for ref in as_list(art_002.get("key_claim_refs")):
            if ref not in self.claim_ids:
                self.error("$.art_002.key_claim_refs", f"неизвестное утверждение {ref!r}")
            elif self.claim_records[ref].get("key_claim") is not True:
                self.warn("$.art_002.key_claim_refs", f"утверждение {ref!r} не помечено key_claim=true")
        for ref in as_list(art_002.get("contradiction_refs")):
            if ref not in self.contradiction_ids:
                self.error("$.art_002.contradiction_refs", f"неизвестное противоречие {ref!r}")
        for index, subq in enumerate(as_list(art_002.get("subquestion_syntheses"))):
            if not isinstance(subq, dict):
                continue
            for ref in as_list(subq.get("claim_refs")):
                if ref not in self.claim_ids:
                    self.error(f"$.art_002.subquestion_syntheses[{index}].claim_refs", f"неизвестное утверждение {ref!r}")
            for ref in as_list(subq.get("contradiction_refs")):
                if ref not in self.contradiction_ids:
                    self.error(f"$.art_002.subquestion_syntheses[{index}].contradiction_refs", f"неизвестное противоречие {ref!r}")

        for index, entry in enumerate(as_list(art_005.get("entries"))):
            if not isinstance(entry, dict):
                continue
            for ref in as_list(entry.get("included_source_refs")):
                if ref not in self.source_ids:
                    self.error(f"$.art_005.entries[{index}].included_source_refs", f"неизвестный источник {ref!r}")
            for ref in as_list(entry.get("subquestion_refs")):
                if ref not in self.subquestion_ids:
                    self.error(f"$.art_005.entries[{index}].subquestion_refs", f"неизвестный подвопрос {ref!r}")

        for sid, source in self.source_records.items():
            for ref in as_list(source.get("search_entry_refs")):
                if ref not in self.search_ids:
                    self.error(f"$.art_004.sources[{sid}].search_entry_refs", f"неизвестная запись поиска {ref!r}")

        cited_conflicts = set(as_list(art_002.get("contradiction_refs")))
        material_conflicts = {
            c.get("contradiction_id")
            for c in contradictions
            if isinstance(c, dict) and c.get("resolution_status") != "resolved"
        }
        missing = {x for x in material_conflicts if nonempty(x)} - cited_conflicts
        if missing:
            self.incomplete("$.art_002.contradiction_refs", f"неотражённые неразрешённые противоречия: {sorted(missing)}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Проверить JSON-пакет АТОМА-017")
    parser.add_argument("package", type=Path, help="Путь к JSON-пакету")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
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
        print(f"FAIL: {errors} error(s), {warnings} warning(s)")
        return 1
    print(f"PASS: 0 error(s), {warnings} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
