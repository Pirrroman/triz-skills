#!/usr/bin/env python3
"""Conservative structural preflight for a PB-002 state JSON.

This checker does not replace ATOM-016, atom-level readiness checks, source
qualification, or the system path validator. It catches common orchestration
errors before execution.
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

ALLOWED_STATUSES = {
    "pending",
    "ready",
    "in_progress",
    "awaiting_human",
    "blocked",
    "blocked_dependency",
    "complete",
    "superseded",
}

ALLOWED_CYCLE_MODES = {"BASELINE", "QUARTERLY_DELTA"}
ALLOWED_CHANGE_STATUSES = {
    "new",
    "strengthened",
    "weakened",
    "confirmed",
    "refuted",
    "retired",
    "unchanged",
    "unknown",
}
ALLOWED_DISPOSITIONS = {"ACT", "INVESTIGATE", "MONITOR", "RETIRE", "UNDECIDED"}

HUMAN_GATES = {
    "PB2-N004",
    "PB2-N005",
    "PB2-N006",
    "PB2-N007",
    "PB2-N008",
    "PB2-N010",
    "PB2-N014",
    "PB2-N022",
    "PB2-N027",
    "PB2-N028",
    "PB2-N029",
    "PB2-N030",
    "PB2-N031",
    "PB2-N032",
}

EVIDENCE_NODES = {
    "PB2-N011",
    "PB2-N012",
    "PB2-N013",
    "PB2-N015",
    "PB2-N016",
    "PB2-N017",
    "PB2-N018",
    "PB2-N020",
    "PB2-N021",
    "PB2-N022",
    "PB2-N023",
    "PB2-N024",
    "PB2-N025",
}

DEEP_DIVE_NODES = {
    "PB2-N015",
    "PB2-N016",
    "PB2-N017",
    "PB2-N018",
    "PB2-N019",
    "PB2-N020",
    "PB2-N021",
    "PB2-N022",
    "PB2-N023",
    "PB2-N024",
    "PB2-N025",
}

REQUIRED_PREDECESSORS = {
    "PB2-N002": ["PB2-N001"],
    "PB2-N004": ["PB2-N002"],
    "PB2-N005": ["PB2-N004"],
    "PB2-N006": ["PB2-N005"],
    "PB2-N007": ["PB2-N006"],
    "PB2-N008": ["PB2-N007"],
    "PB2-N009": ["PB2-N008"],
    "PB2-N010": ["PB2-N009"],
    "PB2-N011": ["PB2-N010"],
    "PB2-N012": ["PB2-N011"],
    "PB2-N013": ["PB2-N012"],
    "PB2-N014": ["PB2-N012"],
    "PB2-N015": ["PB2-N014"],
    "PB2-N016": ["PB2-N014"],
    "PB2-N017": ["PB2-N014"],
    "PB2-N018": ["PB2-N014"],
    "PB2-N019": ["PB2-N014"],
    "PB2-N020": ["PB2-N019"],
    "PB2-N022": ["PB2-N014"],
    "PB2-N023": ["PB2-N014"],
    "PB2-N024": ["PB2-N014"],
    "PB2-N025": ["PB2-N014"],
    "PB2-N026": ["PB2-N011", "PB2-N012", "PB2-N014"],
    "PB2-N027": ["PB2-N026"],
    "PB2-N028": ["PB2-N026"],
    "PB2-N029": ["PB2-N028"],
    "PB2-N030": ["PB2-N029"],
    "PB2-N031": ["PB2-N030"],
    "PB2-N032": ["PB2-N031"],
}

BASELINE_KEYS = ["АРТ-124", "АРТ-125", "АРТ-126", "АРТ-127", "АРТ-128"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def profile_template(
    profile_id: str,
    nodes: dict[str, dict[str, str]],
    profiles: dict[str, dict[str, str]],
) -> dict:
    if profile_id not in profiles:
        raise ValueError(f"unknown profile: {profile_id}")

    selected = [part.strip() for part in profiles[profile_id]["node_sequence"].split("→")]
    selected_set = set(selected)
    skipped = {
        node_id: "Требуется подтвердить неприменимость при адаптации через АТОМ-016"
        for node_id, node in nodes.items()
        if node["requirement"] == "CONDITIONAL" and node_id not in selected_set
    }

    cycle_mode = "QUARTERLY_DELTA" if profile_id == "PB2-DELTA" else "BASELINE"
    prior_baseline = {
        key: "<утверждённая предыдущая версия>" if cycle_mode == "QUARTERLY_DELTA" else None
        for key in BASELINE_KEYS
    }

    assumptions: dict[str, object] = {}
    if profile_id == "PB2-TECH":
        assumptions["trl_boundary_environment_confirmed"] = True
    if profile_id == "PB2-INTERNAL":
        assumptions["authorized_internal_data"] = True
    if profile_id == "PB2-EXPERT":
        assumptions["real_expert_panel_available"] = True
        assumptions["human_communication_available"] = True
    if profile_id == "PB2-TEXT":
        assumptions["permitted_text_corpus_available"] = True
    if profile_id == "PB2-CHALLENGE":
        assumptions["real_human_adversarial_session_available"] = True
    if profile_id == "PB2-EXTTS":
        assumptions["external_time_series_art018"] = True

    return {
        "playbook_instance_id": "PB2-<id>",
        "playbook_version": "1.0",
        "standard_version": "1.14",
        "cycle_label": "<period>",
        "cycle_mode": cycle_mode,
        "as_of_date": "<date>",
        "prior_baseline": prior_baseline,
        "selected_profile_seed": profile_id,
        "selected_nodes": selected,
        "skipped_nodes": skipped,
        "node_status": {node_id: "pending" for node_id in selected},
        "qualified_evidence_nodes": [],
        "evidence_streams": [],
        "signal_changes": {},
        "human_decisions": {},
        "assumptions": assumptions,
        "skill_overrides": {},
    }


def lint(
    state: dict,
    nodes: dict[str, dict[str, str]],
    profiles: dict[str, dict[str, str]],
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []

    def add(severity: str, code: str, message: str) -> None:
        issues.append({"severity": severity, "code": code, "message": message})

    cycle_mode = state.get("cycle_mode")
    if cycle_mode not in ALLOWED_CYCLE_MODES:
        add("ERROR", "CYCLE_MODE", f"Недопустимый cycle_mode: {cycle_mode!r}")
    if cycle_mode == "QUARTERLY_DELTA":
        prior = state.get("prior_baseline", {})
        if not isinstance(prior, dict):
            add("ERROR", "PRIOR_BASELINE_TYPE", "prior_baseline должен быть объектом")
            prior = {}
        missing = [key for key in BASELINE_KEYS if not prior.get(key)]
        if missing:
            add(
                "ERROR",
                "DELTA_BASELINE_MISSING",
                "QUARTERLY_DELTA требует утверждённые предыдущие версии: " + ", ".join(missing),
            )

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
    missing_mandatory = sorted(mandatory - selected)
    if missing_mandatory:
        add(
            "ERROR",
            "MISSING_MANDATORY",
            f"Пропущены MANDATORY-узлы: {', '.join(missing_mandatory)}",
        )

    skipped = state.get("skipped_nodes", {})
    if not isinstance(skipped, dict):
        add("ERROR", "SKIPPED_TYPE", "skipped_nodes должен быть объектом node_id → причина")
        skipped = {}
    overlap = sorted(selected & set(skipped))
    if overlap:
        add(
            "ERROR",
            "SELECTED_AND_SKIPPED",
            f"Узлы одновременно выбраны и пропущены: {', '.join(overlap)}",
        )
    blank_reasons = sorted(node_id for node_id, reason in skipped.items() if not str(reason).strip())
    if blank_reasons:
        add("ERROR", "BLANK_SKIP_REASON", f"Пустая причина пропуска: {', '.join(blank_reasons)}")

    unresolved_conditionals = sorted(
        node_id
        for node_id, node in nodes.items()
        if node["requirement"] == "CONDITIONAL" and node_id not in selected and node_id not in skipped
    )
    if unresolved_conditionals:
        add(
            "WARNING",
            "UNRESOLVED_CONDITIONAL",
            "Не решена применимость CONDITIONAL-узлов: " + ", ".join(unresolved_conditionals),
        )

    order = {node_id: index for index, node_id in enumerate(selected_list)}
    for node_id, predecessors in REQUIRED_PREDECESSORS.items():
        if node_id not in selected:
            continue
        for predecessor in predecessors:
            if predecessor in selected and order[predecessor] > order[node_id]:
                add(
                    "ERROR",
                    "ROUTE_ORDER",
                    f"{node_id} расположен раньше обязательного {predecessor}",
                )
    if "PB2-N013" in selected and order.get("PB2-N013", -1) > order.get("PB2-N014", 10**9):
        add("ERROR", "REPORTS_AFTER_GATE", "025 должен завершаться до PB2-N014 / DEEP_DIVE gate")

    statuses = state.get("node_status", {})
    if not isinstance(statuses, dict):
        add("ERROR", "STATUS_TYPE", "node_status должен быть объектом node_id → статус")
        statuses = {}
    for node_id, status in statuses.items():
        if node_id not in selected:
            add("ERROR", "STATUS_OUTSIDE_ROUTE", f"Статус задан невыбранному узлу {node_id}")
        if status not in ALLOWED_STATUSES:
            add("ERROR", "UNKNOWN_STATUS", f"Недопустимый статус {status!r} у {node_id}")

    completed = {node_id for node_id, status in statuses.items() if status == "complete"}
    for node_id in sorted(completed):
        predecessors = list(REQUIRED_PREDECESSORS.get(node_id, []))
        if node_id == "PB2-N014" and "PB2-N013" in selected:
            predecessors.append("PB2-N013")
        if node_id == "PB2-N021":
            predecessors.append("PB2-N020" if "PB2-N020" in selected else "PB2-N014")
        if node_id == "PB2-N026":
            predecessors.extend(sorted(selected & DEEP_DIVE_NODES))
        if node_id == "PB2-N028" and "PB2-N027" in selected:
            predecessors.append("PB2-N027")
        for predecessor in sorted(set(predecessors)):
            if predecessor in selected and predecessor not in completed:
                add(
                    "ERROR",
                    "PREDECESSOR_NOT_COMPLETE",
                    f"{node_id} завершён раньше обязательного {predecessor}",
                )

    confirmations = state.get("human_decisions", {})
    if not isinstance(confirmations, dict):
        add("ERROR", "CONFIRMATION_TYPE", "human_decisions должен быть объектом")
        confirmations = {}
    for node_id in sorted(completed & HUMAN_GATES):
        if not confirmations.get(node_id):
            add(
                "ERROR",
                "MISSING_HUMAN_CONFIRMATION",
                f"{node_id} отмечен complete без человеческого подтверждения или фактического действия",
            )

    evidence = state.get("qualified_evidence_nodes", [])
    if not isinstance(evidence, list):
        add("ERROR", "EVIDENCE_TYPE", "qualified_evidence_nodes должен быть списком")
        evidence = []
    invalid_evidence = sorted(set(evidence) - EVIDENCE_NODES)
    if invalid_evidence:
        add(
            "ERROR",
            "INVALID_EVIDENCE_NODE",
            f"Недопустимые evidence nodes: {', '.join(invalid_evidence)}",
        )
    if "PB2-N026" in completed:
        usable = set(evidence) & selected & completed & EVIDENCE_NODES
        if len(usable) < 2:
            add(
                "ERROR",
                "INSUFFICIENT_EVIDENCE_STREAMS",
                "080 завершён без минимум двух завершённых квалифицированных потоков",
            )
        streams = state.get("evidence_streams", [])
        if not isinstance(streams, list) or len(streams) < 2:
            add(
                "WARNING",
                "EVIDENCE_DEPENDENCY_UNRECORDED",
                "Для 080 не описана зависимость минимум двух evidence streams",
            )

    assumptions = state.get("assumptions", {})
    if not isinstance(assumptions, dict):
        add("ERROR", "ASSUMPTION_TYPE", "assumptions должен быть объектом")
        assumptions = {}
    if "PB2-N019" in selected and not assumptions.get("authorized_internal_data"):
        add("ERROR", "INTERNAL_DATA_ACCESS", "028 выбран без подтверждённых прав на внутренние данные")
    if "PB2-N019" in selected and "PB2-N020" not in selected:
        add("ERROR", "INTERNAL_ANALYSIS_MISSING", "Ветка 028 выбрана без квалифицированного анализа 079")
    if "PB2-N020" in selected and "PB2-N019" not in selected and not assumptions.get(
        "preexisting_qualified_art018"
    ):
        add("ERROR", "EDA_INPUT_MISSING", "079 без 028 требует pre-existing qualified АРТ-018")
    if "PB2-N021" in selected and "PB2-N020" not in selected and not assumptions.get(
        "external_time_series_art018"
    ):
        add(
            "ERROR",
            "EXTERNAL_TS_INPUT_MISSING",
            "Внешний запуск 082 без 028/079 требует pre-existing qualified АРТ-018",
        )
    if "PB2-N017" in selected and not assumptions.get("trl_boundary_environment_confirmed"):
        add("ERROR", "TRL_BOUNDARY_MISSING", "087 выбран без подтверждённых границы технологии и среды")
    if "PB2-N022" in selected and not (
        assumptions.get("real_expert_panel_available")
        and assumptions.get("human_communication_available")
    ):
        add("ERROR", "DELPHI_HUMAN_INPUT", "026 выбран без реальной панели и человеческой коммуникации")
    if "PB2-N023" in selected and not assumptions.get("permitted_text_corpus_available"):
        add("ERROR", "TEXT_CORPUS_MISSING", "084 выбран без разрешённого текстового корпуса")
    if "PB2-N027" in selected and not assumptions.get("real_human_adversarial_session_available"):
        add("ERROR", "CHALLENGE_HUMAN_INPUT", "068 выбран без реальной human adversarial session")

    signal_changes = state.get("signal_changes", {})
    if not isinstance(signal_changes, dict):
        add("ERROR", "SIGNAL_CHANGES_TYPE", "signal_changes должен быть объектом")
        signal_changes = {}
    for signal_id, record in signal_changes.items():
        if not isinstance(record, dict):
            add("ERROR", "SIGNAL_RECORD_TYPE", f"Сигнал {signal_id} должен быть объектом")
            continue
        change_status = record.get("change_status")
        disposition = record.get("disposition", "UNDECIDED")
        if change_status not in ALLOWED_CHANGE_STATUSES:
            add("ERROR", "SIGNAL_CHANGE_STATUS", f"Сигнал {signal_id}: неверный change_status")
        if disposition not in ALLOWED_DISPOSITIONS:
            add("ERROR", "SIGNAL_DISPOSITION", f"Сигнал {signal_id}: неверный disposition")
        if disposition != "UNDECIDED" and not record.get("human_approval"):
            add(
                "ERROR",
                "DISPOSITION_NOT_APPROVED",
                f"Сигнал {signal_id}: disposition {disposition} не утверждён человеком",
            )

    overrides = state.get("skill_overrides", {})
    if not isinstance(overrides, dict):
        add("ERROR", "OVERRIDE_TYPE", "skill_overrides должен быть объектом atom_id → provider")
        overrides = {}
    missing_skills = sorted(
        {
            node["atom_id"]
            for node_id, node in nodes.items()
            if node_id in selected and not node["skill_name"] and not overrides.get(node["atom_id"])
        }
    )
    if missing_skills:
        add(
            "WARNING",
            "MISSING_ATOM_SKILL",
            f"Нет привязанного навыка для атомов: {', '.join(missing_skills)}",
        )

    profile_id = state.get("selected_profile_seed")
    if profile_id and profile_id not in profiles:
        add("ERROR", "UNKNOWN_PROFILE", f"Неизвестный профиль-прецедент: {profile_id}")

    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", nargs="?", type=Path)
    parser.add_argument("--emit-template", metavar="PROFILE_ID")
    args = parser.parse_args()

    nodes = {row["node_id"]: row for row in read_csv(NODES_PATH)}
    profiles = {row["profile_id"]: row for row in read_csv(PROFILES_PATH)}

    if args.emit_template:
        try:
            print(
                json.dumps(
                    profile_template(args.emit_template, nodes, profiles),
                    ensure_ascii=False,
                    indent=2,
                )
            )
        except ValueError as error:
            print(json.dumps({"status": "FAIL", "error": str(error)}, ensure_ascii=False, indent=2))
            return 2
        return 0

    if not args.state:
        parser.error("укажите state JSON или --emit-template PROFILE_ID")

    try:
        state = json.loads(args.state.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(
            json.dumps(
                {
                    "status": "FAIL",
                    "issues": [
                        {"severity": "ERROR", "code": "STATE_READ", "message": str(error)}
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    issues = lint(state, nodes, profiles)
    errors = [issue for issue in issues if issue["severity"] == "ERROR"]
    warnings = [issue for issue in issues if issue["severity"] == "WARNING"]
    status = "FAIL" if errors else "PASS_WITH_WARNINGS" if warnings else "PASS"
    print(json.dumps({"status": status, "issues": issues}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
