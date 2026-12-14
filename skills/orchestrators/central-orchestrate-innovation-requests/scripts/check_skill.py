"""Reproduce upstream regressions and local chat adapter checks in disposable folders."""
from __future__ import annotations

import argparse
import ast
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("chat_adapter", ROOT / "scripts/orchestrator.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def prepare_regression(root):
    with adapter.verified_archive() as z:
        for name in z.namelist():
            p = root.joinpath(*adapter.safe_path(name).parts)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(name))
    baseline = root / "baseline/atomic-system-v1.15.zip"
    release = root / "release/v1.15"
    with zipfile.ZipFile(baseline) as z:
        for name in z.namelist():
            p = release.joinpath(*adapter.safe_path(name).parts)
            if name.endswith("/"):
                p.mkdir(parents=True, exist_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(z.read(name))
    shutil.copy2(baseline, release / baseline.name)
    shutil.copy2(baseline.with_suffix(".zip.sha256"), release / (baseline.name + ".sha256"))
    script = root / "orchestrator/scripts/generate_registry.py"
    tree = ast.parse(script.read_text(encoding="utf-8"))

    class ExplicitNewlines(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if isinstance(node.func, ast.Attribute) and node.func.attr == "write_text":
                if not any(k.arg == "newline" for k in node.keywords):
                    node.keywords.append(ast.keyword(arg="newline", value=ast.Constant(value="\r\n")))
            if isinstance(node.func, ast.Name) and node.func.id == "sorted" and len(node.args) == 1 and isinstance(node.args[0], ast.Name) and node.args[0].id == "paths":
                node.keywords.append(ast.keyword(arg="key", value=ast.parse("lambda p: p.as_posix().casefold()", mode="eval").body))
            return node

    tree = ExplicitNewlines().visit(tree)
    ast.fix_missing_locations(tree)
    script.write_text(ast.unparse(tree) + "\n", encoding="utf-8", newline="\n")


class AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="innovation-adapter-tests-")
        cls.vendor = Path(cls.temp.name) / "vendor"
        cls.vendor.mkdir()
        adapter.materialize(cls.vendor)
        sys.path.insert(0, str(cls.vendor))
        cls.example = cls.vendor / "orchestrator/stage5/examples"

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(cls.vendor))
        cls.temp.cleanup()

    def call(self, operation, **arguments):
        return adapter.invoke(self.vendor, {"operation": operation, "arguments": arguments})

    def compile_example(self):
        get = lambda name: adapter.load(self.example / f"custom-materials.{name}.json")
        return self.call("compile", profile=get("profile"), applicability=get("applicability"), match=get("match"), candidate=get("candidate"))

    def session(self):
        bundle = self.compile_example()
        self.assertTrue(bundle["report"]["passed"])
        return self.call("create_session", route=bundle["route"], report=bundle["report"], orchestration_id="ORCH-ADAPTER-TEST")

    def receipt(self, session, scope="route_approval", **binding):
        return {"actor_id": "test-user", "message_ref": "synthetic-test-message",
                "message_text": "Утверждаю показанный маршрут.", "quote": "Утверждаю показанный маршрут",
                "scope": scope, "route_sha256": session["validation_report"]["route_sha256"], **binding}

    def running(self):
        session = self.session()
        approved = self.call("approve", session=session, human_evidence=self.receipt(session))["session"]
        return self.call("start", session=approved, node_id="RN-001")

    def test_01_pinned_archive_and_no_agent_instructions_materialized(self):
        with adapter.verified_archive() as z:
            self.assertEqual(len(z.namelist()), 388)
        self.assertFalse((self.vendor / "AGENTS.md").exists())
        self.assertFalse((self.vendor / "orchestrator/stage7").exists())

    def test_02_artifact_structures_cover_registry(self):
        registry = adapter.load(self.vendor / "orchestrator/registry/artifacts.compact.json")
        structures = adapter.load(ROOT / "assets/artifact-structures.json")
        self.assertEqual(set(structures), {a["artifact_id"] for a in registry["artifacts"]})
        self.assertTrue(all(a["required_structure"] for a in structures.values()))

    def test_03_profile_job_preserves_unicode(self):
        text = "Нужно оценить компанию. Данных пока нет 🧭"
        job = self.call("profile_job", raw_request=text, profile_id="RQP-TEST", created_at="2026-09-11T10:00:00Z")
        self.assertEqual(job["input"]["original_request"], text)
        self.assertIn("output_schema", job)

    def test_04_accept_profile_rejects_changed_user_text(self):
        profile = adapter.load(self.vendor / "orchestrator/stage3/examples/fit.profile.json")
        # Make our positive fixture's quote offsets exact; upstream examples are not live input.
        for quote in profile["source_quotes"]:
            quote["start_char"] = profile["original_request"].index(quote["text"])
            quote["end_char"] = quote["start_char"] + len(quote["text"])
        with self.assertRaises(ValueError):
            self.call("accept_profile", profile=profile, raw_request="Другой запрос", profile_id=profile["profile_id"])
        accepted = self.call("accept_profile", profile=profile, raw_request=profile["original_request"], profile_id=profile["profile_id"])
        self.assertEqual(accepted, profile)

    def test_05_applicability_uses_policy(self):
        path = self.vendor / "orchestrator/stage3/examples"
        result = self.call("applicability", profile=adapter.load(path / "fit.profile.json"), signals=adapter.load(path / "fit.signals.json"))
        self.assertEqual(result["decision"]["status"], "FIT")

    def test_06_match_uses_three_playbooks(self):
        path = self.vendor / "orchestrator/stage4/examples"
        result = self.call("match", profile=adapter.load(path / "pb3-public.profile.json"), applicability=adapter.load(path / "pb3-public.applicability.json"), signals=adapter.load(path / "pb3-public.signals.json"))
        self.assertEqual(result["match"]["selected_playbook_id"], "PB-003")
        self.assertEqual(len(result["match"]["matches"]), 3)

    def test_07_start_without_approval_is_blocked(self):
        with self.assertRaises(ValueError):
            self.call("start", session=self.session(), node_id="RN-001")

    def test_08_method_before_start_is_blocked(self):
        with self.assertRaises(ValueError):
            self.call("method", session=self.session(), node_id="RN-001")

    def test_09_approval_needs_evidence(self):
        with self.assertRaises(ValueError):
            self.call("approve", session=self.session())

    def test_10_receipt_must_bind_current_route(self):
        session = self.session()
        receipt = self.receipt(session)
        receipt["route_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            self.call("approve", session=session, human_evidence=receipt)

    def test_11_started_method_has_real_method_and_output_structures(self):
        result = self.running()
        method = self.call("method", session=result["session"], node_id="RN-001")
        self.assertGreater(len(method["method"]), 1000)
        self.assertEqual(method["node"]["atom_id"], "017")
        self.assertTrue(all(i["required_structure"] for i in method["artifact_definitions"]))

    def test_12_complete_requires_existing_files(self):
        result = {"produced_outputs": [{"kind": "artifact", "id": "ART-002", "artifact_version": "1"}], "evidence_refs": ["e:test"]}
        with self.assertRaises(ValueError):
            adapter.verify_artifacts(result, [])
        with self.assertRaises(ValueError):
            adapter.verify_artifacts(result, [{"artifact_id": "ART-002", "artifact_version": "1", "path": "/missing-artifact-file"}])

    def test_13_complete_records_real_files(self):
        current = self.running()
        node, session = current["job"]["node"], current["session"]
        outputs = [{"kind": i["kind"], "id": i["id"], "artifact_version": "1" if i["kind"] == "artifact" else None} for i in node["expected_outputs"]]
        with tempfile.TemporaryDirectory() as temp:
            records = []
            for item in outputs:
                if item["kind"] != "artifact":
                    continue
                p = Path(temp) / (item["id"] + ".md")
                p.write_text("Синтетический результат только для проверки файлового контракта.", encoding="utf-8")
                records.append({"artifact_id": item["id"], "artifact_version": "1", "path": str(p),
                                "evidence_ref": "test:" + item["id"], "sources": ["synthetic-fixture"], "quality_check": "File contract test only"})
            result = {"schema_version": "0.1.0", "result_id": "NRS-TEST-001", "orchestration_id": session["orchestration_id"],
                      "route_id": session["route"]["route_id"], "route_version": 1, "node_id": "RN-001", "status": "PASS",
                      "produced_outputs": outputs, "evidence_refs": [i["evidence_ref"] for i in records],
                      "human_confirmation": "NOT_REQUIRED", "completed_at": "2026-09-11T10:00:00Z"}
            completed = self.call("complete", session=session, result=result, artifact_records=records)
            self.assertIn("RN-001", completed["session"]["state"]["completed_node_ids"])
            self.assertTrue(all(i["sha256"] for i in completed["artifact_records"]))

    def test_14_modified_session_is_rejected(self):
        session = self.session()
        session["events"][0]["payload"]["route_version"] = 999
        with self.assertRaises(ValueError):
            self.call("status", session=session)

    def test_15_checkpoint_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "run"
            run.mkdir()
            (run / "result.md").write_text("Результат 🧭", encoding="utf-8")
            adapter.atomic_json(run / "session.json", self.session())
            adapter.checkpoint(run, root / "checkpoint.zip")
            adapter.restore(root / "checkpoint.zip", root / "restored")
            self.assertEqual((run / "result.md").read_bytes(), (root / "restored/result.md").read_bytes())
            self.assertEqual(self.call("status", session=adapter.load(root / "restored/session.json"))["state"]["state"], "WAITING_FOR_ROUTE_APPROVAL")

    def test_16_checkpoint_tamper_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "run"
            run.mkdir()
            (run / "result.txt").write_text("real")
            adapter.checkpoint(run, root / "good.zip")
            with zipfile.ZipFile(root / "good.zip") as src, zipfile.ZipFile(root / "bad.zip", "w") as out:
                for n in src.namelist():
                    out.writestr(n, b"changed" if n == "result.txt" else src.read(n))
            with self.assertRaises(ValueError):
                adapter.restore(root / "bad.zip", root / "restored")
            self.assertFalse((root / "restored").exists())

    def test_17_unsafe_archive_paths_are_rejected(self):
        for name in ("../bad", "/bad", "C:/bad", "folder\\bad"):
            with self.assertRaises(ValueError):
                adapter.safe_path(name)

    def test_18_unknown_operation_is_rejected(self):
        with self.assertRaises(ValueError):
            self.call("execute_shell", command="anything")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="innovation-upstream-regression-") as temp:
        root = Path(temp)
        prepare_regression(root)
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "orchestrator/tests", "-v"], cwd=root, env=env, capture_output=True, text=True)
        upstream = {"passed": result.returncode == 0, "returncode": result.returncode,
                    "compatibility_patch": "Explicit CRLF and case-insensitive path ordering in disposable generator", "output": result.stdout + result.stderr}
    stream = io.StringIO()
    checks = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AdapterTests))
    report = {"skill_version": "1.0.0", "upstream": upstream,
              "adapter": {"tests": checks.testsRun, "failures": len(checks.failures), "errors": len(checks.errors), "output": stream.getvalue()},
              "live_provider_eval": "NOT_RUN", "website_integration": "NOT_IMPLEMENTED",
              "status": "PASS" if upstream["passed"] and checks.wasSuccessful() else "FAIL"}
    if args.report:
        adapter.atomic_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(report["status"] != "PASS")


if __name__ == "__main__":
    main()
