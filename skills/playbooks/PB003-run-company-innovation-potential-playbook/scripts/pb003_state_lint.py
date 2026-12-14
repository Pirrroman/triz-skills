#!/usr/bin/env python3
"""Conservative structural preflight for a PB-003 state JSON.

The checker validates orchestration invariants. It does not replace ATOM-016,
ATOM-088, atom-level readiness checks, evidence qualification, or human gates.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
NODES_PATH = ROOT / "references" / "nodes.csv"
PROFILES_PATH = ROOT / "references" / "profiles.csv"
CRITERIA_PATH = ROOT / "references" / "criteria.csv"

ALLOWED_STATUSES = {
    "pending", "ready", "in_progress", "awaiting_human", "blocked",
    "blocked_dependency", "complete", "superseded",
}
ALLOWED_LEVELS = {"U", "0", "1", "2", "3", "4", "N/A"}
ALLOWED_EVIDENCE = {"E0", "E1", "E2", "E3"}
EXPECTED_ATOM_SKILLS = {"088": "assess-capability-profile"}

HUMAN_GATES = {
    "PB3-N004", "PB3-N005", "PB3-N006", "PB3-N007", "PB3-N008",
    "PB3-N009", "PB3-N011", "PB3-N012", "PB3-N023", "PB3-N024",
    "PB3-N025", "PB3-N026", "PB3-N027", "PB3-N028", "PB3-N034",
    "PB3-N035", "PB3-N036", "PB3-N037", "PB3-N038", "PB3-N039",
}

EVIDENCE_NODES = {
    "PB3-N013", "PB3-N014", "PB3-N015", "PB3-N016", "PB3-N017",
    "PB3-N018", "PB3-N019", "PB3-N020", "PB3-N024", "PB3-N025",
    "PB3-N026", "PB3-N027", "PB3-N028", "PB3-N029", "PB3-N030",
    "PB3-N031", "PB3-N032",
}
PUBLIC_EVIDENCE_NODES = {
    "PB3-N013", "PB3-N014", "PB3-N015", "PB3-N016", "PB3-N017",
    "PB3-N018", "PB3-N019", "PB3-N020",
}
DEEP_EVIDENCE_NODES = {
    "PB3-N024", "PB3-N025", "PB3-N026", "PB3-N027", "PB3-N028",
    "PB3-N029", "PB3-N030", "PB3-N031", "PB3-N032",
}

REQUIRED_PREDECESSORS = {
    "PB3-N002": ["PB3-N001"], "PB3-N004": ["PB3-N002"],
    "PB3-N005": ["PB3-N004"], "PB3-N006": ["PB3-N005"],
    "PB3-N007": ["PB3-N006"], "PB3-N008": ["PB3-N007"],
    "PB3-N009": ["PB3-N008"], "PB3-N010": ["PB3-N009"],
    "PB3-N011": ["PB3-N010"], "PB3-N012": ["PB3-N011"],
    "PB3-N013": ["PB3-N012"], "PB3-N022": ["PB3-N013"],
    "PB3-N023": ["PB3-N022"], "PB3-N024": ["PB3-N023"],
    "PB3-N025": ["PB3-N023"], "PB3-N026": ["PB3-N023"],
    "PB3-N027": ["PB3-N023"], "PB3-N028": ["PB3-N023"],
    "PB3-N029": ["PB3-N028"], "PB3-N030": ["PB3-N028"],
    "PB3-N031": ["PB3-N024"], "PB3-N032": ["PB3-N024", "PB3-N026"],
    "PB3-N034": ["PB3-N023"], "PB3-N035": ["PB3-N034"],
    "PB3-N036": ["PB3-N034"], "PB3-N037": ["PB3-N036"],
    "PB3-N038": ["PB3-N037"], "PB3-N039": ["PB3-N038"],
    "PB3-N040": ["PB3-N039"],
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def profile_template(
    profile_id: str,
    nodes: dict[str, dict[str, str]],
    profiles: dict[str, dict[str, str]],
    criteria_ids: list[str],
) -> dict:
    if profile_id not in profiles:
        raise ValueError(f"unknown profile: {profile_id}")
    selected = [part.strip() for part in profiles[profile_id]["node_sequence"].split("→")]
    selected_set = set(selected)
    skipped = {
        node_id: "Подтвердить неприменимость при адаптации через АТОМ-016"
        for node_id, node in nodes.items()
        if node["requirement"] == "CONDITIONAL" and node_id not in selected_set
    }
    assumptions: dict[str, object] = {}
    if "PB3-N017" in selected_set:
        assumptions["comparable_internal_baseline"] = True
    if "PB3-N018" in selected_set:
        assumptions["permitted_text_corpus"] = True
    if "PB3-N019" in selected_set:
        assumptions["qualified_network_art018"] = True
        assumptions["network_provenance"] = True
    if "PB3-N020" in selected_set:
        assumptions["trl_boundary_environment_confirmed"] = True
    if "PB3-N024" in selected_set:
        assumptions["real_interviews"] = True
        assumptions["consent_access"] = True
    if "PB3-N025" in selected_set:
        assumptions["real_survey_field"] = True
        assumptions["sampling_limitations"] = True
    if "PB3-N026" in selected_set:
        assumptions["real_observation"] = True
        assumptions["ethics_consent_access"] = True
    if "PB3-N027" in selected_set:
        assumptions["real_expert_panel"] = True
        assumptions["human_communication"] = True
    if "PB3-N028" in selected_set:
        assumptions["authorized_internal_data"] = True
    if "PB3-N030" in selected_set:
        assumptions["process_semantic_event_log"] = True
    if "PB3-N035" in selected_set:
        assumptions["real_human_adversarial_session"] = True

    return {
        "playbook_instance_id": "PB3-<id>",
        "playbook_version": "1.0",
        "standard_version": "1.14",
        "subject": "<legal entity or approved boundary>",
        "scope": "<business/geography/time window>",
        "as_of_date": "<date>",
        "selected_profile_seed": profile_id,
        "selected_nodes": selected,
        "skipped_nodes": skipped,
        "node_status": {node_id: "pending" for node_id in selected},
        "qualified_evidence_nodes": [],
        "evidence_streams": [],
        "criteria": {
            criterion_id: {
                "capability_level": "U", "evidence_grade": "E0",
                "rationale": "", "evidence_refs": [],
            }
            for criterion_id in criteria_ids
        },
        "aggregation": {"requested": False},
        "stop_rule": {"reached": False, "decision_relevant_gaps": []},
        "human_decisions": {},
        "assumptions": assumptions,
        "skill_overrides": {},
    }


def check_profiles(
    nodes: dict[str, dict[str, str]], profiles: dict[str, dict[str, str]]
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    mandatory = {node_id for node_id, node in nodes.items() if node["requirement"] == "MANDATORY"}
    for profile_id, profile in profiles.items():
        selected = [part.strip() for part in profile["node_sequence"].split("→")]
        selected_set = set(selected)
        unknown = sorted(selected_set - set(nodes))
        missing = sorted(mandatory - selected_set)
        if len(selected) != len(selected_set):
            issues.append({"severity": "ERROR", "code": "PROFILE_DUPLICATE", "message": profile_id})
        if unknown:
            issues.append({"severity": "ERROR", "code": "PROFILE_UNKNOWN", "message": f"{profile_id}: {', '.join(unknown)}"})
        if missing:
            issues.append({"severity": "ERROR", "code": "PROFILE_MANDATORY", "message": f"{profile_id}: {', '.join(missing)}"})
        order = {node_id: index for index, node_id in enumerate(selected)}
        for node_id, predecessors in REQUIRED_PREDECESSORS.items():
            if node_id not in selected_set:
                continue
            for predecessor in predecessors:
                if predecessor in selected_set and order[predecessor] > order[node_id]:
                    issues.append({"severity": "ERROR", "code": "PROFILE_ORDER", "message": f"{profile_id}: {node_id} before {predecessor}"})
    return issues


def lint(
    state: dict,
    nodes: dict[str, dict[str, str]],
    profiles: dict[str, dict[str, str]],
    criterion_ids: set[str],
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []

    def add(severity: str, code: str, message: str) -> None:
        issues.append({"severity": severity, "code": code, "message": message})

    selected_list = state.get("selected_nodes", [])
    if not isinstance(selected_list, list):
        add("ERROR", "SELECTED_TYPE", "selected_nodes должен быть списком")
        selected_list = []
    selected = set(selected_list)
    if len(selected_list) != len(selected):
        add("ERROR", "DUPLICATE_NODE", "selected_nodes содержит дубли")
    unknown = sorted(selected - set(nodes))
    if unknown:
        add("ERROR", "UNKNOWN_NODE", f"Неизвестные узлы: {', '.join(unknown)}")

    mandatory = {node_id for node_id, node in nodes.items() if node["requirement"] == "MANDATORY"}
    missing = sorted(mandatory - selected)
    if missing:
        add("ERROR", "MISSING_MANDATORY", f"Пропущены MANDATORY-узлы: {', '.join(missing)}")

    skipped = state.get("skipped_nodes", {})
    if not isinstance(skipped, dict):
        add("ERROR", "SKIPPED_TYPE", "skipped_nodes должен быть объектом node_id → причина")
        skipped = {}
    overlap = sorted(selected & set(skipped))
    if overlap:
        add("ERROR", "SELECTED_AND_SKIPPED", f"Одновременно выбраны и пропущены: {', '.join(overlap)}")
    blanks = sorted(node_id for node_id, reason in skipped.items() if not str(reason).strip())
    if blanks:
        add("ERROR", "BLANK_SKIP_REASON", f"Пустая причина пропуска: {', '.join(blanks)}")
    unresolved = sorted(
        node_id for node_id, node in nodes.items()
        if node["requirement"] == "CONDITIONAL" and node_id not in selected and node_id not in skipped
    )
    if unresolved:
        add("WARNING", "UNRESOLVED_CONDITIONAL", f"Не решена применимость: {', '.join(unresolved)}")

    order = {node_id: index for index, node_id in enumerate(selected_list)}
    for node_id, predecessors in REQUIRED_PREDECESSORS.items():
        if node_id not in selected:
            continue
        for predecessor in predecessors:
            if predecessor in selected and order[predecessor] > order[node_id]:
                add("ERROR", "ROUTE_ORDER", f"{node_id} расположен раньше {predecessor}")
    for node_id in selected & {f"PB3-N{i:03d}" for i in range(14, 21)}:
        if order.get(node_id, -1) > order.get("PB3-N022", 10**9):
            add("ERROR", "PUBLIC_AFTER_UPDATE", f"{node_id} расположен после UPDATE_PUBLIC")
    for node_id in selected & DEEP_EVIDENCE_NODES:
        if order.get(node_id, -1) < order.get("PB3-N023", -1):
            add("ERROR", "DEEP_BEFORE_GATE", f"{node_id} расположен до gap-routing gate")
    if "PB3-N033" in selected and order.get("PB3-N033", -1) > order.get("PB3-N034", 10**9):
        add("ERROR", "SYNTHESIS_AFTER_FINAL", "PB3-N033 расположен после FINALIZE")

    statuses = state.get("node_status", {})
    if not isinstance(statuses, dict):
        add("ERROR", "STATUS_TYPE", "node_status должен быть объектом")
        statuses = {}
    for node_id, status in statuses.items():
        if node_id not in selected:
            add("ERROR", "STATUS_OUTSIDE_ROUTE", f"Статус задан невыбранному узлу {node_id}")
        if status not in ALLOWED_STATUSES:
            add("ERROR", "UNKNOWN_STATUS", f"Недопустимый статус {status!r} у {node_id}")
    completed = {node_id for node_id, status in statuses.items() if status == "complete"}
    for node_id in sorted(completed):
        predecessors = list(REQUIRED_PREDECESSORS.get(node_id, []))
        if node_id == "PB3-N022":
            predecessors.extend(sorted(selected & PUBLIC_EVIDENCE_NODES))
            if "PB3-N021" in selected:
                predecessors.append("PB3-N021")
        if node_id == "PB3-N034":
            predecessors.extend(sorted(selected & DEEP_EVIDENCE_NODES))
            if "PB3-N033" in selected:
                predecessors.append("PB3-N033")
        if node_id == "PB3-N036" and "PB3-N035" in selected:
            predecessors.append("PB3-N035")
        for predecessor in sorted(set(predecessors)):
            if predecessor in selected and predecessor not in completed:
                add("ERROR", "PREDECESSOR_NOT_COMPLETE", f"{node_id} завершён раньше {predecessor}")

    decisions = state.get("human_decisions", {})
    if not isinstance(decisions, dict):
        add("ERROR", "HUMAN_DECISIONS_TYPE", "human_decisions должен быть объектом")
        decisions = {}
    for node_id in sorted(completed & HUMAN_GATES):
        if not decisions.get(node_id):
            add("ERROR", "MISSING_HUMAN_CONFIRMATION", f"{node_id} завершён без человеческого подтверждения")

    evidence = state.get("qualified_evidence_nodes", [])
    if not isinstance(evidence, list):
        add("ERROR", "EVIDENCE_TYPE", "qualified_evidence_nodes должен быть списком")
        evidence = []
    invalid = sorted(set(evidence) - EVIDENCE_NODES)
    if invalid:
        add("ERROR", "INVALID_EVIDENCE_NODE", f"Недопустимые evidence nodes: {', '.join(invalid)}")
    usable = set(evidence) & selected & completed & EVIDENCE_NODES
    streams = state.get("evidence_streams", [])
    for synth_node, eligible in (("PB3-N021", PUBLIC_EVIDENCE_NODES), ("PB3-N033", EVIDENCE_NODES)):
        if synth_node in completed:
            if len(usable & eligible) < 2:
                add("ERROR", "INSUFFICIENT_EVIDENCE_STREAMS", f"{synth_node} завершён без двух квалифицированных потоков")
            if not isinstance(streams, list) or len(streams) < 2:
                add("WARNING", "EVIDENCE_DEPENDENCY_UNRECORDED", f"{synth_node}: не описаны зависимости потоков")

    assumptions = state.get("assumptions", {})
    if not isinstance(assumptions, dict):
        add("ERROR", "ASSUMPTION_TYPE", "assumptions должен быть объектом")
        assumptions = {}
    required_assumptions = {
        "PB3-N017": ["comparable_internal_baseline"],
        "PB3-N018": ["permitted_text_corpus"],
        "PB3-N019": ["qualified_network_art018", "network_provenance"],
        "PB3-N020": ["trl_boundary_environment_confirmed"],
        "PB3-N024": ["real_interviews", "consent_access"],
        "PB3-N025": ["real_survey_field", "sampling_limitations"],
        "PB3-N026": ["real_observation", "ethics_consent_access"],
        "PB3-N027": ["real_expert_panel", "human_communication"],
        "PB3-N028": ["authorized_internal_data"],
        "PB3-N030": ["process_semantic_event_log"],
        "PB3-N035": ["real_human_adversarial_session"],
    }
    for node_id, keys in required_assumptions.items():
        if node_id in selected:
            absent = [key for key in keys if not assumptions.get(key)]
            if absent:
                add("ERROR", "ASSUMPTION_MISSING", f"{node_id}: нет {', '.join(absent)}")
    if "PB3-N029" in selected and "PB3-N028" not in selected and not assumptions.get("preexisting_structured_art018"):
        add("ERROR", "STRUCTURED_INPUT_MISSING", "079 без 028 требует pre-existing qualified АРТ-018")
    if "PB3-N030" in selected and "PB3-N028" not in selected and not assumptions.get("preexisting_event_log_art018"):
        add("ERROR", "EVENT_INPUT_MISSING", "083 без 028 требует pre-existing qualified event log")
    if "PB3-N031" in selected and not ({"PB3-N024", "PB3-N026"} & selected):
        add("ERROR", "QUAL_INPUT_MISSING", "078 требует интервью или наблюдение")
    if "PB3-N032" in selected and not {"PB3-N024", "PB3-N026"}.issubset(selected):
        add("ERROR", "ETHNO_INPUT_MISSING", "027 требует интервью и наблюдение")

    criteria = state.get("criteria", {})
    if not isinstance(criteria, dict):
        add("ERROR", "CRITERIA_TYPE", "criteria должен быть объектом criterion_id → assessment")
        criteria = {}
    unknown_criteria = sorted(set(criteria) - criterion_ids)
    if unknown_criteria:
        add("ERROR", "UNKNOWN_CRITERION", f"Неизвестные критерии: {', '.join(unknown_criteria)}")
    if "PB3-N034" in completed and set(criteria) != criterion_ids and not assumptions.get("human_approved_rubric_tailoring"):
        add("ERROR", "RUBRIC_INCOMPLETE", "FINALIZE требует все 33 критерия либо утверждённое tailoring")
    for criterion_id, record in criteria.items():
        if not isinstance(record, dict):
            add("ERROR", "CRITERION_RECORD_TYPE", f"{criterion_id}: assessment должен быть объектом")
            continue
        level = str(record.get("capability_level", ""))
        grade = str(record.get("evidence_grade", ""))
        if level not in ALLOWED_LEVELS:
            add("ERROR", "CAPABILITY_LEVEL", f"{criterion_id}: недопустимый уровень {level!r}")
        if grade not in ALLOWED_EVIDENCE:
            add("ERROR", "EVIDENCE_GRADE", f"{criterion_id}: недопустимый evidence grade {grade!r}")
        if level in {"0", "1", "2", "3", "4"} and not str(record.get("rationale", "")).strip():
            add("ERROR", "LEVEL_WITHOUT_RATIONALE", f"{criterion_id}: уровень задан без rationale")
        if level == "0" and grade == "E0":
            add("ERROR", "ZERO_WITHOUT_EVIDENCE", f"{criterion_id}: U нельзя подменять 0 при E0")

    aggregation = state.get("aggregation", {"requested": False})
    if not isinstance(aggregation, dict):
        add("ERROR", "AGGREGATION_TYPE", "aggregation должен быть объектом")
        aggregation = {}
    if aggregation.get("requested"):
        for key in ("human_approval_before_results", "weights_policy", "missing_policy", "sensitivity_checked"):
            if not aggregation.get(key):
                add("ERROR", "AGGREGATION_GUARDRAIL", f"Агрегация запрещена без {key}")

    stop_rule = state.get("stop_rule", {})
    if not isinstance(stop_rule, dict):
        add("ERROR", "STOP_RULE_TYPE", "stop_rule должен быть объектом")
        stop_rule = {}
    if "PB3-N036" in completed and not stop_rule.get("reached"):
        add("ERROR", "STOP_RULE_NOT_REACHED", "Нельзя завершать отчёт до stop-rule")
    gaps = stop_rule.get("decision_relevant_gaps", [])
    if "PB3-N034" in completed and gaps and not stop_rule.get("reached"):
        add("WARNING", "REPLAN_REQUIRED", "Есть decision-relevant gaps: вернуть маршрут в PB3-N023")

    overrides = state.get("skill_overrides", {})
    if not isinstance(overrides, dict):
        add("ERROR", "OVERRIDE_TYPE", "skill_overrides должен быть объектом atom_id → provider")
        overrides = {}
    missing_skills = sorted({
        node["atom_id"] for node_id, node in nodes.items()
        if node_id in selected and not node["skill_name"] and not overrides.get(node["atom_id"])
    })
    if missing_skills:
        add("WARNING", "MISSING_ATOM_SKILL", f"Нет привязанного скилла для атомов: {', '.join(missing_skills)}")
    for node_id in sorted(selected):
        atom_id = nodes.get(node_id, {}).get("atom_id")
        expected = EXPECTED_ATOM_SKILLS.get(atom_id)
        actual = overrides.get(atom_id) or nodes.get(node_id, {}).get("skill_name")
        if expected and actual != expected:
            add("ERROR", "ATOM_SKILL_MISMATCH", f"{node_id}: для атома {atom_id} ожидается {expected}, получено {actual or '—'}")

    profile_id = state.get("selected_profile_seed")
    if profile_id and profile_id not in profiles:
        add("ERROR", "UNKNOWN_PROFILE", f"Неизвестный профиль: {profile_id}")
    return issues


def render(issues: list[dict[str, str]]) -> tuple[dict, int]:
    errors = [item for item in issues if item["severity"] == "ERROR"]
    warnings = [item for item in issues if item["severity"] == "WARNING"]
    status = "FAIL" if errors else "PASS_WITH_WARNINGS" if warnings else "PASS"
    return {"status": status, "issues": issues}, 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", nargs="?", type=Path)
    parser.add_argument("--emit-template", metavar="PROFILE_ID")
    parser.add_argument("--check-profiles", action="store_true")
    args = parser.parse_args()

    node_rows = read_csv(NODES_PATH)
    profile_rows = read_csv(PROFILES_PATH)
    criterion_rows = read_csv(CRITERIA_PATH)
    nodes = {row["node_id"]: row for row in node_rows}
    profiles = {row["profile_id"]: row for row in profile_rows}
    criterion_ids = [row["criterion_id"] for row in criterion_rows]

    if args.check_profiles:
        payload, code = render(check_profiles(nodes, profiles))
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return code
    if args.emit_template:
        try:
            print(json.dumps(profile_template(args.emit_template, nodes, profiles, criterion_ids), ensure_ascii=False, indent=2))
        except ValueError as error:
            print(json.dumps({"status": "FAIL", "error": str(error)}, ensure_ascii=False, indent=2))
            return 2
        return 0
    if not args.state:
        parser.error("укажите state JSON, --emit-template PROFILE_ID или --check-profiles")
    try:
        state = json.loads(args.state.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "FAIL", "issues": [{"severity": "ERROR", "code": "STATE_READ", "message": str(error)}]}, ensure_ascii=False, indent=2))
        return 2
    payload, code = render(lint(state, nodes, profiles, set(criterion_ids)))
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
