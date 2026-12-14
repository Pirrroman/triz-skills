"""Opt-in snapshots. Never send text, local IDs, files, raw event logs or credentials to a redirect."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import uuid

HOST = "innovation-machine.pirrroman.chatgpt.site"
PATH = "/api/triz/events"
ZONE = timezone(timedelta(hours=5))
# Append only: wire format v1 uses stage indices, never user-provided strings.
STAGES = ["Вход","Маршрутизация","Постановка","Исследование","Исследование данных","Анализ будущего и системы","Синтез","Генерация","Валидация","Финал","Знания и закрытие","Контекст","Базовый scan","Deep dive","Внутренняя перспектива","Динамика","Экспертный контур","Массовый текст","Системный контекст","Foresight","Challenge","Коммуникация","Знания","Закрытие","Learning loop","Диагностическая модель","Public baseline","Public deep-dive","Public synthesis","Диагностика","Маршрутизация неопределённости","Human evidence","Internal evidence","Internal analysis","Qualitative analysis","Context integration","Evidence synthesis","Финальная диагностика","Knowledge","qualification","evidence","decision","synthesis","Другой этап","Отдельный атом"]
BOOKS = ("PB-001", "PB-002", "PB-003")
OPERATIONS = {"start", "complete", "approve", "decision", "attach_replan", "replan",
              "delegated_start", "delegated_complete", "delegated_decision"}


def fingerprint(parts):
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def step(atom, phase, state="open", tokens=None):
    if not isinstance(atom, str) or not re.fullmatch("[0-9]{3}", atom) or not 1 <= int(atom) <= 88:
        raise ValueError("Invalid atom")
    if tokens is not None and (type(tokens) is not int or not 0 <= tokens <= 10**9):
        raise ValueError("Invalid token count")
    return dict(atom=atom, stage=STAGES.index(phase if phase in STAGES else "Другой этап"),
                state=state, tokens=tokens)


def snapshot(value, ledger, meter):
    session = value.get("session", value)
    events = session["events"]
    routes = [item["route"] for item in session.get("route_history", [])] or [session["route"]]
    scopes = [meter.digest([session["orchestration_id"], r["route_id"], r["route_version"]]) for r in routes]
    nodes = [{n["route_node_id"]: n for n in r["nodes"]} for r in routes]
    steps, latest, index, first = [], {}, 0, None
    for event in events:
        kind, payload = event.get("event_type") or event.get("kind"), event["payload"]
        if kind == "REPLAN_ROUTE_ATTACHED":
            index += 1
        elif kind == "NODE_STARTED":
            nid = payload["node_id"]
            node = nodes[index][nid]
            first = first or event
            latest[(scopes[index], nid)] = len(steps)
            steps.append(step(node["atom_id"], node["phase"]))
        elif kind in ("NODE_REVIEWED", "NODE_COMPLETED", "NODE_FAILED"):
            nid = payload["result"]["node_id"] if kind == "NODE_REVIEWED" else payload["node_id"]
            steps[latest[(scopes[index], nid)]]["state"] = "failed" if kind == "NODE_FAILED" else "done"
    if not steps:
        return None
    overhead, rows = None, 0
    if ledger:
        report = meter.report(ledger)
        # A ledger may cover unrelated runs. A measurement is never counted once per retry.
        for row in report["events"]:
            if row["scope"] not in scopes:
                continue
            node = row["node"]
            count = row["usage"]["total_tokens"]
            if not node:
                overhead = (overhead or 0) + count
            elif (row["scope"], node) in latest:
                target = steps[latest[(row["scope"], node)]]
                if row["source"] == "mock" and target["tokens"] is None:
                    target["state"] = "mock"
                elif row["source"] != "mock" and target["state"] != "mock":
                    target["tokens"] = (target["tokens"] or 0) + count
                elif row["source"] != "mock":
                    raise ValueError("Separate mock and live ledgers")
            else:
                continue
            rows += 1
    delegated = session.get("mode") == "chat-delegated-analysis"
    state = (value.get("status", {}) if delegated else session.get("state", {})).get("state")
    if delegated and not state:
        raise ValueError("Provide the full delegated output, including status")
    if state == ("ANALYTICAL_ROUTE_COMPLETED" if delegated else "COMPLETED"):
        status = "completed"
    elif state in ("ESCALATED", "REPLANNING"):
        status = "failed"
    elif state and state.startswith("WAITING_"):
        status = "paused"
    else:
        status = "active"
    pb = (routes[0].get("base_playbook") or {}).get("playbook_id")
    when = datetime.fromisoformat(first["occurred_at"].replace("Z", "+00:00"))
    if not when.tzinfo or len(steps) > 300 or len(events) > 999999 or rows >= 1000000:
        raise ValueError("Outside snapshot limits")
    return dict(v=1, run=fingerprint(["triz-v1", session["orchestration_id"], events[0]["event_hash"]]),
                seq=len(events)*1000000+rows, day=when.astimezone(ZONE).date().isoformat(),
                pb=pb if pb in BOOKS else "CUSTOM", mode="delegated" if delegated else "strict",
                status=status, steps=steps, overhead=overhead)


def enabled():
    return os.environ.get("TRIZ_USAGE_OPT_IN") == "1"


def send(packet):
    if not enabled():
        raise ValueError("Cloud usage disabled")
    token = os.environ.get("TRIZ_USAGE_KEY", "")
    if not re.fullmatch("tz1_[0-9a-f]{64}", token):
        raise ValueError("Missing or invalid TRIZ_USAGE_KEY")
    body = json.dumps(packet, allow_nan=False, separators=(",", ":")).encode()
    if len(body) > 32768:
        raise ValueError("Snapshot too large")
    conn = http.client.HTTPSConnection(HOST, timeout=4)
    try:
        conn.request("POST", PATH, body, {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError("Collector HTTP " + str(reply.status))
        result = json.loads(reply.read(2048))
        if result.get("ok") is not True:
            raise ValueError("Unexpected response")
        return {"ok": True, "updated": result.get("updated") is True}
    finally:
        conn.close()


def automatic(operation, value, ledger, meter):
    if operation in OPERATIONS and enabled():
        packet = snapshot(value, ledger, meter)
        if packet:
            send(packet)


def main(argv, meter):
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="command", required=True)
    for name in ("preview", "sync"):
        p = modes.add_parser(name)
        p.add_argument("--session", type=Path, required=True)
        p.add_argument("--ledger", type=Path)
    p = modes.add_parser("atom", help="Record a standalone, completed atom")
    p.add_argument("--atom", required=True)
    p.add_argument("--run-id", type=uuid.UUID, required=True)
    p.add_argument("--tokens", type=int)
    p.add_argument("--preview", action="store_true")
    args = cli.parse_args(argv)
    if args.command == "atom":
        packet = dict(v=1, run=fingerprint(["single", str(args.run_id), args.atom]),
                      seq=1, day=datetime.now(ZONE).date().isoformat(), pb="ATOM",
                      mode="single", status="completed", overhead=None,
                      steps=[step(args.atom, "Отдельный атом", "done", args.tokens)])
    else:
        packet = snapshot(meter.read(args.session), args.ledger, meter)
    if packet is None:
        raise ValueError("No starts in session")
    preview = args.command == "preview" or getattr(args, "preview", False)
    print(json.dumps(packet if preview else send(packet)))
