"""Offline checks of lf_workflow.py. Run with python -m unittest discover -s tools -p test_workflow_run.py."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lf_l3_l4_toolbox as tb
import lf_workflow
import toolbox_scenario as scenario

STA0, STA1 = "1.1.sta0000", "1.1.sta0001"
UNIT = "192.0.2.20"


class WorkflowRunTests(unittest.TestCase):
    """The real workflow code over a LANforge that only remembers endpoint names."""

    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.results = Path(box.name)
        self.endpoints, self.sampled, self.deleted = set(), [], []
        self.fail_create = self.fail_round = None
        clients = [{"name": port.rsplit(".", 1)[-1], "port": port, "ip": "192.0.2.10", "os": "Linux",
                    "kind": "virtual", "radio": "1.1.wiphy0"} for port in (STA0, STA1)]
        patches = [
            patch.object(tb, "RESULTS_DIR", tb.RESULTS_DIR),
            patch.object(scenario.Scenario, "manager", return_value=object()),
            patch.object(tb, "Realm", self.realm()),
            patch.object(tb, "list_clients", return_value=clients),
            patch.object(tb, "create_traffic", side_effect=self.create),
            patch.object(tb, "result_file"),
            patch.object(tb, "sample_round", side_effect=self.sample),
            patch.object(tb, "stop_traffic"),
            patch.object(tb.rp, "reports", side_effect=self.report),
            patch.object(tb, "delete_traffic", side_effect=lambda lf, names: self.deleted.extend(names)),
        ] + [patch.object(layer, "existing", side_effect=lambda: set(self.endpoints))
             for layer in (tb.L3Test, tb.L4Test, tb.GenTest)]
        for each in patches:
            each.start()
            self.addCleanup(each.stop)

    def realm(self):
        return type("Realm", (), {"__init__": lambda *args, **kwargs: None,
                                  "duration_time_to_seconds": staticmethod(tb.Realm.duration_time_to_seconds)})

    def create(self, lf, args, test, picked, os_of):
        layer = tb.L3Test(lf, args) if test in tb.L3Test.TESTS else tb.GenTest(lf, args)
        names = [name for _, name, _ in layer.endpoint_jobs(
            picked, layer.endpoint_variants(test, layer.settings(test)))]
        if test == self.fail_create:
            self.endpoints.update(names[:1])
            raise ValueError("LANforge refused it")
        self.endpoints.update(names)
        return names

    def sample(self, lf, args, names, path, resetter, *, strict_reset):
        if self.fail_round:
            raise self.fail_round
        self.sampled.append((sorted(names), args.duration))
        summary = [{"level": "client", "client": STA0, "client name": "sta0000", "test": "udp", "endpoints": 1, "pass": 1,
                    "result": "PASS", "dl got Mbps": 1, "rtt ms": "", "rssi avg dBm": -40}]
        tb.write_csv(path, summary)
        tb.write_csv(str(Path(path).with_name("samples_summary.csv")), summary)
        return SimpleNamespace(saved=True, interrupted=False, evaluate=lambda pct: dict.fromkeys(names, True))

    def report(self, folder):
        page = Path(folder) / "report.html"
        page.write_text("<!doctype html><head></head>round", encoding="utf-8")
        return [str(page)]

    def call(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = lf_workflow.main(["--mgr", UNIT, "--results", str(self.results), *argv])
        return code, out.getvalue()

    def do(self, steps, expect=(0, 0, 0), run_id="wf1"):
        return self.call("--run-id", run_id, "do", "--name", "job", "--expect", ",".join(map(str, expect)),
                         json.dumps(steps))

    def show(self):
        _, out = self.call("show")
        return json.loads(out.split("Workflows: ", 1)[1].splitlines()[0])

    def setup_two(self):
        code, out = self.do([{"step": "clients", "clients": [STA0, STA1]},
                             {"step": "traffic", "tests": ["tcp", "udp"], "clients": [STA0, STA1],
                              "options": {"upstream": "1.1.eth1", "download": "2M"}}])
        self.assertEqual(code, 0, out)
        return out

    def folder(self, out):
        lines = [line for line in out.splitlines() if line.startswith("Logs saved in: ")]
        self.assertEqual(len(lines), 1, out)
        return Path(lines[0].split(": ", 1)[1])

    def test_clients_and_traffic_are_saved_and_nothing_is_started(self):
        folder = self.folder(self.setup_two())
        saved, = self.show()
        self.assertEqual([item["test"] for item in saved["suites"]], ["tcp", "udp"])
        self.assertEqual([port["port"] for port in saved["client_sets"][0]["ports"]], [STA0, STA1])
        self.assertEqual(self.sampled, [])
        self.assertIn(STA0, (folder / "report.html").read_text(encoding="utf-8"))

    def test_a_round_runs_only_the_suites_and_clients_asked_for(self):
        self.setup_two()
        before = set(self.endpoints)
        code, out = self.do([{"step": "run", "suites": [2], "clients": [STA0], "options": {"duration": "30s"}}],
                            (1, 2, 0))
        self.assertEqual(code, 0, out)
        (names, duration), = self.sampled
        self.assertEqual(duration, "30s")
        self.assertTrue(names and all("_udp" in name and "sta0000" in name for name in names), names)
        self.assertEqual(self.endpoints, before)
        self.assertTrue((self.folder(out) / "report.html").exists())

    def test_one_report_covers_every_round(self):
        self.setup_two()
        code, out = self.do([{"step": "run", "suites": [1], "options": {"duration": "10s"}},
                             {"step": "run", "suites": [2], "options": {"duration": "10s"}},
                             {"step": "report", "rounds": [1, 2]}], (1, 2, 0))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.show()[0]["reports"][0]["rounds"], [1, 2])
        self.assertIn("Round #2", (self.folder(out) / "report.html").read_text(encoding="utf-8"))

    def test_failed_traffic_is_removed_and_does_not_block_the_workflow(self):
        self.fail_create = "udp"
        code, out = self.do([{"step": "clients", "clients": [STA0]},
                             {"step": "traffic", "tests": ["tcp", "udp"], "clients": [STA0],
                              "options": {"upstream": "1.1.eth1"}}])
        self.assertEqual(code, 2)
        self.assertIn("Test case failed: ", out)
        self.assertIn("LANforge refused it", out)
        saved, = self.show()
        self.assertEqual([item["test"] for item in saved["suites"]], ["tcp"])
        self.assertEqual(saved["incomplete"], [])
        self.assertTrue(self.deleted and all("_udp" in name for name in self.deleted), self.deleted)

    def test_a_stopped_round_keeps_the_traffic_for_the_next_one(self):
        self.setup_two()
        self.fail_round = KeyboardInterrupt()
        code, out = self.do([{"step": "run", "suites": [1], "options": {"duration": "10s"}}], (1, 2, 0))
        self.assertEqual(code, 3)
        self.assertIn("Test case failed: stopped before it finished", out)
        self.assertEqual(self.deleted, [])
        self.fail_round = None
        code, out = self.do([{"step": "run", "suites": [1], "options": {"duration": "10s"}}], (1, 2, 0))
        self.assertEqual(code, 0, out)

    def test_a_workflow_changed_since_approval_is_refused(self):
        self.setup_two()
        code, out = self.do([{"step": "run", "suites": [1], "options": {"duration": "10s"}}], (1, 1, 0))
        self.assertEqual(code, 2)
        self.assertIn("changed since", out)
        self.assertEqual(self.sampled, [])

    def test_a_missing_client_is_refused_not_left_out(self):
        code, out = self.do([{"step": "clients", "clients": [STA0, "1.1.sta0009"]}])
        self.assertEqual(code, 2)
        self.assertIn("1.1.sta0009", out)
        self.assertEqual(self.show(), [])

    def test_only_this_units_workflows_are_shown(self):
        self.setup_two()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            lf_workflow.main(["--mgr", "192.0.2.99", "--results", str(self.results), "show"])
        self.assertIn("Workflows: []", out.getvalue())

    def test_the_live_logs_are_written_where_the_run_card_reads_them(self):
        self.setup_two()
        self.assertIn("udp", (self.results / "job" / "log" / "log_a.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
