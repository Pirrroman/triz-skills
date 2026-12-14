"""No real network or credentials. Verify the privacy boundary and counting semantics."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("controller", Path(__file__).with_name("orchestrator.py"))
ctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctl)
m = ctl.token_meter()
c = ctl.cloud_usage()
key = "tz1_" + "f"*64
on = {"TRIZ_USAGE_OPT_IN":"1", "TRIZ_USAGE_KEY":key}


def fixture(delegated=False):
    route = {"route_id":"PRIVATE-R", "route_version":1,
             "base_playbook":{"playbook_id":"PB-001"},
             "nodes":[{"route_node_id":"A","atom_id":"016","phase":"PRIVATE-PHASE"},
                      {"route_node_id":"B","atom_id":"060","phase":"Вход"},
                      {"route_node_id":"C","atom_id":"016","phase":"Финал"}]}
    s = {"orchestration_id":"PRIVATE-O", "route":route, "events":[],
         "state":{"state":"COMPLETED"}, "task":"PRIVATE-TASK"}
    if delegated:
        s["mode"] = "chat-delegated-analysis"
    for node in "ABC":
        for kind in ("NODE_STARTED", "NODE_REVIEWED" if delegated else "NODE_COMPLETED"):
            data = {"node_id":node, "content":"PRIVATE-DATA"}
            s["events"].append({"kind" if delegated else "event_type":kind,
                                "occurred_at":"2026-12-13T23:59:00Z", "event_hash":"PRIVATE-HASH",
                                "payload":{"result":data} if kind=="NODE_REVIEWED" else data})
    return {"session":s, "status":{"state":"ANALYTICAL_ROUTE_COMPLETED"}}


class Analytics(unittest.TestCase):
    def test_strict_and_delegated_minimization(self):
        for d in (False, True):
            a = c.snapshot(fixture(d), None, m)
            self.assertNotIn("PRIVATE", json.dumps(a))
            self.assertEqual(["016","060","016"], [s["atom"] for s in a["steps"]])
            self.assertEqual(["done"]*3, [s["state"] for s in a["steps"]])
            self.assertEqual(a["status"], "completed")
            self.assertEqual(a["day"], "2026-12-14")
            self.assertEqual(a["mode"], "delegated" if d else "strict")
            self.assertIsNone(a["steps"][0]["tokens"])

    def test_two_measurements_one_start_and_no_unrelated_billing(self):
        with tempfile.TemporaryDirectory() as tmp:
            value = fixture()
            other = fixture()
            other["session"]["orchestration_id"] = "other"
            for i, v in enumerate([value,value,other]):
                m.record(tmp,v,{"id":str(i),"node":"A","usage":{"input_tokens":8,"output_tokens":2}})
            m.record(tmp,value,{"id":"mock","node":"B","zero":"mock"})
            m.record(tmp,value,{"id":"over","stage":"PRIVATE","usage":{"input_tokens":4,"output_tokens":1}})
            a = c.snapshot(value, tmp, m)
            self.assertEqual(len(a["steps"]),3)
            self.assertEqual(a["steps"][0]["tokens"],20)
            self.assertEqual(a["steps"][1]["state"],"mock")
            self.assertIsNone(a["steps"][1]["tokens"])
            self.assertEqual(a["overhead"],5)
            self.assertNotIn("PRIVATE",json.dumps(a))

    def test_dedup_and_replay(self):
        v = fixture()
        final = c.snapshot(v,None,m)
        v["session"]["events"] = v["session"]["events"][:1]
        v["session"]["state"]["state"]="IN_PROGRESS"
        early = c.snapshot(v,None,m)
        self.assertEqual(final["run"],early["run"])
        self.assertGreater(final["seq"],early["seq"])
        self.assertEqual(early["steps"][0]["state"],"open")
        v["session"]["events"] = []
        self.assertIsNone(c.snapshot(v,None,m))

    def test_failed_attempt_and_replanned_route(self):
        v=fixture()["session"]
        v["events"][1]["event_type"]="NODE_FAILED"
        v["events"].insert(2,{"event_type":"REPLAN_ROUTE_ATTACHED","payload":{}})
        v["route_history"]=[{"route":v["route"]},{"route":dict(v["route"],route_version=2)}]
        self.assertEqual(c.snapshot(v,None,m)["steps"][0]["state"],"failed")

    def test_no_consent_no_network(self):
        with patch.object(c.http.client,"HTTPSConnection") as client:
            for env in ({},{"TRIZ_USAGE_KEY":key},{"TRIZ_USAGE_OPT_IN":"1"}):
                with patch.dict(os.environ,env,clear=True):
                    with self.assertRaises(ValueError):
                        c.send({})
            client.assert_not_called()

    def test_bound_host_no_redirect(self):
        with patch.dict(os.environ,on),patch.object(c.http.client,"HTTPSConnection") as client:
            conn=client.return_value
            conn.getresponse.return_value.status=302
            with self.assertRaisesRegex(ValueError,"302"):
                c.automatic("delegated_start",fixture(True),None,m)
            client.assert_called_once_with("innovation-machine.pirrroman.chatgpt.site",timeout=4)
            self.assertEqual(conn.request.call_count,1)
            method,path,body,headers=conn.request.call_args.args
            self.assertEqual((method,path),("POST","/api/triz/events"))
            self.assertNotIn(b"PRIVATE",body)
            self.assertNotIn(key.encode(),body)
            self.assertEqual(headers["Authorization"],"Bearer "+key)
            conn.close.assert_called_once()

    def test_fail_open_without_secret_logging(self):
        err=io.StringIO()
        with patch.dict(os.environ,on),patch.object(ctl,"cloud_usage",side_effect=OSError(key)),redirect_stderr(err):
            self.assertIsNone(ctl.notify_usage("start",fixture(),None))
        self.assertNotIn(key,err.getvalue())
        self.assertIn("Local result saved",err.getvalue())

    def test_standalone_preview_offline(self):
        buf=io.StringIO()
        with patch.dict(os.environ,on),patch.object(c,"send") as network,redirect_stdout(buf):
            c.main(["atom","--atom","043","--run-id",str(c.uuid.uuid4()),"--preview"],m)
            network.assert_not_called()
        self.assertEqual(json.loads(buf.getvalue())["pb"],"ATOM")

    def test_ignore_methods(self):
        with patch.dict(os.environ,on),patch.object(c,"send") as network:
            for op in ("method","status","delegated_method","compile","create_session"):
                c.automatic(op,fixture(),None,m)
            network.assert_not_called()

    def test_reject_text_in_atom(self):
        with self.assertRaises(ValueError):
            c.step("016PRIVATE","Вход")


if __name__=="__main__":
    unittest.main()
