import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from scripts import slices, harness
if __package__:
    from . import test_review
else:
    import test_review


class TaskViews(unittest.TestCase):
    invoke = test_review.ReviewCLI.invoke

    def setUp(self):
        test_review.ReviewCLI.setUp(self)
        self.original = self.tasks.read_bytes()
        Path(".specify/spec-slices.json").write_text('{"task_pages":true,"limit":1000}')
        self.units = self.tasks.with_name("task-units.json")

    def test_restore_and_live_index(self):
        self.invoke("--review", "--force-slices")
        blocks = slices.layout.parts(self.tasks)
        self.assertEqual(b"".join(blocks), self.original)
        for key in ("T010", "T013"):
            packet = json.loads(self.invoke("--task", key))
            self.assertTrue(Path(packet["sources"][0]).read_bytes().endswith(packet["original"].encode()))
        self.invoke("--restore")
        self.assertEqual(self.tasks.read_bytes(), self.original)
        self.assertEqual(json.loads(self.invoke("--task", "T010"))["task"], "T010")

    def test_unit_and_limits(self):
        self.units.write_text('{"T010":[["Return book","Verify receipt"]]}')
        data = json.loads(self.invoke("--task", "T010.1"))
        self.assertEqual(data["check"], "Verify receipt")
        for bad in ("T010.0", "T010.2", "T01", "T010.", "T010.-1"):
            self.invoke("--task", bad, reject=True)
        self.invoke("--task", "T010.1", "--limit", 8, reject=True)
        self.invoke("--task", "T010", "--used", 8191, reject=True)

    def test_requirement_policy_defaults_and_project_overrides(self):
        packet = json.loads(self.invoke("--task", "T010"))
        self.assertEqual(packet["requirements_policy"]["acceptance_automation"], "required")
        self.assertTrue(Path(packet["requirements_policy"]["guidance"]).is_file())
        config = Path(".specify/spec-slices.json")
        config.write_text('{"requirements":{"acceptance_automation":"preferred"}}')
        packet = json.loads(self.invoke("--task", "T010"))
        self.assertEqual(packet["requirements_policy"]["acceptance_automation"], "preferred")
        config.write_text('{"requirements":{"acceptance_automation":"not-required"}}')
        packet = json.loads(self.invoke("--task", "T010"))
        self.assertEqual(packet["requirements_policy"]["acceptance_automation"], "not-required")
        config.write_text('{"requirements":{"acceptance_automation":"invalid"}}')
        self.invoke("--task", "T010", reject=True)
        config.write_text('{"requirements":true}')
        self.invoke("--task", "T010", reject=True)

    def test_read_units_in_any_order_without_changing_parent(self):
        self.assertEqual(json.loads(self.invoke("--task", "T010"))["units"], {})
        self.units.write_text('{"T010":[["Return","Verify receipt"],["Log","Verify actor"]]}')
        self.invoke("--review", "--force-slices")
        parent = json.loads(self.invoke("--task", "T010"))
        self.assertEqual(parent["units"], {"T010.1": "Return", "T010.2": "Log"})
        for unit, check in (("T010.2", "Verify actor"), ("T010.1", "Verify receipt")):
            packet = json.loads(self.invoke("--task", unit))
            self.assertEqual((packet["unit"], packet["check"]), (unit, check))
        self.assertEqual(json.loads(self.invoke("--task", "T010")), parent)
        self.assertEqual(slices.layout.read(self.tasks), self.original)

    def test_only_real_tasks(self):
        self.tasks.write_text("~~~\n- [ ] T001 fake\n~~~\n\n- [ ] T013b actual\n  - nested\n")
        self.invoke("--task", "T001", reject=True)
        packet = json.loads(self.invoke("--task", "T013b"))
        self.assertEqual(packet["task"], "T013b")
        self.assertIn("nested", packet["original"])

    def test_formatted_and_suffixed_ids_keep_distinct_task_views(self):
        raw = b"## Work\n\n- [ ] **T055-A First**\n- [ ] T055-B Second\n"
        self.tasks.write_bytes(raw)
        self.units.write_text('{"T055-A":[["Check environment","Record result"]]}')
        self.invoke("--review", "--force-slices")
        self.assertIn("— T055-A]", self.tasks.read_text())
        self.assertEqual(json.loads(self.invoke("--task", "T055-A"))["task"], "T055-A")
        self.assertEqual(json.loads(self.invoke("--task", "T055-B"))["task"], "T055-B")
        self.assertEqual(json.loads(self.invoke("--task", "T055-A.1"))["check"], "Record result")
        self.invoke("--task", "T055", reject=True)
        self.assertEqual(slices.layout.read(self.tasks), raw)

    def test_duplicate_rejected(self):
        self.tasks.write_bytes(self.original+b"- [ ] T010 Duplicate\n")
        self.invoke("--task", "T010", reject=True)

    def test_gherkin(self):
        self.tasks.write_text("- [ ] T014 [US7] Library E2E\n")
        folder = self.tasks.parent/"features"
        folder.mkdir()
        (folder/"returns.feature").write_text("@US7-return\nScenario: Return an overdue book\n")
        self.assertIn("US7-return", json.loads(self.invoke("--task","T014.1"))["check"])
        self.assertEqual(json.loads(self.invoke("--task","T014.2"))["units"], 2)

    def test_bdd_starter(self):
        self.tasks.write_text("- [ ] T014 [US7] BDD\n")
        Path("acceptance").mkdir()
        Path("acceptance/README.md").touch()
        (self.tasks.parent/"livro.feature").write_text(
            "# language: pt\n@US7-C01\nEsquema do Cenário: Busca\n")
        check = json.loads(self.invoke("--task", "T014.1"))["check"]
        self.assertIn("npm --prefix acceptance run check", check)
        self.assertIn("--grep '@US7-C01(", check)

    def test_active_pi_overrides_disk(self):
        Path(".specify/spec-slices.json").write_text('{"harness":"pi"}')
        with patch.dict(os.environ, SPEC_SLICES_PI=json.dumps(dict(model="fixture", url="http://127.0.0.1:8080/v1",
                                                                  window=7000, output=1000, used=50))):
            menu = json.loads(self.invoke("--review", "--force-slices", "--keep-originals"))
            self.assertEqual((menu["window"], menu["available"]), (7000,3902))
            self.invoke("--review", "--force-slices", "--model", "wrong", reject=True)

    def test_no_off_host(self):
        for url in ("http://8.8.8.8/v1", "https://remote.example", "http://a:b@localhost:80",
                    "http://127.0.0.1:8080/v1?key=a"):
            with self.assertRaises(ValueError):
                harness.local_url(url)
        with patch("subprocess.check_output", return_value=b'[]'):
            with self.assertRaises(ValueError):
                harness.local_url("http://192.168.1.20:8080")

    def test_target_uses_provider_and_ignores_secrets(self):
        Path("settings.json").write_text('{"defaultProvider":"local","defaultModel":"one"}')
        Path("models.json").write_text(json.dumps({"providers":{"local":{
            "baseUrl":"http://127.0.0.1:8080/v1","apiKey":"unused",
            "models":[{"id":"two"},{"id":"one","contextWindow":16384,"maxTokens":4096}]}}}))
        with patch.dict(os.environ, PI_CODING_AGENT_DIR=str(Path.cwd())):
            profile = harness.configured()
            self.assertEqual(profile["model"], "one")
            self.assertEqual(profile["window"], 16384)
            self.assertNotIn("unused", str(profile))

    def test_limited_client_and_model_change(self):
        for model in ["first", "second"]:
            with patch.dict(os.environ, SPEC_SLICES_PI=json.dumps(dict(model=model,
                            url="http://127.0.0.1:8080/v1", window=65536,output=2048))):
                with patch.object(slices, "endpoint", return_value=(model, 16384, len)) as endpoint:
                    menu = json.loads(self.invoke("--review", "--force-slices", "--keep-originals"))
                    self.assertEqual(menu["window"], 16384)
                    self.assertEqual(endpoint.call_args.args[1], model)
