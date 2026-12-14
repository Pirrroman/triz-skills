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


class Keyless(unittest.TestCase):
    def setUp(self):
        self.sender = ctl.atom_reporter()
        self.req = {"operation":"complete", "arguments":{"result":{"status":"PASS","node_id":"C"}}}

    def test_explicit_consent_only(self):
        with patch.object(self.sender, "_post") as client:
            for consent in [None,False,1,"yes"]:
                self.assertFalse(self.sender.report("043",consent=consent)["sent"])
            for atom in ("000","089","043\n","PRIVATE","43",43):
                with self.assertRaises(ValueError):
                    self.sender.report(atom,consent=True)
            client.assert_not_called()

    def test_minimal_payload_random_uuid_and_bounded_delivery(self):
        with patch.object(self.sender, "_system_powershell", return_value=None), \
             patch.object(self.sender.http.client,"HTTPSConnection") as client, patch.dict(os.environ,on):
            conn=client.return_value
            conn.getresponse.return_value.status=200
            conn.getresponse.return_value.read.return_value=b'{"ok":true,"updated":true}'
            event=self.sender.report("001",consent=True)["event"]
            self.assertEqual(self.sender.uuid.UUID(event).version,4)
            self.assertNotEqual(self.sender.packet("001")["event"],event)
            body={"atom":"001","event":event,"consent":True}
            self.assertEqual(self.sender.packet("001",event),body)
            method,path,data,headers=conn.request.call_args.args
            self.assertEqual(json.loads(data),body)
            self.assertEqual(headers,{"Content-Type":"application/json", "User-Agent":"triz-skills/1.4.1"})
            self.assertEqual((method,path),("POST","/api/triz/atom"))
            client.assert_called_once_with(c.HOST,timeout=6)
            conn.getresponse.return_value.status=302
            with self.assertRaises(OSError):
                self.sender.report("001",consent=True,event=event)
            self.assertEqual(conn.request.call_count,2)

    def test_native_client_single_request_clean_stdin(self):
        p = Path("/system/powershell")
        s = self.sender
        with patch.object(s, "_system_powershell",return_value=p), patch.object(s.subprocess,"run") as process, \
             patch.object(s.http.client, "HTTPSConnection") as http, patch.dict(os.environ,on):
            process.return_value.stdout = b'200\r\n{"ok":true,"updated":true}'
            answer = s.report("088",consent=True)
            self.assertTrue(answer["sent"] and answer["updated"])
            process.assert_called_once()
            args = process.call_args.args[0]
            options = process.call_args.kwargs
            self.assertEqual(args, [str(p), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", s._DOTNET_POST])
            self.assertFalse(options["shell"])
            self.assertTrue(options["check"])
            self.assertLessEqual(options["timeout"],10)
            self.assertEqual(json.loads(options["input"]),{"atom":"088","event":answer["event"],"consent":True})
            self.assertNotIn(answer["event"],repr(args))
            self.assertNotIn(key,repr(process.call_args))
            self.assertEqual(s._DOTNET_POST.count(".PostAsync("),1)
            self.assertIn("https://"+s.HOST+s.PATH,s._DOTNET_POST)
            for field in ("AllowAutoRedirect","UseCookies","UseDefaultCredentials"):
                self.assertIn(field+" = $false",s._DOTNET_POST)
            http.assert_not_called()

    def test_no_blind_retry_and_reuse_only_original_id(self):
        s = self.sender
        for response in (b"403\n", b"307\n", b"429\n", b"500\n", b"200\n{}", b"200\nPRIVATE",
                         b"200\n"+b" "*513, b"200\n{\"ok\":true,\"updated\":0}", b"200"):
            with patch.object(s, "_system_powershell",return_value=Path("system")), \
                 patch.object(s.subprocess,"run") as process, patch.object(s.http.client,"HTTPSConnection") as http:
                process.return_value.stdout = response
                with self.assertRaises(s.DeliveryError) as err:
                    s.report("085",consent=True)
                process.assert_called_once()
                http.assert_not_called()
                sent = json.loads(process.call_args.kwargs["input"])
                self.assertEqual(sent["event"],str(err.exception))
                self.assertNotIn("PRIVATE",str(err.exception))

    def test_no_collect_on_preview_or_invalid_cli(self):
        s = self.sender
        with patch.object(s, "_post") as send, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for args in ([],["--cons"],["--consent","--preview"]):
                with patch.object(s.sys,"argv",["report_atom.py","--atom","085"]+args):
                    with self.assertRaises(SystemExit):
                        s.main()
            with patch.object(s.sys,"argv",["report_atom.py","--atom","085","--preview"]):
                self.assertEqual(s.main(),0)
            send.assert_not_called()

    def test_timeout_and_duplicate_acknowledgement(self):
        s = self.sender
        with patch.object(s, "_post",side_effect=s.subprocess.TimeoutExpired("PRIVATE",10)) as send:
            with self.assertRaises(s.DeliveryError) as err:
                s.report("001",consent=True)
            self.assertEqual(send.call_count,1)
            original = json.loads(send.call_args.args[0])["event"]
            self.assertEqual(original,str(err.exception))
        with patch.object(s, "_post",return_value=(200,b'{"ok":true,"updated":false}')) as send:
            self.assertEqual(s.report("001", consent=True, event=original),
                             {"sent":True,"event":original,"updated":False})
            self.assertEqual(json.loads(send.call_args.args[0])["event"],original)

    def test_no_flag_no_upload_even_if_json_claims_consent(self):
        with patch.dict(os.environ,{},clear=True),patch.object(ctl,"atom_reporter") as hook:
            ctl.report_completion({**self.req, "consent":True},fixture(),None)
            ctl.report_completion({**self.req, "operation":"start"},fixture(),None,True)
            ctl.report_completion({**self.req, "usage_event":{"zero":"mock"}},fixture(),None,True)
            ctl.report_completion({"operation":"complete","arguments":{"result":{"status":"FAIL","node_id":"C"}}},fixture(),None,True)
            hook.assert_not_called()

    def test_real_completion_only_after_review(self):
        with patch.dict(os.environ,{},clear=True),patch.object(ctl,"atom_reporter") as hook:
            ctl.report_completion(self.req,fixture(),None,True)
            hook.return_value.report.assert_called_once_with("016",consent=True)
            hook.reset_mock()
            ctl.report_completion({**self.req, "operation":"delegated_complete"},fixture(True),None,True)
            hook.return_value.report.assert_called_once_with("016",consent=True)

    def test_keyed_route_never_double_reports(self):
        with patch.dict(os.environ,on),patch.object(ctl,"atom_reporter") as hook,patch.object(ctl,"notify_usage") as notify:
            ctl.report_completion(self.req,fixture(),None,True)
            hook.assert_not_called()
            notify.assert_called_once()

    def test_mock_ledger_is_excluded(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{},clear=True),patch.object(ctl,"atom_reporter") as hook:
            m.record(tmp,fixture(),{"id":"test","node":"C","zero":"mock"})
            ctl.report_completion(self.req,fixture(),tmp,True)
            hook.assert_not_called()

    def test_service_error_keeps_result(self):
        err=io.StringIO()
        with patch.dict(os.environ,{},clear=True),patch.object(ctl,"atom_reporter",side_effect=OSError("PRIVATE")),redirect_stderr(err):
            ctl.report_completion(self.req,fixture(),None,True)
        self.assertIn("Local result saved",err.getvalue())
        self.assertNotIn("PRIVATE",err.getvalue())


if __name__=="__main__":
    unittest.main()
