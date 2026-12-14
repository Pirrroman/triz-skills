"""Regression tests. Synthetic counters only, no access to real conversations."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("controller", Path(__file__).with_name("orchestrator.py"))
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)
m = controller.token_meter()


def session(run="A", pb="PB-001", version=1):
    return {"orchestration_id":run, "route":{"route_id":"R", "route_version":version,
            "base_playbook":{"playbook_id":pb} if pb else None,
            "nodes":[{"route_node_id":"RN-001", "atom_id":"016", "phase":"Plan"},
                     {"route_node_id":"RN-002", "atom_id":"016", "phase":"Research"},
                     {"route_node_id":"RN-003", "atom_id":"060", "phase":"Research"}]}}


def usage(n=120):
    return {"input_tokens":n, "input_tokens_details":{"cached_tokens":n//2},
            "output_tokens":30, "output_tokens_details":{"reasoning_tokens":8}}


def snap(n):
    return {"source_id":"A", "counters":usage(n)}


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.s = session()
        self.event = {"id":"req-1","node":"RN-001","usage":usage()}

    def add(self, **kw):
        return m.record(self.root,self.s,{**self.event,**kw})

    def test_subtotals(self):
        x = self.add()["usage"]
        self.assertEqual((x["total_tokens"],x["uncached_plus_output"],x["reasoning_output_tokens"]),(150,90,8))

    def test_aliases_and_missing_cache(self):
        u=m.normalize({"prompt_tokens":12,"completion_tokens":9,"completion_tokens_details":{"reasoning_tokens":4}})
        self.assertEqual((u["total_tokens"],u["reasoning_output_tokens"]),(21,4))
        self.assertIsNone(u["uncached_plus_output"])

    def test_reject_bad_counts(self):
        for k,v in [("input_tokens",True),("cached_input_tokens",121),("output_tokens",-1),
                    ("reasoning_output_tokens",31),("output_tokens",1.5),("total_tokens",151)]:
            with self.subTest(field=k),self.assertRaises(ValueError):
                self.add(usage={**usage(),k:v})

    def test_counter_difference(self):
        u,span=m.delta(snap(100),snap(140))
        self.assertEqual((u["total_tokens"],u["uncached_plus_output"]),(40,20))
        self.assertEqual(span["end"]-span["start"],40)

    def test_counter_reset_or_stale(self):
        for n in (80,100):
            with self.assertRaises(ValueError):m.delta(snap(100),snap(n))
        with self.assertRaises(ValueError):m.delta(snap(1),dict(snap(5),source_id="B"))

    def test_snapshot_ignores_messages_and_truncated_tail(self):
        p=self.root/"test.jsonl"
        usage_event={"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":usage()}}}
        p.write_text(json.dumps(usage_event)+'\n{"type":"event_msg","payload":{"type":"user_message","text":"private"}}\n'
                     +json.dumps(usage_event)+'\n{"type":"event_msg","payload":{"type":"token_count"',encoding="utf-8")
        s=m.snapshot(p)
        self.assertNotIn("private",json.dumps(s))
        self.assertNotIn(str(p),json.dumps(s))
        self.assertEqual(s["counters"]["total_tokens"],150)

    def test_overlapping_intervals(self):
        def interval(k,a,b):
            return m.record(self.root,self.s,{"id":k,"node":"RN-001","before":snap(a),"after":snap(b)})
        interval("a",10,20)
        interval("b",20,40)
        with self.assertRaises(ValueError): interval("c",15,30)
        self.assertEqual(m.report(self.root)["total"]["total_tokens"],30)

    def test_idempotence_and_conflict(self):
        self.add()
        self.add()
        self.assertEqual(m.report(self.root)["total"]["events"],1)
        with self.assertRaises(ValueError):self.add(node="RN-002")

    def test_repeated_atom_stages_multiple_calls(self):
        self.add()
        self.add(id="retry")
        self.add(id="second",node="RN-002")
        m.record(self.root,self.s,{"id":"fixture","node":"RN-003","zero":"mock"})
        r=m.report(self.root)
        self.assertEqual(r["by_atom"][0]["total_tokens"],450)
        self.assertEqual([x["total_tokens"] for x in r["by_stage"]],[300,150])
        self.assertEqual([x["events"] for x in r["nodes"]],[2,1,1])
        self.assertEqual(r["total"]["mock_events"],1)

    def test_unmeasured_is_unknown(self):
        m.bind(self.root,{"session":self.s})
        r=m.report(self.root)
        self.assertEqual(r["coverage"]["missing"],3)
        self.assertIsNone(r["nodes"][0]["total_tokens"])
        self.assertIsNone(r["total"]["total_tokens"])

    def test_bad_scope(self):
        for change in ({"node":"RN-999"},{"stage":"Other"},{"zero":"mock"}):
            with self.assertRaises(ValueError):self.add(**change)

    def test_multiple_runs_and_overhead(self):
        self.add()
        m.record(self.root,session("B","PB-003"),{"id":"req-2","stage":"Intake","usage":usage()})
        r=m.report(self.root)
        self.assertEqual(len(r["by_playbook"]),2)
        self.assertEqual(r["total"]["total_tokens"],300)
        self.assertEqual(r["overhead"]["total_tokens"],150)
        self.assertEqual(sum(a["total_tokens"] for a in r["all_atoms"]),150)

    def test_replan_separate_and_conflict(self):
        self.add()
        m.bind(self.root,session(version=2))
        self.assertEqual(m.report(self.root)["coverage"]["nodes"],6)
        with self.assertRaises(ValueError):m.bind(self.root,session(pb="PB-002"))

    def test_only_counters_saved(self):
        self.add(usage=dict(usage(),personal_data="sensitive"))
        self.assertNotIn("sensitive",json.dumps(m.report(self.root)))

    def test_controller_rejects_mismatched_target(self):
        req={"operation":"complete","arguments":{"session":self.s,"result":{"node_id":"RN-002"}},
             "usage_event":self.event}
        with self.assertRaises(ValueError):controller.metered_invoke(None,None,req,self.root)

    def test_failed_attempt_charged_once(self):
        def fail(root,request):
            raise ValueError("controller refused")
        req={"operation":"delegated_complete","arguments":{"session":self.s,"result":{"node_id":"RN-001"}},
             "usage_event":{"id":"failed","usage":usage()}}
        for _ in range(2):
            with self.assertRaisesRegex(ValueError,"controller refused"):
                controller.metered_invoke(fail,None,req,self.root)
        self.assertEqual(m.report(self.root)["total"]["total_tokens"],150)

    def test_controller_auto_bind(self):
        def create(root,req):return {"session":self.s}
        controller.metered_invoke(create,None,{"operation":"delegated_create"},self.root)
        self.assertEqual(m.report(self.root)["coverage"]["nodes"],3)

    def feed(self,*values):
        p=self.root/"counter.jsonl"
        with p.open("a",encoding="utf-8") as f:
            for n in values:
                event={"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":usage(n)}}}
                f.write(json.dumps(event)+"\n")
        return p

    def test_deferred_sync_idempotent(self):
        log=self.feed(100)
        m.mark(self.root,self.s,{"id":"one","node":"RN-001"},m.snapshot(log))
        self.assertEqual(m.sync(self.root,log)["pending"],["one"])
        self.assertEqual(m.report(self.root)["pending_marks"],1)
        self.feed(100,120,140)
        for _ in range(2):
            self.assertEqual(m.sync(self.root,log)["matched"],1)
        self.assertEqual(m.report(self.root)["pending_marks"],0)
        self.assertEqual(m.report(self.root)["total"]["total_tokens"],20)

    def test_two_marks_same_increment(self):
        log=self.feed(100)
        for n in ["RN-001","RN-002"]:
            m.mark(self.root,self.s,{"id":n,"node":n},m.snapshot(log))
        self.feed(120)
        with self.assertRaises(ValueError):m.sync(self.root,log)

    def test_overhead_mark(self):
        log=self.feed(100)
        m.mark(self.root,self.s,{"id":"two","stage":"planning"},m.snapshot(log))
        self.feed(150)
        m.sync(self.root,log)
        self.assertEqual(m.report(self.root)["overhead"]["total_tokens"],50)

    def test_reset_in_stream(self):
        log=self.feed(100,80)
        with self.assertRaises(ValueError):m.sync(self.root,log)

    def test_readonly_result(self):
        p=self.root/"report.json"
        m.publish(p,{"a":1})
        with self.assertRaises(ValueError):m.publish(p,{"a":2})
        self.assertEqual(m.read(p),{"a":1})


if __name__ == "__main__":
    unittest.main()
