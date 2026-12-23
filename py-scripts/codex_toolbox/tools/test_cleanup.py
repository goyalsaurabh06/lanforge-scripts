"""Offline lifecycle regressions. Run with python -m unittest discover -s tools -p test_cleanup.py."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lf_testcases as cases
import lf_l3_l4_toolbox as tb


class CleanupTests(unittest.TestCase):
    def test_continuous_attenuation_keeps_the_same_traffic_running(self):
        eid = "1.1.1008"
        args = SimpleNamespace(duration="30s", pass_pct=80, atten=eid, atten_settle=0,
                               post_cleanup_cx=True, post_cleanup_all=False)
        samples = Mock(summary=[{"client": "1.1.sta0000"}])
        samples.evaluate.return_value = {"udp_owned": True}
        events = []
        with patch.object(tb, "test_targets", return_value=[("udp", ["1.1.sta0000"])]), \
                patch.object(tb, "create_traffic", return_value=["udp_owned"]), \
                patch.object(tb, "attenuation_snapshot", return_value={eid: [9.0, None, 11.0]}), \
                patch.object(tb, "set_attenuation", side_effect=lambda lf, spec, level, *args: events.append(level)), \
                patch.object(tb, "start_traffic", side_effect=lambda *args: events.append("start")), \
                patch.object(tb, "stop_traffic", side_effect=lambda *args: events.append("stop")), \
                patch.object(tb, "monitor", side_effect=lambda *args, **kwargs: events.append("sample") or samples), \
                patch.object(tb, "delete_traffic", side_effect=lambda *args: events.append("delete")):
            _, summary = tb.run_round(Mock(), args, ["udp"], ["1.1.sta0000"], {},
                                      "unused.csv", attenuation_steps=[0, 6])
        self.assertEqual(events, ["start", 0, "sample", 6, "sample", {eid: [9.0, None, 11.0]}, "stop", "delete"])
        self.assertEqual([row["atten_db"] for row in summary], [0, 6])

    def test_first_failed_attenuation_change_attempts_to_restore_levels(self):
        args = SimpleNamespace(atten="1.1.1008", atten_settle=0)
        original = {args.atten: [9.0, None, 11.0]}
        with patch.object(tb, "attenuation_snapshot", return_value=original), \
                patch.object(tb, "set_attenuation", side_effect=[RuntimeError("change failed"), None]) as set_db:
            with self.assertRaisesRegex(RuntimeError, "change failed"):
                tb.sample_attenuation(Mock(), args, ["udp_owned"], "unused.csv", [0, 6])
        self.assertEqual(set_db.call_args.args[1:], (args.atten, original))

    def test_continuous_attenuation_keeps_the_same_traffic_running(self):
        eid = "1.1.1008"
        args = SimpleNamespace(duration="30s", pass_pct=80, atten=eid, atten_settle=0,
                               post_cleanup_cx=True, post_cleanup_all=False)
        samples = Mock(summary=[{"client": "1.1.sta0000"}])
        samples.evaluate.return_value = {"udp_owned": True}
        events = []
        with patch.object(tb, "test_targets", return_value=[("udp", ["1.1.sta0000"])]), \
                patch.object(tb, "create_traffic", return_value=["udp_owned"]), \
                patch.object(tb, "attenuation_snapshot", return_value={eid: [9.0, None, 11.0]}), \
                patch.object(tb, "set_attenuation", side_effect=lambda lf, spec, level, *args: events.append(level)), \
                patch.object(tb, "start_traffic", side_effect=lambda *args: events.append("start")), \
                patch.object(tb, "stop_traffic", side_effect=lambda *args: events.append("stop")), \
                patch.object(tb, "monitor", side_effect=lambda *args, **kwargs: events.append("sample") or samples), \
                patch.object(tb, "delete_traffic", side_effect=lambda *args: events.append("delete")):
            _, summary = tb.run_round(Mock(), args, ["udp"], ["1.1.sta0000"], {},
                                      "unused.csv", attenuation_steps=[0, 6])
        self.assertEqual(events, ["start", 0, "sample", 6, "sample", {eid: [9.0, None, 11.0]}, "stop", "delete"])
        self.assertEqual([row["atten_db"] for row in summary], [0, 6])

    def test_first_failed_attenuation_change_attempts_to_restore_levels(self):
        args = SimpleNamespace(atten="1.1.1008", atten_settle=0)
        original = {args.atten: [9.0, None, 11.0]}
        with patch.object(tb, "attenuation_snapshot", return_value=original), \
                patch.object(tb, "set_attenuation", side_effect=[RuntimeError("change failed"), None]) as set_db:
            with self.assertRaisesRegex(RuntimeError, "change failed"):
                tb.sample_attenuation(Mock(), args, ["udp_owned"], "unused.csv", [0, 6])
        self.assertEqual(set_db.call_args.args[1:], (args.atten, original))

    def test_cleanup_precedes_max_creation_and_selection(self):
        case = cases.ClientTestCase(SimpleNamespace(num="max", ssid="Example", radio="auto", new_only=False,
                                                   clients="virtual"))
        case.toolbox_args = SimpleNamespace(pre_cleanup=True, connect=False)
        case.lf = Mock()
        events = []
        with patch.object(tb, "pre_cleanup", side_effect=lambda *a: events.append("cleanup")), \
                patch.object(tb, "create_station", side_effect=lambda *a: events.append("create") or ["1.1.sta0000"]), \
                patch.object(case, "pick_clients", side_effect=lambda *a: events.append("select") or
                             (["1.1.sta0000"], {}, {"virtual": 1})):
            case.select_clients()
        self.assertEqual(events, ["cleanup", "create", "select"])

    def test_connect_applies_network_before_selecting_connected_clients(self):
        case = cases.ClientTestCase(SimpleNamespace(num=0, new_only=False, clients="virtual"))
        case.lf = Mock()
        case.toolbox_args = SimpleNamespace(pre_cleanup=False, connect=True, device_list="virtual")
        events = []
        with patch.object(tb, "pre_cleanup"), patch.object(tb, "list_clients", return_value=[]), \
                patch.object(tb, "select_clients", return_value=[{"port": "1.1.sta0000"}]), \
                patch.object(tb.lf_create_station, "app_server", return_value="192.0.2.1"), \
                patch.object(tb.lf_create_station, "connect", side_effect=lambda *a: events.append("connect")), \
                patch.object(case, "pick_clients", side_effect=lambda *a: events.append("select") or
                             (["1.1.sta0000"], {}, {"virtual": 1})):
            case.select_clients()
        self.assertEqual(events, ["connect", "select"])

    def test_failure_still_removes_new_stations_and_runs_post_cleanup(self):
        case = cases.ClientTestCase(SimpleNamespace(keep_traffic=False, keep_stations=False))
        case.lf = Mock()
        case.toolbox_args = SimpleNamespace(post_cleanup_all=True)
        case.created_stations = ["1.1.sta0000"]
        case.ports = ["1.1.sta0000", "1.10.wlan0"]
        case.STEPS = ["report"]
        with patch.object(case, "report", side_effect=RuntimeError("report failed")), \
                patch.object(tb.lf_create_station, "delete_stations") as delete, \
                patch.object(tb, "post_cleanup") as post:
            with self.assertRaisesRegex(RuntimeError, "report failed"):
                case.run()
        delete.assert_called_once_with(case.lf, ["1.1.sta0000"])
        post.assert_called_once_with(case.lf, case.toolbox_args, case.ports, [])

    def test_monitor_failure_and_cancellation_delete_only_round_traffic(self):
        for error in (RuntimeError("monitor failed"), KeyboardInterrupt()):
            args = SimpleNamespace(duration="30s", interval=1, pass_pct=80,
                                   post_cleanup_cx=True, post_cleanup_all=False)
            lf = Mock()
            with patch.object(tb, "test_targets", return_value=[("tcp", ["1.1.sta0000"])]), \
                    patch.object(tb, "create_traffic", return_value=["tcp_owned"]), \
                    patch.object(tb, "start_traffic"), patch.object(tb, "stop_traffic"), \
                    patch.object(tb, "monitor", side_effect=error), \
                    patch.object(tb, "delete_traffic") as delete:
                with self.assertRaises(type(error)):
                    tb.run_round(lf, args, ["tcp"], ["1.1.sta0000"], {}, "unused.csv")
            delete.assert_called_once_with(lf, ["tcp_owned"])

    def test_later_suite_creation_failure_removes_earlier_suite(self):
        args = SimpleNamespace(post_cleanup_cx=True, post_cleanup_all=False)
        lf = Mock()
        with patch.object(tb, "test_targets", return_value=[("tcp", ["a"]), ("udp", ["a"])]), \
                patch.object(tb, "create_traffic", side_effect=[["tcp_owned"], RuntimeError("UDP creation")]), \
                patch.object(tb, "stop_traffic"), patch.object(tb, "delete_traffic") as delete:
            with self.assertRaisesRegex(RuntimeError, "UDP creation"):
                tb.run_round(lf, args, ["tcp", "udp"], ["a"], {}, "unused.csv")
        delete.assert_called_once_with(lf, ["tcp_owned"])

    def test_group_traffic_stays_on_its_selected_members(self):
        case = cases.Suite(SimpleNamespace(tests="tcp,udp", keep_traffic=False))
        case.lf = Mock()
        case.ports = ["1.1.sta0000", "1.10.wlan0"]
        case.csv_file = "unused.csv"
        case.toolbox_args = SimpleNamespace(group_name="stations,phones",
                                            group_tests=["stations=tcp", "phones=udp"], atten_steps=None)
        members = [{"port": "1.1.sta0000", "kind": "virtual", "os": "Linux"},
                   {"port": "1.10.wlan0", "kind": "real", "os": "Android"},
                   {"port": "1.11.wlan0", "kind": "real", "os": "Android"}]
        with patch.object(tb.lf_create_station, "load_groups",
                          return_value=({"stations": ["virtual"], "phones": ["android"]}, {})), \
                patch.object(tb, "list_clients", return_value=members), \
                patch.object(tb, "run_rounds", return_value=({}, [])):
            case.run_suites()
        targets = dict(tb.test_targets(case.toolbox_args, ["tcp", "udp"], case.ports, {}))
        self.assertEqual(targets, {"tcp": ["1.1.sta0000"], "udp": ["1.10.wlan0"]})


if __name__ == "__main__":
    unittest.main()
