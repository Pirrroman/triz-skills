"""Focused regression checks for truthful analytical delegation (synthetic fixtures)."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import delegated as d
a = d.adapter


class DelegatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        a.materialize(cls.root)
        sys.path.insert(0, str(cls.root))
        cls.examples = cls.root / "orchestrator/stage5/examples"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def compile(self, human=False):
        get = lambda suffix: a.load(self.examples / ("custom-materials." + suffix + ".json"))
        candidate = get("candidate")
        if human:
            aid = "041" if human is True else human
            atom = d.registries(self.root)[0][aid]
            target = {"041":"ART-137", "068":"ART-224", "077":"ART-292"}[aid]
            node = candidate["nodes"][0]
            node.update(atom_id=aid, atom_version=atom["entity_version"], condition_ids=atom["condition_ids"], human_gate=True, supports_target_ids=[target])
            candidate.update(nodes=[node], transitions=[], target_outputs=[{"kind":"artifact","id":target}])
            candidate["catalog_review"]["shortlisted_atom_ids"] = [aid, "025", "088"]
            candidate["catalog_review"]["target_coverage"] = [{"target_id":target,"selected_atom_ids":[aid],"alternative_atom_ids":[],"rationale":"Synthetic human-checkpoint fixture."}]
            present = {(i["kind"],i["id"],i["version_relation"]) for i in candidate["initial_inputs"]}
            for artifact_id in atom["inputs"]["artifact_ids"]:
                if ("artifact",artifact_id,"current") not in present:
                    candidate["initial_inputs"].append({"kind":"artifact","id":artifact_id,"version_relation":"current"})
        result = a.invoke(self.root, {"operation":"compile", "arguments":{"profile":get("profile"),"applicability":get("applicability"),"match":get("match"),"candidate":candidate}})
        self.assertTrue(result["report"]["passed"], [x for x in result["report"]["checks"] if not x["passed"]])
        return result

    def records(self, route):
        result = []
        for num, item in enumerate(route["initial_inputs"]):
            path = self.root / ("input-" + str(num) + ".txt")
            path.write_text("Synthetic test evidence; not a real business fact.")
            result.append({**item,"path":str(path),"evidence_ref":"fixture:"+str(num),"sources":["synthetic-test"],"quality_check":"Fixture only"})
        return result

    def create(self, human=False, auth_change=None):
        compiled = self.compile(human)
        raw = "Synthetic test task"
        auth = {"actor_id":"test-user","message_ref":"synthetic-test-message","message_text":"Разрешаю автоматический аналитический проход.","quote":"Разрешаю автоматический аналитический проход.","scope":"delegated_analysis","mode":d.MODE,"source_release":"1.15","profile_id":compiled["route"]["profile_id"],"task_sha256":a.digest(raw.encode()),"allowed_node_ids":[n["route_node_id"] for n in compiled["route"]["nodes"]],"delegates_route_selection":True}
        if auth_change:
            auth.update(auth_change)
        return self.call("delegated_create",route=compiled["route"],report=compiled["report"],orchestration_id="ORCH-DELEGATED-TEST",raw_request=raw,authorization=auth,input_records=self.records(compiled["route"]))["session"]

    def call(self, operation, **args):
        return d.invoke(self.root, {"operation":operation,"arguments":args})

    def running(self, human=False):
        session = self.create(human)
        if human:
            for cid in session["route"]["nodes"][0]["condition_ids"]:
                session = self.call("delegated_decision",session=session,node_id="RN-001",condition_id=cid,decision="false",basis={"kind":"analysis_scope","explanation":"Synthetic fixture excludes conditional branches; not a real business decision","not_corporate_approval":True},evidence_records=[session["initial_records"][0]])["session"]
        session = self.call("delegated_start",session=session,node_id="RN-001")["session"]
        return self.call("delegated_method",session=session,node_id="RN-001")["session"]

    def payload(self, session):
        node = session["route"]["nodes"][0]
        records, outputs = [], []
        for item in node["expected_outputs"]:
            if item["kind"] != "artifact":continue
            path = self.root / (item["id"] + ".md")
            path.write_text("Synthetic artifact for contract checks, not research evidence.")
            outputs.append({**item,"artifact_version":"1"})
            records.append({"artifact_id":item["id"],"artifact_version":"1","path":str(path),"evidence_ref":"artifact:"+item["id"],"sources":["synthetic-test"],"quality_check":"Synthetic check"})
        result = {"result_id":"NRS-TEST-1","orchestration_id":session["orchestration_id"],"route_id":session["route"]["route_id"],"route_version":1,"node_id":"RN-001","produced_outputs":outputs,"evidence_refs":[r["evidence_ref"] for r in records],"review_status":"ASSISTANT_REVIEWED","normative_human_acceptance":False,"method_quality_check":"Synthetic fixture","limitations":["No real case"],"completed_at":"2026-09-30T09:00:00Z"}
        return {"session":session,"result":result,"artifact_records":records}

    def participation(self, session, contribution_type=None, quote=None):
        aid = session["route"]["nodes"][0]["atom_id"]
        kind = contribution_type or {"041":"idea","068":"objection","077":"feedback"}[aid]
        quote = quote or {"idea":"Предлагаю проверять задержку подписания и сопоставлять её с оплатами.","objection":"Прогноз будет неполным без зарплаты, налогов и платежей вне документооборота.","feedback":"Полученный анализ помогает выбрать следующий тест, но не подтверждает спрос."}[kind]
        path = self.root / ("participation-" + aid + ".txt")
        path.write_text(quote)
        evidence = {"path":str(path),"evidence_ref":"synthetic-message-file","sources":["synthetic-test-user-message"],"quality_check":"Synthetic fixture; exact message saved"}
        return [{"kind":"human_contribution","contribution_type":kind,"human_evidence":{"actor_id":"test-user","message_ref":"synthetic-contribution-"+aid,"message_text":quote,"quote":quote,"scope":"delegated_participation","route_sha256":session["validation_report"]["route_sha256"],"node_id":"RN-001"},"evidence_records":[evidence]}]

    def test_participation_allows_assistant_review_without_result_approval(self):
        for aid in ("041", "068"):
            with self.subTest(atom=aid):
                session = self.running(human=aid)
                payload = self.payload(session)
                payload["participation_records"] = self.participation(session)
                value = self.call("delegated_complete",**payload)
                self.assertEqual(value["status"]["node_review_statuses"]["RN-001"],"ASSISTANT_REVIEWED")
                saved = json.loads(json.dumps(value["session"]))
                self.assertNotIn("human_evidence",saved["events"][-1]["payload"])
                self.assertFalse(value["status"]["normative_route_completed"])
                self.assertEqual(self.call("delegated_status",session=saved)["state"],"ANALYTICAL_ROUTE_COMPLETED")

    def test_checkpoints_reject_missing_or_bare_participation(self):
        for aid in ("041", "068"):
            session = self.running(human=aid)
            for quote in (None, "Принимаем", "Все принимаем, продолжай дальше по плану.", "Да, полностью согласен, всё одобряем!", "Okay, accepted, please continue as planned."):
                with self.subTest(atom=aid,quote=quote):
                    payload = self.payload(session)
                    if quote:
                        payload["participation_records"] = self.participation(session,quote=quote)
                    with self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_substantive_contribution_after_acceptance_prefix_is_preserved(self):
        quotes = {
            "041":"Да, принимаем, но предлагаю сначала проверять задержки подписания актов.",
            "068":"Да, принимаем, но без зарплаты и налогов прогноз общей ликвидности будет неполным.",
        }
        for aid, quote in quotes.items():
            with self.subTest(atom=aid):
                session = self.running(human=aid)
                payload = self.payload(session)
                payload["participation_records"] = self.participation(session,quote=quote)
                value = self.call("delegated_complete",**payload)
                self.assertEqual(value["status"]["node_review_statuses"]["RN-001"],"ASSISTANT_REVIEWED")
                self.assertNotIn("human_evidence",value["session"]["events"][-1]["payload"])

    def test_checkpoints_preserve_participation_binding_and_file_checks(self):
        session = self.running(human="068")
        for fault in ("assistant", "wrong_node", "wrong_type", "missing_file", "no_human", "false_normative"):
            payload = self.payload(session)
            payload["participation_records"] = self.participation(session)
            part = payload["participation_records"][0]
            if fault == "assistant":part["human_evidence"]["actor_id"] = "assistant"
            elif fault == "wrong_node":part["human_evidence"]["node_id"] = "RN-OTHER"
            elif fault == "wrong_type":part["contribution_type"] = "idea"
            elif fault == "missing_file":part["evidence_records"][0]["path"] = "/missing-participation-test"
            elif fault == "no_human":payload["participation_records"] = [{"kind":"real_execution","execution_description":"Synthetic fixture","not_simulated":True,"evidence_records":part["evidence_records"]}]
            else:payload["result"]["normative_human_acceptance"] = True
            with self.subTest(fault=fault), self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_claimed_user_confirmation_still_requires_result_receipt(self):
        for aid in ("041", "068"):
            payload = self.payload(self.running(human=aid))
            payload["participation_records"] = self.participation(payload["session"])
            payload["result"]["review_status"] = "USER_CONFIRMED"
            with self.subTest(atom=aid), self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_closeout_still_requires_actual_result_approval(self):
        session = self.running(human="077")
        payload = self.payload(session)
        payload["participation_records"] = self.participation(session)
        with self.assertRaisesRegex(ValueError,"actual human review"):self.call("delegated_complete",**payload)
        payload["result"]["review_status"] = "USER_CONFIRMED"
        with self.assertRaises(ValueError):self.call("delegated_complete",**payload)
        payload["human_evidence"] = {**payload["participation_records"][0]["human_evidence"],"scope":"delegated_node_result","result_id":payload["result"]["result_id"]}
        self.assertEqual(self.call("delegated_complete",**payload)["status"]["state"],"ANALYTICAL_ROUTE_COMPLETED")

    def test_real_atoms_still_require_actual_result_approval(self):
        payload = self.payload(self.running())
        for aid in d.REAL_ATOMS:
            session = copy.deepcopy(payload["session"])
            session["route"]["nodes"][0]["atom_id"] = aid
            state = {"running":["RN-001"],"methods_loaded":["RN-001"]}
            with self.subTest(atom=aid), self.assertRaisesRegex(ValueError,"actual human review"):
                d.check_result(session,state,payload,d.registries(self.root)[0])

    def test_patch_preserves_v110_schema_and_existing_event_history(self):
        session = self.call("delegated_complete",**self.payload(self.running()))["session"]
        self.assertEqual(session["schema_version"],"1.1.0")
        before = copy.deepcopy(session)
        self.call("delegated_status",session=session)
        self.assertEqual(session,before)
        compiled = self.call("delegated_compile",**self.gated_arguments())
        self.assertEqual(compiled["report"]["schema_version"],"1.1.0")
        d.validate_binding(self.root,compiled["route"],compiled["report"])

    def gated_arguments(self, absent_producer=False):
        get = lambda suffix: a.load(self.examples / ("custom-materials." + suffix + ".json"))
        candidate = get("candidate")
        atoms, _ = d.registries(self.root)
        selected = ["016", "017"] if not absent_producer else ["017"]
        candidate["nodes"] = []
        for n, aid in enumerate(selected, 1):
            atom = atoms[aid]
            candidate["nodes"].append({"route_node_id":f"RN-{n:03}","atom_id":aid,"atom_version":atom["entity_version"],"source_playbook_node_id":None,"phase":"analysis","obligation":"MANDATORY","inclusion_reason":"Synthetic deferred-input fixture","condition_ids":atom["condition_ids"],"human_gate":atom["human_input_required"],"supports_target_ids":["ART-005"]})
        candidate["initial_inputs"] = [i for i in candidate["initial_inputs"] if i["id"] != "ART-001"]
        candidate["initial_inputs"].append({"kind":"artifact","id":"ART-252","version_relation":"current"})
        candidate["target_outputs"] = [{"kind":"artifact","id":"ART-005"}]
        candidate["transitions"] = [{"from":"RN-001","to":"RN-002","outcome":"default","condition_id":None,"rationale":"Research uses real planning output"}] if not absent_producer else []
        candidate["catalog_review"]["shortlisted_atom_ids"] = selected + ["025","088"]
        candidate["catalog_review"]["target_coverage"] = [{"target_id":"ART-005","selected_atom_ids":selected,"alternative_atom_ids":["025","088"],"rationale":"Synthetic two-step contract test"}]
        return {"profile":get("profile"),"applicability":get("applicability"),"match":get("match"),"candidate":candidate}

    def test_explicit_deferred_input_validation_preserves_legacy_failure(self):
        args = self.gated_arguments()
        result = self.call("delegated_compile", **args)
        self.assertEqual(result["route"]["status"],"PROPOSED")
        self.assertEqual(result["report"]["status"],"VALIDATED_WITH_RUNTIME_INPUT_GATES")
        self.assertFalse(result["report"]["legacy_report"]["passed"])
        d.validate_binding(self.root,result["route"],result["report"])
        # The potential producer does not make its uncreated file available at execution.
        session = {"route":result["route"],"initial_records":self.records(result["route"])}
        state = {"completed":["RN-001"],"running":[],"decisions":{},"outputs":{"RN-001":[]}}
        ready = d.readiness(session,state,d.registries(self.root)[0])
        self.assertEqual(ready["blocked_nodes"]["RN-002"],"MISSING_REQUIRED_INPUTS")

    def test_deferred_validator_rejects_nonexistent_producer(self):
        with self.assertRaises(ValueError):self.call("delegated_compile",**self.gated_arguments(True))

    def test_prior_version_satisfied_only_by_actual_ancestor_output(self):
        session = self.create(human=True)
        # Contract evaluator distinguishes current and prior; readiness adds an actual
        # earlier artifact as a prior version, never an unexecuted planned artifact.
        expr = {"kind":"artifact_ref","artifact_id":"ART-137","version_relation":"prior_version"}
        self.assertFalse(d.expression_ok(expr,set(),{}))
        self.assertTrue(d.expression_ok(expr,{("artifact","ART-137","prior_version")},{}))

    def test_human_checkpoint_accepts_real_bound_participation(self):
        session = self.running(human=True)
        payload = self.payload(session)
        payload["result"]["review_status"] = "USER_CONFIRMED"
        base = {"actor_id":"test-user","message_ref":"synthetic-contribution","message_text":"Предлагаю проверять задержку подписания и сопоставлять её с оплатами.","quote":"Предлагаю проверять задержку подписания и сопоставлять её с оплатами.","route_sha256":session["validation_report"]["route_sha256"],"node_id":"RN-001"}
        payload["human_evidence"] = {**base,"scope":"delegated_node_result","result_id":payload["result"]["result_id"]}
        payload["participation_records"] = [{"kind":"human_contribution","contribution_type":"idea","human_evidence":{**base,"scope":"delegated_participation"},"evidence_records":[session["initial_records"][0]]}]
        result = self.call("delegated_complete",**payload)
        self.assertEqual(result["status"]["state"],"ANALYTICAL_ROUTE_COMPLETED")
        self.assertFalse(result["status"]["normative_route_completed"])

    def test_unauthorized_and_wrong_scope(self):
        for change in ({"delegates_route_selection":False},{"scope":"other"},{"profile_id":"RQP-OTHER"},{"allowed_node_ids":["RN-001"]},{"task_sha256":"0"*64}):
            with self.subTest(change=change), self.assertRaises(ValueError):self.create(auth_change=change)

    def test_method_requires_start(self):
        with self.assertRaises(ValueError):self.call("delegated_method",session=self.create(),node_id="RN-001")

    def test_wrong_node_and_dependency(self):
        session = self.create()
        for nid in ("RN-999","RN-003"):
            with self.assertRaises(ValueError):self.call("delegated_start",session=session,node_id=nid)

    def test_missing_initial_evidence(self):
        session = self.create()
        session["initial_records"].pop()
        with self.assertRaises(ValueError):self.call("delegated_status",session=session)

    def test_missing_outputs(self):
        payload = self.payload(self.running())
        payload["result"]["produced_outputs"] = []
        payload["artifact_records"] = []
        with self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_missing_file(self):
        payload = self.payload(self.running())
        payload["artifact_records"][0]["path"] = "/missing-file-for-test"
        with self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_wrong_result_scope(self):
        payload = self.payload(self.running())
        payload["result"]["route_id"] = "ROUTE-OTHER"
        with self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_valid_delegation_persists_and_replays(self):
        value = self.call("delegated_complete",**self.payload(self.running()))
        session = json.loads(json.dumps(value["session"]))
        status = self.call("delegated_status",session=session)
        self.assertEqual(status["node_review_statuses"]["RN-001"],"ASSISTANT_REVIEWED")
        self.assertFalse(status["normative_route_completed"])
        self.assertNotIn("human_confirmation",session["events"][-1]["payload"]["result"])
        session["events"][1]["payload"]["node_id"] = "RN-003"
        with self.assertRaises(ValueError):self.call("delegated_status",session=session)

    def test_mandatory_human_pause_and_no_auto_completion(self):
        session = self.running(human=True)
        self.assertEqual(self.call("delegated_status",session=session)["state"],"WAITING_FOR_HUMAN")
        with self.assertRaises(ValueError):self.call("delegated_complete",**self.payload(session))
        payload = self.payload(session)
        payload["result"]["review_status"] = "USER_CONFIRMED"
        with self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_boolean_cannot_claim_corporate_approval(self):
        session = self.create(human=True)
        for kind in ("risk_acceptance","budget_approval"):
            with self.assertRaises(ValueError):
                self.call("delegated_decision",session=session,node_id="RN-001",condition_id="COND-ATOM-041-0D167C8C3B",decision="false",basis={"kind":kind,"explanation":"invalid","not_corporate_approval":False},evidence_records=[session["initial_records"][0]])

    def test_legacy_confirmation_forbidden(self):
        payload = self.payload(self.running())
        payload["result"]["human_confirmation"] = "CONFIRMED"
        with self.assertRaises(ValueError):self.call("delegated_complete",**payload)

    def test_modified_registered_artifact_fails_replay(self):
        payload = self.payload(self.running())
        session = self.call("delegated_complete",**payload)["session"]
        Path(payload["artifact_records"][0]["path"]).write_text("tampered")
        with self.assertRaises(ValueError):self.call("delegated_status",session=session)


if __name__ == "__main__":
    unittest.main(verbosity=2)
